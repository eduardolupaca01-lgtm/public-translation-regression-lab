#if RA_GENUINE_IL2CPP
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using HarmonyLib;
using Il2CppInterop.Runtime;
using Il2CppInterop.Runtime.InteropTypes;
using UnityEngine;
using UnityEngine.SceneManagement;
namespace UnityRA.Native
{
    internal sealed class ComponentSurface : ISurface, INativeTextSurface, IRevealReadiness
    {
        readonly Component component;
        readonly Func<bool> visible;
        readonly Func<string> read;
        readonly Action<string> write;
        readonly Func<char,bool> glyph;
        readonly Func<bool> protectedField;
        readonly Func<int> ordinal;
        public string Kind {get;private set;}
        public bool Exists{get{return component!=null&&component.gameObject!=null;}}
        public ComponentSurface(Component c,string kind,Func<bool> active,Func<string> get,Action<string> set,Func<char,bool> font,Func<bool> excluded,Func<int> order)
        {component=c;Kind=kind;visible=active;read=get;write=set;glyph=font;protectedField=excluded;ordinal=order;}
        public string Slot {get{return Kind+":"+component.GetInstanceID();}}
        public string Context {get{return NativeIdentity.Context(component,ordinal());}}
        public bool Alive {get{return component!=null&&component.gameObject!=null&&component.gameObject.activeInHierarchy&&visible();}}
        public bool EditableOrSensitive {get{return protectedField()||NativeIdentity.Sensitive(component.transform);}}
        public string Read(){return AnimatedCaption.Source(read());}
        public bool CanApplyNow{get{return !AnimatedCaption.Revealing(read());}}
        public void Set(string value){write(value);}
        public RevealLease ApplyTranslation(string original,string translated){return CanApplyNow?RevealLease.Apply(component,Read,write,original,translated):null;}
        public Unit PreparedProof(string original){return null;}
        public bool CanRender(string value){return NativeIdentity.Glyphs(value,glyph);}
    }

    internal static class NativeIdentity
    {
        // This does not infer a game's logical UI resource ID from a caption.
        public static string Context(Component c,int ordinal)
        {
            if(c==null||ordinal<0)return null;
            var scene=c.gameObject.scene;
            var sceneId=string.IsNullOrEmpty(scene.path)?scene.name:scene.path;
            if(string.IsNullOrEmpty(sceneId))return null;
            var indices=new List<int>();var t=c.transform;
            for(int n=0;t!=null;n++,t=t.parent)
            {if(n>=64)return null;indices.Add(t.GetSiblingIndex());}
            indices.Reverse();
            return "scene:"+scene.buildIndex.ToString(CultureInfo.InvariantCulture)+":"+sceneId+"|"+string.Join("/",indices)+"|"+ordinal.ToString(CultureInfo.InvariantCulture);
        }
        public static bool SensitiveName(string name)
        {
            if(string.IsNullOrEmpty(name))return false;
            var s=name.ToLowerInvariant().Replace("_","").Replace("-","").Replace(" ","");
            foreach(var token in new[]{"password","passcode","pinentry","inputfield","textinput","playername","username","accountname","email","chatbox","chatinput","chatmessage","searchfield","savefilename","charactername"})
                if(s.Contains(token))return true;
            return false;
        }
        public static bool Sensitive(Transform t)
        {
            int n=0;
            for(;t!=null;t=t.parent)
            {if(n++>=64||SensitiveName(t.name))return true;}
            return false;
        }
        public static bool Glyphs(string text,Func<char,bool> glyph)
        {
            if(glyph==null||text==null)return false;
            var visible=RichTextLexicon.Visible(text);
            foreach(char c in visible){if(char.IsWhiteSpace(c))continue;if(char.IsSurrogate(c)||!glyph(c))return false;}
            return true;
        }
    }


    internal static class IlApi
    {
        static readonly Dictionary<string,Type> types=new Dictionary<string,Type>();
        static readonly Dictionary<Type,MethodInfo> casts=new Dictionary<Type,MethodInfo>();
        static readonly MethodInfo tryCast=typeof(Il2CppObjectBase).GetMethods().Single(m=>m.Name=="TryCast"&&m.IsGenericMethodDefinition&&m.GetParameters().Length==0);
        public static Type Type(string name)
        {
            Type t;if(types.TryGetValue(name,out t)&&t!=null)return t;
            foreach(var a in AppDomain.CurrentDomain.GetAssemblies())
            {t=a.GetType(name,false);if(t!=null){types[name]=t;return t;}}
            return null;
        }
        public static object Cast(Il2CppObjectBase value,Type type)
        {
            if(value==null||type==null)return null;MethodInfo m;
            if(!casts.TryGetValue(type,out m)){m=tryCast.MakeGenericMethod(type);casts[type]=m;}
            return m.Invoke(value,null);
        }
        public static object Get(object value,string name)
        {
            if(value==null)return null;var p=value.GetType().GetProperty(name,BindingFlags.Public|BindingFlags.Instance);
            return p==null?null:p.GetValue(value,null);
        }
        public static bool Glyph(object font,char ch){try{return FontProbe.HasCharacter(font,ch)||IlFonts.Ensure(font,ch);}catch(Exception){return false;}}
    }
    internal static class IlFonts
    {
        sealed class Attachment{public object List,Font;}
        static readonly List<Attachment> owned=new List<Attachment>();
        static readonly Dictionary<string,double> misses=new Dictionary<string,double>();
        static int NativeId(object value){return value is UnityEngine.Object o&&o!=null?o.GetInstanceID():0;}
        static object Fallbacks(object font){return IlApi.Get(font,"fallbackFontAssetTable");}
        static IEnumerable<object> Items(object list)
        {
            if(list==null)yield break;
            var t=list.GetType();var count=t.GetProperty("Count");var item=t.GetProperty("Item");
            if(count==null||item==null)yield break;
            int n=(int)count.GetValue(list,null);if(n<0||n>64)throw new InvalidOperationException("RA10_FONT_LIST_LIMIT");
            for(int i=0;i<n;i++)yield return item.GetValue(list,new object[]{i});
        }
        static bool Contains(object list,object font){int id=NativeId(font);return id!=0&&Items(list).Any(v=>NativeId(v)==id);}
        static bool LeadsTo(object start,object target)
        {
            var todo=new Queue<object>();var seen=new HashSet<int>();todo.Enqueue(start);int targetId=NativeId(target);
            while(todo.Count>0)
            {
                var f=todo.Dequeue();int id=NativeId(f);if(id==0)continue;if(id==targetId)return true;
                if(!seen.Add(id))continue;if(seen.Count>64)return true;
                foreach(var child in Items(Fallbacks(f)))todo.Enqueue(child);
            }
            return false;
        }
        static void Remove(object list,object font)
        {
            var m=list.GetType().GetMethods().FirstOrDefault(x=>x.Name=="Remove"&&x.GetParameters().Length==1);
            if(m!=null)m.Invoke(list,new[]{font});
        }
        static bool Attach(object primary,object font,char ch)
        {
            if(NativeId(primary)==NativeId(font)||!FontProbe.HasCharacter(font,ch)||LeadsTo(font,primary))return false;
            var property=primary.GetType().GetProperty("fallbackFontAssetTable");
            if(property==null||!property.CanRead)return false;
            var list=property.GetValue(primary,null);
            if(list==null)
            {
                if(!property.CanWrite)return false;
                list=Activator.CreateInstance(property.PropertyType);property.SetValue(primary,list,null);
            }
            if(Contains(list,font))return FontProbe.HasCharacter(primary,ch);
            if(owned.Count>=128||Items(list).Count()>=64)return false;
            var add=list.GetType().GetMethods().FirstOrDefault(x=>x.Name=="Add"&&x.GetParameters().Length==1);
            if(add==null)return false;
            add.Invoke(list,new[]{font});
            try
            {
                if(FontProbe.HasCharacter(primary,ch)){owned.Add(new Attachment{List=list,Font=font});return true;}
            }catch(Exception){}
            Remove(list,font);return false;
        }
        static readonly Dictionary<Type,List<object>> fonts=new Dictionary<Type,List<object>>();
        static readonly Dictionary<Type,double> retry=new Dictionary<Type,double>();
        static readonly Stopwatch clock=Stopwatch.StartNew();
        public static int Count{get{return owned.Count;}}
        public static bool Ensure(object primary,char ch)
        {
            if(primary==null||ch<160||ch>0x024f&&!(ch>=0x2000&&ch<=0x206f))return false;
            var type=primary.GetType();if(!type.FullName.StartsWith("TMPro.",StringComparison.Ordinal))return false;
            List<object> list;double next;var now=clock.Elapsed.TotalSeconds;
            if(!retry.TryGetValue(type,out next)||now>=next)
            {
                retry[type]=now+10;list=new List<object>();fonts[type]=list;
                var loaded=Resources.FindObjectsOfTypeAll(Il2CppType.From(type));
                for(int i=0;i<loaded.Length&&i<512&&list.Count<64;i++)
                {var v=IlApi.Cast(loaded[i],type);if(v!=null)list.Add(v);}
            }
            if(!fonts.TryGetValue(type,out list))return false;
            var key=NativeId(primary)+":"+((int)ch);double until;
            if(misses.TryGetValue(key,out until)&&now<until)return false;
            foreach(var candidate in list)if(Attach(primary,candidate,ch))return true;
            if(misses.Count<4096)misses[key]=now+10;return false;
        }
        public static void Release()
        {
            foreach(var a in owned)try{if(Contains(a.List,a.Font))Remove(a.List,a.Font);}catch(Exception){}
            owned.Clear();fonts.Clear();retry.Clear();misses.Clear();
        }
    }
    internal sealed class IlRegistry
    {
        sealed class Family
        {
            public Type Type;public string Kind;public PropertyInfo Text,Font;public bool Input,Script;
        }
        readonly List<Family> families=new List<Family>();
        sealed class Script{public string Resource,Context,Text;}
        readonly Queue<Script> scripts=new Queue<Script>();
        readonly HashSet<string> scriptKeys=new HashSet<string>();
        public int ScriptsLocated{get{return scriptKeys.Count;}}
        public int ScriptsPending{get{return scripts.Count;}}
        readonly Dictionary<int,ComponentSurface> texts=new Dictionary<int,ComponentSurface>();
        readonly Dictionary<int,Component> inputs=new Dictionary<int,Component>();
        readonly HashSet<int> protectedIds=new HashSet<int>();
        readonly Queue<ComponentSurface> changes=new Queue<ComponentSurface>();
        readonly HashSet<string> changeKeys=new HashSet<string>();
        IEnumerator<Component> discovery;
        int generation=-1,active=-1,cursor;
        double nextWalk;
        bool privacyReady;
        ComponentSurface[] snapshot=new ComponentSurface[0];
        public int Visits,Scanned,Errors,Queries;
        public bool Discovering{get{return discovery!=null;}}
        public bool Ready{get{return privacyReady;}}
        public IlRegistry()
        {
            foreach(var n in new[]{"UnityEngine.UI.InputField","TMPro.TMP_InputField","UnityEngine.UI.Text","TMPro.TMP_Text","UnityEngine.TextMesh","Fungus.Say","Fungus.Menu"})
            {
                var t=IlApi.Type(n);if(t==null)continue;
                bool input=n.EndsWith("InputField",StringComparison.Ordinal);
                bool script=n.StartsWith("Fungus.",StringComparison.Ordinal);
                var text=t.GetProperty(n=="Fungus.Say"?"storyText":"text");var font=t.GetProperty("font");
                if(!input&&(text==null||text.PropertyType!=typeof(string)||text.GetSetMethod()==null||(!script&&font==null)))continue;
                families.Add(new Family{Type=t,Kind=n.StartsWith("TMPro.")?"tmp":n.EndsWith("TextMesh")?"textmesh":"ugui",Input=input,Script=script,Text=text,Font=font});
            }
        }
        public IEnumerable<Type> HookTypes{get{return families.Select(f=>f.Type).Concat(new[]{IlApi.Type("TMPro.TextMeshProUGUI"),IlApi.Type("TMPro.TextMeshPro")}.Where(t=>t!=null)).Distinct();}}
        public void Track(object raw)
        {
            var native=raw as Component;if(native==null||native.gameObject==null)return;
            int id=native.GetInstanceID();
            if(texts.TryGetValue(id,out var existing)){Queue(existing);return;}
            foreach(var f in families)
            {
                var c=IlApi.Cast(native,f.Type) as Component;if(c==null)continue;
                if(f.Input)
                {if(inputs.Count<8192||inputs.ContainsKey(id))inputs[id]=c;else{privacyReady=false;Errors++;}return;}
                if(f.Script)
                {
                    if(scriptKeys.Count>=8192)return;
                    var ctx=NativeIdentity.Context(c,0);var text=f.Text.GetValue(c,null) as string;
                    if(ctx==null||!LanguageEvidence.Natural(text))return;
                    var key=Identity.Hash(ctx,text);
                    if(scriptKeys.Add(key))scripts.Enqueue(new Script{Resource="runtime-script/"+f.Type.FullName.Replace('.','-').ToLowerInvariant(),Context=ctx+"|field:"+f.Text.Name,Text=text});
                    return;
                }
                if(texts.Count>=8192){Errors++;return;}
                int ordinal=0;var peers=c.GetComponents(Il2CppType.From(f.Type));
                for(int i=0;i<peers.Length;i++)if(peers[i]==c){ordinal=i;break;}
                var captured=c;
                var surface=new ComponentSurface(c,f.Kind,()=>captured.gameObject.activeInHierarchy&&((captured.TryCast<Behaviour>()?.isActiveAndEnabled)??true),
                    ()=>(string)f.Text.GetValue(captured,null),v=>f.Text.SetValue(captured,v,null),
                    ch=>IlApi.Glyph(f.Font.GetValue(captured,null),ch),()=>Protected(captured),()=>ordinal);
                texts[id]=surface;Queue(surface);return;
            }
        }
        void Queue(ComponentSurface s){if(changes.Count<8192&&changeKeys.Add(s.Slot))changes.Enqueue(s);}
        bool Protected(Component c)
        {
            if(!privacyReady||c==null||protectedIds.Contains(c.GetInstanceID()))return true;
            int depth=0;
            for(var n=c.transform;n!=null;n=n.parent)
            {
                if(++depth>64||NativeIdentity.SensitiveName(n.name))return true;
                foreach(var f in families)if(f.Input&&n.GetComponents(Il2CppType.From(f.Type)).Length!=0)return true;
            }
            return false;
        }
        bool RefreshInputs()
        {
            protectedIds.Clear();
            try
            {
                foreach(var input in inputs.Values)
                {
                    if(input==null)continue;
                    foreach(var key in new[]{"textComponent","placeholder"})
                    {
                        var p=input.GetType().GetProperty(key);if(p==null||!p.CanRead)return false;
                        var c=p.GetValue(input,null) as Component;if(c!=null)protectedIds.Add(c.GetInstanceID());
                    }
                }
                return true;
            }catch(Exception){Errors++;return false;}
        }
        IEnumerable<Component> Walk()
        {
            // Bootstrap detached input text and persistent labels once per
            // scene-generation, never in a text hook or per-frame global loop.
            foreach(var f in families)
            {
                Queries++;
                var objects=Resources.FindObjectsOfTypeAll(Il2CppType.From(f.Type));
                if(objects.Length>8192)throw new InvalidOperationException("RA10_IL2CPP_COMPONENT_LIMIT");
                yield return null;
                foreach(var item in objects)
                {
                    var c=IlApi.Cast(item,f.Type) as Component;
                    if(c!=null&&c.gameObject!=null&&c.gameObject.scene.IsValid())yield return c;
                }
            }
        }
        public void Step(double now)
        {
            int count=SceneManager.sceneCount,scene=SceneManager.GetActiveScene().handle;
            if(discovery==null&&(count!=generation||scene!=active||now>=nextWalk))
            {
                generation=count;active=scene;nextWalk=now+30;privacyReady=false;
                discovery=Walk().GetEnumerator();
            }
            if(discovery==null)return;
            var watch=Stopwatch.StartNew();
            try
            {
                for(int n=0;n<24&&watch.Elapsed.TotalMilliseconds<.75;n++)
                {
                    if(!discovery.MoveNext()){discovery.Dispose();discovery=null;
                    foreach(var key in texts.Where(x=>!x.Value.Exists).Select(x=>x.Key).ToArray())texts.Remove(key);
                    foreach(var key in inputs.Where(x=>x.Value==null).Select(x=>x.Key).ToArray())inputs.Remove(key);
                    privacyReady=RefreshInputs();snapshot=texts.Values.ToArray();break;}
                    Visits++;var c=discovery.Current;if(c!=null)Track(c);
                }
            }
            catch(Exception){Errors++;privacyReady=false;discovery.Dispose();discovery=null;nextWalk=now+10;}
        }
        public void Observe(Presentation p,IRuntimePreparation bridge,Stopwatch budget)
        {
            if(!privacyReady||!RefreshInputs())return;
            for(int i=0;i<8&&scripts.Count>0&&budget.Elapsed.TotalMilliseconds<1;i++)
            {
                var item=scripts.Peek();if(!bridge.Prepare(item.Resource,item.Context,item.Text,p.SourceLocale))break;scripts.Dequeue();
            }
            p.PumpPending(()=>budget.Elapsed.TotalMilliseconds<2);
            int n=0;
            while(changes.Count>0&&n++<24&&budget.Elapsed.TotalMilliseconds<2)
            {var s=changes.Dequeue();changeKeys.Remove(s.Slot);if(s.Alive){Scanned++;p.Observe(s);}}
            int max=Math.Min(snapshot.Length,24);
            while(max-->0&&budget.Elapsed.TotalMilliseconds<2)
            {if(cursor>=snapshot.Length)cursor=0;var s=snapshot[cursor++];if(s.Alive){Scanned++;p.Observe(s);}}
        }
    }
    internal sealed class IlHooks : IDisposable
    {
        static IlRegistry registry;
        static int mainThread;
        readonly Harmony harmony=new Harmony("pe.servidor.unityra.fix10.il2cpp");
        public int Methods,Errors;public static int Events;
        public IlHooks(IlRegistry r,Action<string> log)
        {
            registry=r;mainThread=System.Threading.Thread.CurrentThread.ManagedThreadId;
            foreach(var t in r.HookTypes)
                foreach(var m in t.GetMethods(BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.DeclaredOnly))
                {
                    if(m.IsAbstract||m.ContainsGenericParameters)continue;
                    var args=m.GetParameters();
                    try
                    {
                        string hook=null;bool prefix=false;
                        if((m.Name=="set_text"&&args.Length==1&&args[0].ParameterType==typeof(string))||((m.Name=="Awake"||m.Name=="OnEnable")&&args.Length==0))hook="Changed";
                        else if(m.Name=="set_maxVisibleCharacters"&&args.Length==1&&args[0].ParameterType==typeof(int)){hook="Visible";prefix=true;}
                        else if((m.Name=="OnPreRenderCanvas"||m.Name=="GenerateTextMesh")&&args.Length==0){hook="Render";prefix=true;}
                        if(hook==null)continue;
                        var hm=new HarmonyMethod(typeof(IlHooks).GetMethod(hook,BindingFlags.Static|BindingFlags.NonPublic));
                        if(prefix)harmony.Patch(m,prefix:hm);else harmony.Patch(m,postfix:hm);
                        Methods++;
                    }catch(Exception){Errors++;}
                }
            log("RA10_IL2CPP_HOOKS="+Methods+"|failed="+Errors);
        }
        static void Changed(object __instance)
        {if(RevealLease.IsWriting||System.Threading.Thread.CurrentThread.ManagedThreadId!=mainThread)return;try{Events++;RevealLease.GameTextChanged(__instance);registry?.Track(__instance);}catch(Exception){}}
        static void Visible(object __instance,ref int __0){if(System.Threading.Thread.CurrentThread.ManagedThreadId!=mainThread)return;__0=RevealLease.BeforeGameVisibleWrite(__instance,__0);}
        static void Render(object __instance){if(System.Threading.Thread.CurrentThread.ManagedThreadId!=mainThread)return;try{registry?.Track(__instance);RevealLease.BeforeRender(__instance);}catch(Exception){}}
        public void Dispose(){try{harmony.UnpatchSelf();}finally{registry=null;}}
    }
    internal sealed class IlHud
    {
        readonly UsefulPreparation gate=new UsefulPreparation();
        bool expanded,skip;
        readonly Type gui=IlApi.Type("UnityEngine.GUI");
        readonly Type utility=IlApi.Type("UnityEngine.GUIUtility");
        MethodInfo button,box,label;
        public IlHud()
        {
            if(gui==null)return;
            button=gui.GetMethod("Button",new[]{typeof(Rect),typeof(string)});
            box=gui.GetMethod("Box",new[]{typeof(Rect),typeof(string)});
            label=gui.GetMethod("Label",new[]{typeof(Rect),typeof(string)});
        }
        bool Button(Rect r,string text){return (bool)button.Invoke(null,new object[]{r,text});}
        void Label(Rect r,string text){label.Invoke(null,new object[]{r,text});}
        public bool Draw(HudView view,Action<string> locale)
        {
            if(button==null||box==null||label==null)return false;
            float width=Math.Min(540,Math.Max(260,Screen.width-24)),x=Math.Max(8,Screen.width-width-12);
            var depth=gui.GetProperty("depth");var old=depth?.GetValue(null,null);
            try
            {
                depth?.SetValue(null,-10000,null);
                if(Button(new Rect(Math.Max(8,Screen.width-212),12,200,36),"IA Traductora | F10"))expanded=!expanded;
                // Event handling via the game's generated interop, no optional
                // IMGUI assembly is linked into this adapter at compile time.
                var eventType=IlApi.Type("UnityEngine.Event");var ev=eventType?.GetProperty("current")?.GetValue(null,null);
                if(ev!=null&&IlApi.Get(ev,"type")?.ToString()=="KeyDown"&&IlApi.Get(ev,"keyCode")?.ToString()=="F10")
                {expanded=!expanded;ev.GetType().GetMethod("Use",Type.EmptyTypes)?.Invoke(ev,null);}
                bool preparing=!skip&&gate.Visible(view);float y=54;
                if(preparing)
                {
                    box.Invoke(null,new object[]{new Rect(x,y,width,118),""});
                    Label(new Rect(x+10,y+8,width-20,72),"Preparacion inicial: "+gate.Remaining(view.Elapsed)+" s\n"+gate.Phase(view)+"\nListos: "+view.PreparedInClient+" | En cola: "+view.Worker.Pending);
                    if(Button(new Rect(x+10,y+83,width-20,27),"Continuar sin esperar"))skip=true;
                    y+=126;
                }
                if(!expanded)return true;
                box.Invoke(null,new object[]{new Rect(x,y,width,350),""});
                Label(new Rect(x+10,y+8,width-20,260),view.Summary());
                float part=(width-32)/3;
                if(Button(new Rect(x+8,y+275,part,28),"Automatico"))locale("auto");
                if(Button(new Rect(x+16+part,y+275,part,28),"Ingles"))locale("en");
                if(Button(new Rect(x+24+part*2,y+275,part,28),"Japones"))locale("ja");
                if(Button(new Rect(x+10,y+310,width-20,27),"Copiar diagnostico"))utility?.GetProperty("systemCopyBuffer")?.SetValue(null,view.Summary(),null);
                return true;
            }
            finally{if(old!=null)depth.SetValue(null,old,null);}
        }
    }
    internal sealed class Il2CppSession : IDisposable
    {
        readonly LocalBridge bridge;
        readonly Presentation presentation;
        readonly IlRegistry registry;
        readonly IlHooks hooks;
        readonly IlHud hud=new IlHud();
        readonly Stopwatch clock=Stopwatch.StartNew();
        readonly CaptureCadence cadence=new CaptureCadence();
        readonly Action<string> log;
        double nextReport;
        int errors;
        bool disposed,hudReady,hudError;
        public Il2CppSession(string locale,Action<string> logger)
        {
            log=logger;BootRecord.Mark("il2cpp-driver-start");
            string exe;using(var self=Process.GetCurrentProcess())exe=self.MainModule.FileName;
            bridge=new LocalBridge(exe,"IL2CPP",log);
            presentation=new Presentation(bridge,()=>clock.Elapsed.TotalSeconds,locale);
            registry=new IlRegistry();hooks=new IlHooks(registry,log);
        }
        public void Tick()
        {
            if(disposed)return;double now=clock.Elapsed.TotalSeconds;
            try
            {
                registry.Step(now);
                if(!cadence.Begin(now))return;
                var budget=Stopwatch.StartNew();registry.Observe(presentation,bridge,budget);cadence.Record(budget.Elapsed.TotalMilliseconds);
                if(now>=nextReport)
                {
                    presentation.Prune(now);var s=presentation.Stats("IL2CPP");
                    s.Scanned=registry.Scanned;s.CaptureErrors=registry.Errors+errors;s.ElapsedMS=(int)Math.Min(int.MaxValue,now*1000);
                    s.HookMethods=hooks.Methods;s.HookEvents=IlHooks.Events;s.FontFallbacks=IlFonts.Count;
                    s.CapturePasses=cadence.Passes;s.CaptureMaxUS=cadence.MaxMicroseconds;s.DiscoveryVisits=registry.Visits;s.DiscoveryGlobalQueries=registry.Queries;
                    bridge.Report(s);nextReport=now+1;
                }
            }catch(Exception){errors++;}
        }
        public void Draw()
        {
            if(disposed)return;
            bool ok=hud.Draw(new HudView{Worker=bridge.Snapshot,Elapsed=clock.Elapsed.TotalSeconds,Discovering=registry.Discovering||registry.ScriptsPending>0,ScriptsLocated=registry.ScriptsLocated,ScriptsPrepared=bridge.PreparedRuntimeCount,ScriptsPending=registry.ScriptsPending+bridge.PendingRuntimeCount,
                PreparedInClient=bridge.PreparedCount,Observed=presentation.Observed,Applied=presentation.Applied,Excluded=presentation.Excluded,
                FontRejected=presentation.FontRejected,Errors=presentation.Errors,Scanned=registry.Scanned,CaptureErrors=registry.Errors+errors,
                Locale=presentation.SourceLocale,HookMethods=hooks.Methods,HookEvents=IlHooks.Events,HookErrors=hooks.Errors,
                RevealAdjustments=RevealLease.Adjustments,StartupReleased=presentation.StartupReleased},
                value=>presentation.ChangeLocale(value));
            if(ok&&!hudReady){hudReady=true;BootRecord.Mark("il2cpp-hud-visible");}
            else if(!ok&&!hudError){hudError=true;BootRecord.Mark("il2cpp-hud-api-unavailable");log("RA10_IL2CPP_HUD_API_UNAVAILABLE");}
        }
        public void HudFailure(Exception e){if(!hudError){hudError=true;BootRecord.Mark("il2cpp-hud-failed");log(BootDiagnosis.Category(e));}}
        public void Dispose(){if(disposed)return;disposed=true;presentation.RestoreAll();hooks.Dispose();IlFonts.Release();bridge.Dispose();}
    }
}
#endif
