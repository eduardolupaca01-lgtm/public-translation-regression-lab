#if RA_REFLECT_UI && !RA_IL2CPP
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Reflection;
using System.Text.RegularExpressions;
using UnityEngine;
namespace UnityRA.Native
{
    // Verified contracts from the two actual Assembly-CSharp metadata tables.
    // No game assemblies, scripts, saves or text are shipped in this adapter.
    // All game queries run on the Unity main thread. Only immutable strings
    // enter the existing background OPUS bridge.
    internal static class ScenarioPreparation
    {
        const string Legacy="Spook2099.Restaurant.";
        const int CatalogLimit=60000,AssetLimit=12000;
        const string Resource="runtime/scenario";
        sealed class Asset {public object Owner;public string Key,Locale;public bool Koi;}
        sealed class Caption {public string Text,Locale;}
        static readonly Dictionary<string,Component> roots=new Dictionary<string,Component>();
        static readonly Dictionary<int,Component> checkedButtons=new Dictionary<int,Component>(),nativeButtons=new Dictionary<int,Component>();
        static readonly Dictionary<int,Component> choices=new Dictionary<int,Component>(),speakers=new Dictionary<int,Component>();
        static readonly Dictionary<string,FieldInfo> fields=new Dictionary<string,FieldInfo>();
        static readonly Queue<Asset> assets=new Queue<Asset>();
        static readonly HashSet<string> assetKeys=new HashSet<string>(StringComparer.Ordinal);
        static readonly Queue<Caption> captions=new Queue<Caption>(),urgent=new Queue<Caption>();
        static readonly HashSet<string> submittedKeys=new HashSet<string>(StringComparer.Ordinal),urgentKeys=new HashSet<string>(StringComparer.Ordinal);
        static readonly HashSet<string> speakerNames=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        static readonly HashSet<string> catalog=new HashSet<string>(StringComparer.Ordinal);
        static readonly HashSet<string> errors=new HashSet<string>();
        static object lastIndex,lastEvent,lastScript,legacyDatabase;
        static string indexedLocale;
        static IEnumerator<Asset> indexWalk;
        static string lastScriptLocale;
        static long nextDiscovery,nextAsset;
        static string koiLocale;
        public static int Located{get{return assetKeys.Count;}}
        public static int Submitted{get;private set;}
        public static int ReadAssets{get;private set;}
        public static int Failed{get;private set;}
        public static int Choices{get;private set;}
        public static bool Busy{get{return assets.Count>0||captions.Count>0||urgent.Count>0||indexWalk!=null;}}
        static bool Exact(object o,string name){return o!=null&&o.GetType().FullName==name&&o.GetType().Assembly.GetName().Name=="Assembly-CSharp";}
        static object Field(object o,string name)
        {
            if(o==null)return null;
            Type t=o.GetType();string key=t.FullName+"|"+name;
            FieldInfo f;
            if(!fields.TryGetValue(key,out f))
            {f=t.GetField(name,BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.DeclaredOnly);fields[key]=f;}
            return f==null||f.IsStatic?null:f.GetValue(o);
        }
        static void Note(string stage,Exception e,Action<string> log)
        {Failed++;string key=stage+":"+e.GetType().Name;if(errors.Add(key)&&log!=null)log("RA16_SCENARIO "+key);}
        public static void Track(Component c)
        {
            if(c==null)return;var n=c.GetType().FullName;
            if(n=="EngineMain"||n=="UIAdv"||n==Legacy+"EventManager"||n==Legacy+"EventDatabase"||n==Legacy+"VNManager"||n==Legacy+"TyperWriterEffect")
                if(Exact(c,n))roots[n]=c;
            if(n==Legacy+"ChoiceButtonHandler"&&Exact(c,n)){Mark(choices,Field(c,"choiceText"));Mark(choices,Field(c,"requirementText"));}
        }
        static Component Root(string n){Component c;return roots.TryGetValue(n,out c)&&c!=null?c:null;}
        static void Mark(Dictionary<int,Component> map,object o){var c=o as Component;if(c!=null&&map.Count<4096)map[c.GetInstanceID()]=c;}
        static bool Contains(Dictionary<int,Component> map,Component c){Component old;return c!=null&&map.TryGetValue(c.GetInstanceID(),out old)&&old==c;}
        public static string Role(Component c)
        {
            if(Contains(speakers,c))return "speaker";
            if(Contains(choices,c))return "choice";
            // Only proven native button descendants, never arbitrary short
            // captions or speaker strings. Reflection is optional on stripped Mono.
            if(c==null)return null;
            if(Contains(checkedButtons,c))return Contains(nativeButtons,c)?"choice":null;
            Mark(checkedButtons,c);
            try{
                Type button=RuntimeObjectIndex.Known("UnityEngine.UI.Button");
                if(button==null)return null;
                var go=c.gameObject;var get=go.GetType().GetMethod("GetComponent",new[]{typeof(Type)});
                if(get==null)return null;
                int depth=0;for(var tr=c.transform;tr!=null&&depth++<4;tr=tr.parent)
                    if(get.Invoke(tr.gameObject,new object[]{button}) as Component!=null){Mark(nativeButtons,c);return "choice";}
            }catch(Exception){}
            return null;
        }
        public static string LocaleFor(string text,string requested)
        {
            if(!LanguageEvidence.Natural(text)||text.Length>1800)return null;
            if(requested=="ja")return Identity.Kana(text)||Identity.Han(text)?"ja":null;
            if(requested=="en")return Identity.Latin(text)&&!Identity.Kana(text)&&!Identity.Han(text)?"en":null;
            if(Identity.Kana(text)||Identity.Han(text))return "ja";
            return Identity.Latin(text)?"en":null;
        }
        public static Unit Key(string text,string locale,string revision)
        {return new Unit{Resource=Resource,Context="line:"+Identity.Hash(locale,text),Text=text,Locale=locale,ResourceSha=revision};}
        static void QueueText(string text,string locale,bool priority=false)
        {
            if(string.IsNullOrEmpty(text)||catalog.Count>=CatalogLimit)return;
            if(LocaleFor(text,locale)==null)return;
            string k=locale+"\0"+text;
            if(submittedKeys.Contains(k))return;
            bool fresh=catalog.Add(k);
            if(priority&&urgent.Count<4096&&urgentKeys.Add(k))urgent.Enqueue(new Caption{Text=text,Locale=locale});
            else if(fresh)captions.Enqueue(new Caption{Text=text,Locale=locale});
        }
        public static bool IsSpeakerName(string text){return !string.IsNullOrEmpty(text)&&speakerNames.Contains(text.Trim());}
        static void RememberName(string value){if(!string.IsNullOrEmpty(value)&&value.Length<=120&&speakerNames.Count<4096)speakerNames.Add(value.Trim());}
        static bool SafeKey(string path){return !string.IsNullOrEmpty(path)&&path.Length<=240&&path.IndexOf("..",StringComparison.Ordinal)<0&&path.IndexOf(':')<0&&path.IndexOf('\\')<0&&!path.StartsWith("/");}
        static void AddAsset(object owner,string key,string locale,bool koi)
        {
            if(!SafeKey(key)||assetKeys.Count>=AssetLimit)return;
            if(assetKeys.Add((koi?"koi:":"noe:")+locale+":"+key))assets.Enqueue(new Asset{Owner=owner,Key=key,Locale=locale,Koi=koi});
        }
        static string KoiText(string text)
        {
            if(string.IsNullOrEmpty(text))return text;
            text=text.TrimStart('\t','\u3000');
            // ScriptKoichoco.DoText strips the separate speaker and comments.
            if(text.StartsWith("【")){int i=text.IndexOf('】');if(i<0)return null;RememberName(text.Substring(1,i-1));text=text.Substring(i+1).TrimStart('：','\t','\u3000');}
            int comment=text.IndexOf("//",StringComparison.Ordinal);if(comment>=0)text=text.Substring(0,comment);
            if(text.EndsWith("&",StringComparison.Ordinal)||text.EndsWith(".",StringComparison.Ordinal))text=text.Substring(0,text.Length-1);
            return text.Replace("--","—").Replace('-','–').Replace("\\n","\n").Replace("</i>","</i><size=10> </size>").Replace("<T 0>","");
        }
        static void KoiRow(string row,string locale,bool priority=false)
        {
            if(string.IsNullOrEmpty(row)||row.Length>12000)return;
            row=row.TrimStart('\t');if(row.Length<2||row.IndexOf("@delete",StringComparison.Ordinal)>=0)return;
            // 0x2402 is the multilingual dialogue delimiter; 0x2405 is
            // the command delimiter. Language enum en=0, jp=1.
            int lang=locale=="ja"?1:0;
            string[] v=row[0]=='\u2402'?row.Substring(1).Split('\u2402'):new[]{row};
            string s=v[lang<v.Length?lang:0];
            if(s.Length<2||s[0]=='/'||s[0]=='@')return;
            if(row[0]!='\u2405'&&(row[0]=='\u2402'||s[0]>=128||s[0]=='<')){
                string c=KoiText(s);QueueText(c,locale,priority);return;
            }
            // Only the recognized select command's quoted E/J display
            // arguments. No redirects, numeric choices or command tokens.
            if(row.IndexOf("select",StringComparison.Ordinal)>=0){
                string[] variants=row[0]=='\u2405'?row.Substring(1).Split('\u2405'):new[]{row};
                string cmd=variants[lang<variants.Length?lang:0];
                if(!cmd.TrimStart().StartsWith("select",StringComparison.Ordinal))return;
                foreach(Match m in Regex.Matches(cmd,@"(?:^|\s)(?:[0-5]|E):""([^""]{1,1800})"""))
                    QueueText(m.Groups[1].Value,locale,priority);
            }
        }
        static void EventText(string text,int kind,bool priority=false)
        {
            if(kind==1){foreach(string x in (text??"").Split('|'))QueueText(x,"en",priority);}
            else if(kind==0)QueueText(text,"en",priority);
        }
        static void ReadNodes(object obj,int current)
        {
            if(!Exact(obj,Legacy+"EventObject"))return;
            var list=Field(obj,"eventNodes") as IList;if(list==null||list.Count>20000)return;
            for(int pass=0;pass<2;pass++){
                int start=pass==0?Math.Max(0,current):0,end=pass==0?Math.Min(list.Count,Math.Max(0,current)+48):list.Count;
                for(int i=start;i<end;i++){if(pass==1&&i>=Math.Max(0,current)&&i<Math.Max(0,current)+48)continue;
                    var n=list[i];if(!Exact(n,Legacy+"EventNode"))continue;
                    RememberName(Field(n,"speakerName") as string);var k=Field(n,"nodeType");
                    if(k is int)EventText(Field(n,"text") as string,(int)k,pass==0);
                }
            }
        }
        static void Discover(Action<string> log)
        {
            long now=Stopwatch.GetTimestamp();if(now<nextDiscovery)return;nextDiscovery=now+Stopwatch.Frequency;
            var engine=Root("EngineMain");
            if(engine!=null)try{
                var lang=engine.GetType().GetField("lang",BindingFlags.Static|BindingFlags.Public);
                var l=lang==null?null:lang.GetValue(null);string locale=l==null?null:l.ToString()=="en"?"en":l.ToString()=="jp"?"ja":null;
                koiLocale=locale;
                var script=Field(engine,"actscr");if(locale!=null&&Exact(script,"ScriptKoichoco")&&(script!=lastScript||lastScriptLocale!=Field(script,"scrName") as string)){
                    lastScript=script;lastScriptLocale=Field(script,"scrName") as string;
                    var list=Field(script,"lines") as IList;
                    if(list!=null&&list.Count<=20000){
                        var pos=Field(script,"scrCurLine");int start=pos is int?Math.Max(0,(int)pos):0;
                        int end=Math.Min(list.Count,start+120);
                        for(int i=start;i<end;i++)KoiRow(list[i] as string,locale,true);
                        for(int i=0;i<list.Count;i++)if(i<start||i>=end)KoiRow(list[i] as string,locale);
                    }
                }
                var index=Field(engine,"pkmain");
                if(locale!=null&&Exact(index,"PkMain")&&(index!=lastIndex||indexedLocale!=locale)){
                    var group=Field(index,"group") as IList;
                    if(group!=null&&group.Count>0&&group.Count<64){
                        lastIndex=index;indexedLocale=locale;
                        if(indexWalk!=null)indexWalk.Dispose();
                        indexWalk=WalkIndex(group,locale).GetEnumerator();
                    }
                }
            }catch(Exception e){Note("koi-catalog",e,log);}
            var db=Root(Legacy+"EventDatabase");
            if(db!=null&&db!=legacyDatabase)try{
                legacyDatabase=db;
                foreach(var name in new[]{"eventList","repeatableActivitiesList"}){
                    var list=Field(db,name) as IList;if(list==null||list.Count>AssetLimit)continue;
                    foreach(var p in list)if(Exact(p,Legacy+"EventPackage"))AddAsset(null,Field(p,"eventXMlPath") as string,"en",false);
                }
            }catch(Exception e){Note("event-catalog",e,log);}
            var manager=Root(Legacy+"EventManager");
            if(manager!=null)try{var ev=Field(manager,"currentEventObject");if(ev!=null&&ev!=lastEvent){lastEvent=ev;var pos=Field(manager,"currentNodeIndex");ReadNodes(ev,pos is int?(int)pos:0);}}catch(Exception e){Note("event-current",e,log);}
        }
        static IEnumerable<Asset> WalkIndex(IList group,string locale)
        {
            foreach(var reader in group){
                if(!Exact(reader,"PRead"))continue;
                var toc=Field(reader,"ti") as IDictionary;
                if(toc==null||toc.Count>250000)continue;
                foreach(DictionaryEntry e in toc){
                    yield return null; // yield even for non-script entries
                    var key=e.Key as string;if(!SafeKey(key)||!key.EndsWith(".bs5",StringComparison.OrdinalIgnoreCase))continue;
                    string path="/"+key.ToLowerInvariant();
                    if(path.IndexOf("/merge/",StringComparison.Ordinal)<0&&path.IndexOf(locale=="en"?"/en/":"/jp/",StringComparison.Ordinal)<0)continue;
                    var len=Field(e.Value,"L");if(!(len is uint)||(uint)len>(2u<<20))continue;
                    yield return new Asset{Owner=reader,Key=key,Locale=locale,Koi=true};
                }
            }
        }
        static void ReadAsset(Asset a)
        {
            if(a.Koi){
                if(!Exact(a.Owner,"PRead"))return;
                var get=a.Owner.GetType().GetMethod("Data",BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance,null,new[]{typeof(string)},null);
                if(get==null||get.ReturnType!=typeof(byte[]))throw new MissingMethodException("PRead.Data");
                var raw=get.Invoke(a.Owner,new object[]{a.Key}) as byte[];
                if(raw==null||raw.Length==0||raw.Length>2<<20)return;
                var util=RuntimeObjectIndex.Known("UtilText");var split=util==null?null:util.GetMethod("TxtToList",BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Static,null,new[]{typeof(byte[])},null);
                if(split==null)throw new MissingMethodException("UtilText.TxtToList");
                var rows=split.Invoke(null,new object[]{raw}) as IList;
                if(rows!=null&&rows.Count<=20000)foreach(var row in rows)KoiRow(row as string,a.Locale);
            }else{
                // This is the exact XML loader contract used by
                // EventObject.Load(string): Resources.Load<TextAsset>(path),
                // followed by a read-only parse of EventObject.eventNodes.
                // No game scene or command is executed.
                var t=RuntimeObjectIndex.Known("UnityEngine.TextAsset");var res=RuntimeObjectIndex.Known("UnityEngine.Resources");if(t==null||res==null)throw new MissingMethodException("TextAsset");
                var load=res.GetMethod("Load",BindingFlags.Public|BindingFlags.Static,null,new[]{typeof(string),typeof(Type)},null);
                if(load==null)throw new MissingMethodException("Resources.Load");
                var data=load.Invoke(null,new object[]{a.Key,t});
                var text=t.GetProperty("text",BindingFlags.Public|BindingFlags.Instance);
                if(data==null||text==null)return;
                var xml=text.GetValue(data,null) as string;if(string.IsNullOrEmpty(xml)||xml.Length>2<<20)return;
                ParseEventXml(xml);
            }
            ReadAssets++;
        }
        static void ParseEventXml(string xml)
        {
            // XML node layout is the actual EventNode public fields. DTDs and
            // external entities are rejected; no player data is inspected.
            if(xml.IndexOf("<!DOCTYPE",StringComparison.OrdinalIgnoreCase)>=0||xml.IndexOf("<!ENTITY",StringComparison.OrdinalIgnoreCase)>=0)return;
            var doc=new System.Xml.XmlDocument();doc.XmlResolver=null;doc.LoadXml(xml);
            var nodes=doc.SelectNodes("/EventObject/eventNodes/EventNode");
            if(nodes==null||nodes.Count>20000)return;
            foreach(System.Xml.XmlNode n in nodes){var type=n["nodeType"];var text=n["text"];int k;var speaker=n["speakerName"];if(speaker!=null)RememberName(speaker.InnerText);if(type!=null&&text!=null&&int.TryParse(type.InnerText,out k))EventText(text.InnerText,k);}
        }
        public static void Pump(LocalBridge bridge,Func<bool> budget,Action<string> log)
        {
            Discover(log);
            if(!bridge.Connected)return;
            if(indexWalk!=null)try{
                for(int n=0;n<192&&budget();n++){
                    if(!indexWalk.MoveNext()){indexWalk.Dispose();indexWalk=null;break;}
                    var a=indexWalk.Current;if(a!=null)AddAsset(a.Owner,a.Key,a.Locale,true);
                }
            }catch(Exception e){Note("koi-index",e,log);if(indexWalk!=null)indexWalk.Dispose();indexWalk=null;}
            // Bound outstanding work: visible requests retain priority and
            // the user can play during the catalog scan.
            int count=0;
            while((urgent.Count>0||captions.Count>0)&&bridge.PendingRuntimeCount<96&&count++<8&&budget()){
                var queue=urgent.Count>0?urgent:captions;var c=queue.Peek();string k=c.Locale+"\0"+c.Text;
                if(submittedKeys.Contains(k)){queue.Dequeue();continue;}
                var unit=Key(c.Text,c.Locale,bridge.Revision);
                if(!bridge.Prepare(unit.Resource,unit.Context,unit.Text,unit.Locale))break;
                queue.Dequeue();submittedKeys.Add(k);Submitted++;
            }
            long now=Stopwatch.GetTimestamp();
            if(assets.Count>0&&captions.Count<1024&&now>=nextAsset&&budget()){
                nextAsset=now+Stopwatch.Frequency/12;
                var a=assets.Dequeue();try{ReadAsset(a);}catch(Exception e){Note(a.Koi?"koi-read":"event-xml",e,log);}
            }
        }
        public static void Live(Presentation p,FieldProtection guard,Action<string> log)
        {
            try{
                var ui=Root("UIAdv");
                if(ui!=null){
                    Mark(speakers,Field(ui,"nametext"));
                    object menu=Field(ui,"choice");
                    if(Exact(menu,"AdvChoice")){
                        var a=Field(menu,"items") as IList;if(a!=null&&a.Count<=64)foreach(var x in a)
                            if(Exact(x,"AdvChoice+ChoiceItem"))Mark(choices,Field(x,"tx"));
                    }
                    var f=Field(ui,"fader");var c=Field(ui,"advtext") as Component;
                    if(Exact(f,"TextFader")&&c!=null&&Field(f,"tx") as Component==c&&koiLocale!=null){
                        var s=ReflectionUI.MakeSurface(c,guard);if(s!=null)p.ObserveComplete(s,Field(f,"oristr") as string,koiLocale,true);
                    }
                }
                var vn=Root(Legacy+"VNManager");
                if(vn!=null)Mark(speakers,Field(vn,"speakerNameText"));
                var tw=vn==null?Root(Legacy+"TyperWriterEffect"):Field(vn,"typeWriter") as Component;
                if(tw==null)tw=Root(Legacy+"TyperWriterEffect");
                if(tw!=null){
                    var c=Field(tw,"thisText") as Component;
                    if(c!=null){var s=ReflectionUI.MakeSurface(c,guard);if(s!=null)p.ObserveComplete(s,Field(tw,"fullText") as string,"en",false);}
                }
            }catch(Exception e){Note("live-render",e,log);}
        }
        public static void Reset(){roots.Clear();choices.Clear();speakers.Clear();checkedButtons.Clear();nativeButtons.Clear();fields.Clear();assets.Clear();assetKeys.Clear();captions.Clear();urgent.Clear();catalog.Clear();submittedKeys.Clear();urgentKeys.Clear();speakerNames.Clear();errors.Clear();lastIndex=lastEvent=lastScript=legacyDatabase=null;if(indexWalk!=null)indexWalk.Dispose();indexWalk=null;indexedLocale=lastScriptLocale=koiLocale=null;nextDiscovery=nextAsset=0;Submitted=ReadAssets=Failed=Choices=0;}
    }
}
#endif
