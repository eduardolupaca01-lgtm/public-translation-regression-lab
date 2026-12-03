using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Runtime.Serialization;
using System.Security.Cryptography;
using System.Text;

namespace UnityRA.Native
{
    [DataContract]
    public sealed class Unit
    {
        [DataMember(Name="resource")] public string Resource;
        [DataMember(Name="context")] public string Context;
        [DataMember(Name="locale")] public string Locale;
        [DataMember(Name="text")] public string Text;
        [DataMember(Name="resource_sha256")] public string ResourceSha;
        public string Key { get { return Identity.Hash(Resource, Context, Locale, Text, ResourceSha); } }
    }

    [DataContract]
    public sealed class PlannedUnit
    {
        [DataMember(Name="resource")] public string Resource;
        [DataMember(Name="context")] public string Context;
        [DataMember(Name="locale")] public string Locale;
        [DataMember(Name="text")] public string Text;
        [DataMember(Name="resource_sha256")] public string ResourceSha;
        public Unit AsUnit() { return new Unit { Resource=Resource, Context=Context, Locale=Locale, Text=Text, ResourceSha=ResourceSha }; }
    }

    public static class Identity
    {
        public static string Hash(params string[] fields)
        {
            var b=new StringBuilder();
            foreach(var field in fields) { var s=field??""; b.Append(s.Length.ToString(CultureInfo.InvariantCulture)).Append(':').Append(s); }
            using(var sha=SHA256.Create()) return Hex(sha.ComputeHash(Encoding.UTF8.GetBytes(b.ToString())));
        }
        public static string Hex(byte[] raw) { return BitConverter.ToString(raw).Replace("-","").ToLowerInvariant(); }
        public static bool IsSha(string value) { return value!=null&&value.Length==64&&value.All(c=>(c>='0'&&c<='9')||(c>='a'&&c<='f')); }
        public static bool ValidSource(string s)
        {
            if(string.IsNullOrWhiteSpace(s)||s.Length>1800||s.Contains("\uFFFD"))return false;
            if(s.Any(c=>char.IsControl(c)&&c!='\r'&&c!='\n'&&c!='\t'))return false;
            if(!s.Any(char.IsLetter))return false;
            var v=s.Trim();
            if(v.IndexOf("://",StringComparison.Ordinal)>=0||v.StartsWith("res:",StringComparison.OrdinalIgnoreCase)||v.StartsWith("file:",StringComparison.OrdinalIgnoreCase)||v.IndexOf('\\')>=0&&v.Length<256&&v.Contains(":"))return false;
            if(System.Text.RegularExpressions.Regex.IsMatch(v,@"^[A-Za-z_][A-Za-z0-9_]*(?:[._/][A-Za-z0-9_]+)+$")&&!v.Any(char.IsWhiteSpace))return false;
            return true;
        }
        public static bool Kana(string s)
        {
            return s!=null&&s.Any(c=>(c>='\u3041'&&c<='\u3096')||(c>='\u30a1'&&c<='\u30fa')||(c>='\uff66'&&c<='\uff9d'));
        }
        public static bool Han(string s) {return s!=null&&s.Any(c=>c>='\u3400'&&c<='\u9fff');}
        public static bool Latin(string s){return s!=null&&s.Any(c=>(c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='\u00c0'&&c<='\u024f'));}
    }

    public sealed class PlanIndex
    {
        readonly Dictionary<string,Unit> exact=new Dictionary<string,Unit>(StringComparer.Ordinal);
        readonly Dictionary<string,string> locales=new Dictionary<string,string>(StringComparer.Ordinal);
        public PlanIndex(IEnumerable<PlannedUnit> rows)
        {
            if(rows==null)return;
            foreach(var row in rows)
            {
                var u=row.AsUnit();
                if(!Identity.ValidSource(u.Text)||!Identity.IsSha(u.ResourceSha)||(u.Locale!="en"&&u.Locale!="ja"))continue;
                exact[u.Key]=u;
                string old;
                if(!locales.TryGetValue(u.Text,out old))locales[u.Text]=u.Locale;
                else if(old!=u.Locale)locales[u.Text]="";
            }
        }
        public Unit Exact(Unit proof)
        {
            Unit result;
            return proof!=null&&exact.TryGetValue(proof.Key,out result)?result:null;
        }
        public string Locale(string original,string declared)
        {
            if(declared=="ja")return Identity.Kana(original)||Identity.Han(original)?"ja":null;
            if(declared=="en")return Identity.Latin(original)&&!Identity.Kana(original)&&!Identity.Han(original)?"en":null;
            if(Identity.Kana(original))return "ja";
            string known;
            if(locales.TryGetValue(original,out known)&&known=="ja"&&Identity.Han(original))return "ja";
            if(known=="en"&&Identity.Latin(original)&&!Identity.Han(original))return "en";
            return null;
        }
    }

    [DataContract]
    public sealed class Reply
    {
        [DataMember(Name="state")] public string State;
        [DataMember(Name="text")] public string Text;
        [DataMember(Name="origin")] public string Origin;
    }
    [DataContract]
    public sealed class PresentationStats
    {
        [DataMember(Name="backend")] public string Backend;
        [DataMember(Name="observed")] public int Observed;
        [DataMember(Name="applied")] public int Applied;
        [DataMember(Name="excluded")] public int Excluded;
        [DataMember(Name="font_rejected")] public int FontRejected;
        [DataMember(Name="errors")] public int Errors;
        [DataMember(Name="startup_released")] public bool StartupReleased;
    }
    public interface ITranslationBridge : IDisposable
    {
        bool Connected { get; }
        bool StartupReleased { get; }
        string Revision { get; }
        PlanIndex Plan { get; }
        bool Enqueue(Unit unit);
        Reply Read(Unit unit);
    }
    public interface ISurface
    {
        string Slot { get; }
        string Kind { get; }
        string Context { get; }
        bool Alive { get; }
        bool EditableOrSensitive { get; }
        string Read();
        bool CanRender(string translated);
        void Set(string translated);
        // Only a verified resource/row binding can reuse the static plan.
        // The generic scanner deliberately supplies null, not a text guess.
        Unit PreparedProof(string original);
    }
    public sealed class StartupGate
    {
        readonly Func<double> elapsed;
        public StartupGate(Func<double> clock) { elapsed=clock; }
        public bool Released(bool workerReleased) { return workerReleased||elapsed()>=25.0; }
    }
    public sealed class Presentation
    {
        sealed class Entry
        {
            public ISurface Surface;
            public string Original,Applied,Context,Revision;
            public Unit Unit;
            public double Seen;
            public bool Terminal;
        }
        readonly Dictionary<string,Entry> states=new Dictionary<string,Entry>(StringComparer.Ordinal);
        readonly ITranslationBridge bridge;
        readonly StartupGate gate;
        readonly Func<double> elapsed;
        readonly string declaredLocale;
        const int MaxTracked=4096;
        public int Observed {get;private set;}
        public int Applied {get;private set;}
        public int Excluded {get;private set;}
        public int FontRejected {get;private set;}
        public int Errors {get;private set;}
        public bool StartupReleased {get{return gate.Released(bridge.StartupReleased);}}
        public Presentation(ITranslationBridge b,Func<double> clock,string locale)
        {
            bridge=b;elapsed=clock;gate=new StartupGate(clock);
            declaredLocale=locale=="en"||locale=="ja"?locale:"auto";
        }
        public void Observe(ISurface s)
        {
            try
            {
                if(s==null||!s.Alive)return;
                var id=s.Slot;
                if(string.IsNullOrEmpty(id))return;
                Entry entry;
                states.TryGetValue(id,out entry);
                if(s.EditableOrSensitive)
                {
                    if(entry!=null)RestoreEntry(entry);
                    states.Remove(id);Excluded++;return;
                }
                var now=elapsed();
                var context=s.Context;
                var current=s.Read();
                var revision=bridge.Revision;
                if(entry!=null&&(entry.Context!=context||entry.Revision!=revision))
                {
                    // A reparented object may still display our old Spanish. Do not
                    // enqueue that value as new English or Japanese under another identity.
                    if(entry.Context!=context&&entry.Applied!=null&&current==entry.Applied)
                    {entry.Surface=s;entry.Seen=now;entry.Terminal=true;return;}
                    // Restore only through the current live surface and only
                    // if it is still our previous value. Never restore a stale request.
                    if(entry.Context==context&&current==entry.Applied&&entry.Applied!=null)
                    {
                        s.Set(entry.Original);current=s.Read();
                        if(current==entry.Applied){entry.Seen=now;return;}
                    }
                    states.Remove(id);entry=null;
                }
                if(entry!=null)
                {
                    entry.Surface=s;entry.Seen=now;
                    if(entry.Applied!=null&&current==entry.Applied)return;
                    if(current!=entry.Original){states.Remove(id);entry=null;}
                }
                if(!Identity.ValidSource(current)||!Identity.IsSha(revision)||string.IsNullOrEmpty(context)||Encoding.UTF8.GetByteCount(context)>4000)return;
                if(entry==null)
                {
                    if(states.Count>=MaxTracked){Prune(now);if(states.Count>=MaxTracked)return;}
                    var plan=bridge.Plan;
                    var proof=s.PreparedProof(current);
                    var exact=proof!=null&&proof.Text==current?plan.Exact(proof):null;
                    var locale=exact!=null?exact.Locale:plan.Locale(current,declaredLocale);
                    if(locale==null){Excluded++;return;}
                    var unit=exact??new Unit{Resource="runtime/"+s.Kind,Context=context,Locale=locale,Text=current,ResourceSha=revision};
                    if(!bridge.Enqueue(unit))return;
                    entry=new Entry{Surface=s,Original=current,Context=context,Revision=revision,Unit=unit,Seen=now};
                    states[id]=entry;Observed++;
                }
                if(entry.Terminal||!StartupReleased)return;
                var reply=bridge.Read(entry.Unit);
                if(reply==null||reply.State=="pending"||reply.State=="not-prepared")return;
                if(reply.State!="ready"||!Identity.ValidSource(reply.Text)||reply.Text==entry.Original){entry.Terminal=true;return;}
                // The worker validates placeholders and numbers; the client
                // never writes a late response to a changed or editable field.
                if(!s.Alive||s.EditableOrSensitive||s.Context!=entry.Context||s.Read()!=entry.Original||bridge.Revision!=entry.Revision)return;
                if(!s.CanRender(reply.Text)){FontRejected++;entry.Terminal=true;return;}
                s.Set(reply.Text);
                if(s.Alive&&s.Read()==reply.Text){entry.Applied=reply.Text;Applied++;}
                else entry.Terminal=true;
            }
            catch(Exception){Errors++;}
        }
        void RestoreEntry(Entry e)
        {
            try
            {
                // Never write into a field that is now sensitive/editable.
                if(e.Applied!=null&&e.Surface.Alive&&!e.Surface.EditableOrSensitive&&e.Surface.Context==e.Context&&e.Surface.Read()==e.Applied)
                    e.Surface.Set(e.Original);
            }
            catch(Exception){Errors++;}
        }
        public void Prune(double now)
        {
            foreach(var id in states.Where(p=>!p.Value.Surface.Alive||now-p.Value.Seen>10).Select(p=>p.Key).ToArray())
            { RestoreEntry(states[id]);states.Remove(id); }
        }
        public void RestoreAll()
        {
            foreach(var entry in states.Values)RestoreEntry(entry);
            states.Clear();
        }
        public PresentationStats Stats(string backend)
        {return new PresentationStats{Backend=backend,Observed=Observed,Applied=Applied,Excluded=Excluded,FontRejected=FontRejected,Errors=Errors,StartupReleased=StartupReleased};}
        public string Summary()
        {
            return string.Format(CultureInfo.InvariantCulture,"RA05 | connected={0} | startup_released={1} | observed={2} | applied={3} | excluded={4} | font_rejected={5} | errors={6}",bridge.Connected,StartupReleased,Observed,Applied,Excluded,FontRejected,Errors);
        }
    }
}
