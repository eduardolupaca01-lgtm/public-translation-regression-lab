using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Text;
using UnityEngine;
#if RA_UGUI
using UnityEngine.UI;
#endif
#if RA_TMP
using TMPro;
#endif
#if RA_UITOOLKIT && !RA_IL2CPP
using UnityEngine.UIElements;
using System.Runtime.CompilerServices;
#endif

namespace UnityRA.Native
{
    // Unity calls are exclusively on the Unity main thread.
    internal sealed class ComponentSurface : ISurface
    {
        readonly Component component;
        readonly Func<bool> visible;
        readonly Func<string> read;
        readonly Action<string> write;
        readonly Func<char,bool> glyph;
        readonly Func<bool> protectedField;
        readonly Func<int> ordinal;
        public string Kind {get;private set;}
        public ComponentSurface(Component c,string kind,Func<bool> active,Func<string> get,Action<string> set,Func<char,bool> font,Func<bool> excluded,Func<int> order)
        {component=c;Kind=kind;visible=active;read=get;write=set;glyph=font;protectedField=excluded;ordinal=order;}
        public string Slot {get{return Kind+":"+component.GetInstanceID();}}
        public string Context {get{return NativeIdentity.Context(component,ordinal());}}
        public bool Alive {get{return component!=null&&component.gameObject!=null&&component.gameObject.activeInHierarchy&&visible();}}
        public bool EditableOrSensitive {get{return protectedField()||NativeIdentity.Sensitive(component.transform);}}
        public string Read(){return read();}
        public void Set(string value){write(value);}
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
            bool inTag=false;
            for(int i=0;i<text.Length;i++)
            {
                char c=text[i];
                if(c=='<'){if(inTag)return false;inTag=true;continue;}
                if(inTag){if(c=='>')inTag=false;continue;}
                if(char.IsWhiteSpace(c))continue;
                if(char.IsSurrogate(c)||!glyph(c))return false;
            }
            return !inTag;
        }
    }

    internal sealed class FieldProtection
    {
        readonly HashSet<int> external=new HashSet<int>();
        void Protect(Component c){if(c!=null)external.Add(c.GetInstanceID());}
        public bool Refresh()
        {
            external.Clear();
            try
            {
#if RA_UGUI
                foreach(var input in UnityEngine.Object.FindObjectsOfType<InputField>())
                {if(input==null)continue;Protect(input.textComponent);Protect(input.placeholder);}
#endif
#if RA_TMP
                foreach(var input in UnityEngine.Object.FindObjectsOfType<TMP_InputField>())
                {if(input==null)continue;Protect(input.textComponent);Protect(input.placeholder);}
#endif
#if RA_REFLECT_UI && !RA_IL2CPP
                if(!ReflectionUI.ProtectInputs(Protect))return false;
#endif
                return true;
            }
            catch(Exception){return false;}
        }
        public bool Protected(Component c)
        {
            if(c==null||external.Contains(c.GetInstanceID()))return true;
#if RA_REFLECT_UI && !RA_IL2CPP
            if(ReflectionUI.IsInput(c))return true;
#endif
#if RA_UGUI
            if(c.GetComponentInParent<InputField>()!=null)return true;
#endif
#if RA_TMP
            if(c.GetComponentInParent<TMP_InputField>()!=null)return true;
#endif
#if RA_NGUI && !RA_IL2CPP
            if(NguiSurface.IsInput(c))return true;
#endif
            return false;
        }
    }

    internal sealed class SurfaceScanner
    {
        readonly FieldProtection protection=new FieldProtection();
        readonly Dictionary<string,int> offsets=new Dictionary<string,int>();
        const int PerKind=1024;
        int Begin(string key,int length)
        {int old;offsets.TryGetValue(key,out old);return length>0?old%length:0;}
        void Finish(string key,int length,int start){offsets[key]=length==0?0:(start+Math.Min(length,PerKind))%length;}
        public List<ISurface> Scan()
        {
            var result=new List<ISurface>();
            if(!protection.Refresh())return result;
            // Scan each type independently so an unavailable optional API
            // does not disable all of the other surfaces.
#if RA_UGUI
            try
            {
                var a=UnityEngine.Object.FindObjectsOfType<Text>();int start=Begin("ugui",a.Length);
                for(int i=0;i<Math.Min(a.Length,PerKind);i++)
                {
                    var t=a[(start+i)%a.Length];if(t==null)continue;
                    result.Add(new ComponentSurface(t,"ugui",()=>t.isActiveAndEnabled,()=>t.text,v=>t.text=v,
                        ch=>t.font!=null&&t.font.HasCharacter(ch),()=>protection.Protected(t),()=>TextOrdinal(t)));
                }
                Finish("ugui",a.Length,start);
            }catch(Exception){}
#endif
#if RA_TMP
            try
            {
                var a=UnityEngine.Object.FindObjectsOfType<TMP_Text>();int start=Begin("tmp",a.Length);
                for(int i=0;i<Math.Min(a.Length,PerKind);i++)
                {
                    var t=a[(start+i)%a.Length];if(t==null)continue;
                    result.Add(new ComponentSurface(t,"tmp",()=>t.isActiveAndEnabled,()=>t.text,v=>t.text=v,
                        ch=>t.font!=null&&t.font.HasCharacter((int)ch),()=>protection.Protected(t),()=>TmpOrdinal(t)));
                }
                Finish("tmp",a.Length,start);
            }catch(Exception){}
#endif
#if RA_TEXTMESH
            try
            {
                var a=UnityEngine.Object.FindObjectsOfType<TextMesh>();int start=Begin("textmesh",a.Length);
                for(int i=0;i<Math.Min(a.Length,PerKind);i++)
                {
                    var t=a[(start+i)%a.Length];if(t==null)continue;
                    result.Add(new ComponentSurface(t,"textmesh",()=>{var r=t.GetComponent<Renderer>();return r!=null&&r.enabled;},
                        ()=>t.text,v=>t.text=v,ch=>t.font!=null&&t.font.HasCharacter(ch),
                        ()=>protection.Protected(t),()=>MeshOrdinal(t)));
                }
                Finish("textmesh",a.Length,start);
            }catch(Exception){}
#endif
#if RA_REFLECT_UI && !RA_IL2CPP
            try{ReflectionUI.Collect(result,protection,Begin,Finish);}catch(Exception){}
#endif
#if RA_NGUI && !RA_IL2CPP
            try{NguiSurface.Collect(result,protection,PerKind);}catch(Exception){}
#endif
#if RA_UITOOLKIT && !RA_IL2CPP
            try{ToolkitSurface.Collect(result,protection,PerKind);}catch(Exception){}
#endif
            return result;
        }
#if RA_UGUI
        static int TextOrdinal(Text t)
        {var a=t.GetComponents<Text>();for(int i=0;i<a.Length;i++)if(a[i]==t)return i;return -1;}
#endif
#if RA_TMP
        static int TmpOrdinal(TMP_Text t)
        {var a=t.GetComponents<TMP_Text>();for(int i=0;i<a.Length;i++)if(a[i]==t)return i;return -1;}
#endif
#if RA_TEXTMESH
        static int MeshOrdinal(TextMesh t)
        {var a=t.GetComponents<TextMesh>();for(int i=0;i<a.Length;i++)if(a[i]==t)return i;return -1;}
#endif
    }

#if RA_NGUI && !RA_IL2CPP
    // NGUI has no stable shared assembly layout. Limit reflection to the
    // exact known UILabel/UIInput names and their verified public properties.
    internal static class NguiSurface
    {
        static Type Known(string name)
        {
            Type found=null;
            foreach(var a in AppDomain.CurrentDomain.GetAssemblies())
            {
                var candidate=a.GetType(name,false);
                if(candidate==null)continue;
                if(found!=null||!typeof(MonoBehaviour).IsAssignableFrom(candidate))return null;
                found=candidate;
            }
            return found;
        }
        public static bool IsInput(Component c)
        {var t=Known("UIInput");return t!=null&&c.GetComponentInParent(t)!=null;}
        public static void Collect(List<ISurface> list,FieldProtection protection,int cap)
        {
            var label=Known("UILabel");var input=Known("UIInput");if(label==null||input==null)return;
            var text=label.GetProperty("text");var font=label.GetProperty("trueTypeFont");
            if(text==null||text.PropertyType!=typeof(string)||!text.CanRead||!text.CanWrite||font==null||!typeof(Font).IsAssignableFrom(font.PropertyType))return;
            var found=UnityEngine.Object.FindObjectsOfType(label);
            for(int i=0;i<Math.Min(cap,found.Length);i++)
            {
                var c=found[i] as MonoBehaviour;if(c==null)continue;
                list.Add(new ComponentSurface(c,"ngui",()=>c.isActiveAndEnabled,()=>text.GetValue(c,null) as string,v=>text.SetValue(c,v,null),
                    ch=>{var f=font.GetValue(c,null) as Font;return f!=null&&f.HasCharacter(ch);},
                    ()=>protection.Protected(c)||c.GetComponentInParent(input)!=null,()=>{var a=c.GetComponents(label);for(int n=0;n<a.Length;n++)if(a[n]==c)return n;return -1;}));
            }
        }
    }
#endif
#if RA_UITOOLKIT && !RA_IL2CPP
    // UI Toolkit is a separately compiled Mono profile. Only Label and Button
    // with a provable legacy Font are candidates; never TextField or bindings.
    internal sealed class ToolkitSurface : ISurface
    {
        readonly UIDocument doc;readonly TextElement element;readonly VisualElement root;
        readonly FieldProtection protection;
        ToolkitSurface(UIDocument d,VisualElement r,TextElement e,FieldProtection guard)
        {doc=d;root=r;element=e;protection=guard;}
        public string Kind{get{return "uitoolkit";}}
        public string Slot{get{return "uitoolkit:"+doc.GetInstanceID()+":"+RuntimeHelpers.GetHashCode(element);}}
        public string Context
        {
            get{
                var owner=NativeIdentity.Context(doc,0);if(owner==null)return null;
                var indices=new List<int>();var e=(VisualElement)element;
                for(int depth=0;e!=null&&depth<64;depth++)
                {
                    if(e==root){indices.Reverse();return owner+"|"+string.Join("/",indices);}
                    var parent=e.parent;if(parent==null||parent.childCount>8192)return null;
                    int index=parent.IndexOf(e);if(index<0)return null;
                    indices.Add(index);e=parent;
                }
                return null;
            }
        }
        public bool Alive
        {
            get{
                if(doc==null||!doc.isActiveAndEnabled||doc.rootVisualElement!=root||element.panel==null||Context==null)return false;
                int depth=0;for(var e=(VisualElement)element;e!=null;e=e.parent)
                {if(++depth>64||!e.visible||e.resolvedStyle.display==DisplayStyle.None)return false;if(e==root)return true;}
                return false;
            }
        }
        public bool EditableOrSensitive
        {
            get{
                if(protection.Protected(doc)||NativeIdentity.Sensitive(doc.transform))return true;
                int n=0;
                for(var e=(VisualElement)element;e!=null;e=e.parent)
                {
                    if(n++>=64||e is TextField||NativeIdentity.SensitiveName(e.name))return true;
                    // Do not translate arbitrary fields, list value displays,
                    // or user editable text in composite controls.
                    var name=e.GetType().Name;
                    if(name.Contains("Field")||name.Contains("Input")||name.Contains("Dropdown"))return true;
                }
                return false;
            }
        }
        public string Read(){return element.text;}
        public void Set(string value){element.text=value;}
        public bool CanRender(string value){var f=element.resolvedStyle.unityFont;return f!=null&&NativeIdentity.Glyphs(value,c=>f.HasCharacter(c));}
        public Unit PreparedProof(string original){return null;}
        public static void Collect(List<ISurface> list,FieldProtection guard,int cap)
        {
            int visited=0,added=0;
            foreach(var doc in UnityEngine.Object.FindObjectsOfType<UIDocument>())
            {
                if(doc==null||doc.rootVisualElement==null)continue;
                var root=doc.rootVisualElement;
                var stack=new Stack<KeyValuePair<VisualElement,string>>();
                stack.Push(new KeyValuePair<VisualElement,string>(root,"0"));
                while(stack.Count>0&&visited++<8192&&added<cap)
                {
                    var v=stack.Pop();var e=v.Key;
                    if(e.GetType()==typeof(UnityEngine.UIElements.Label)||e.GetType()==typeof(UnityEngine.UIElements.Button))
                    {list.Add(new ToolkitSurface(doc,root,(TextElement)e,guard));added++;}
                    for(int n=Math.Min(e.childCount,1024)-1;n>=0;n--)
                        stack.Push(new KeyValuePair<VisualElement,string>(e.ElementAt(n),v.Value+"/"+n));
                }
                if(visited>=8192||added>=cap)break;
            }
        }
    }
#endif

    internal sealed class UnitySession : IDisposable
    {
        readonly LocalBridge bridge;
        readonly Presentation presentation;
        readonly Stopwatch elapsed=Stopwatch.StartNew();
        readonly SurfaceScanner scanner=new SurfaceScanner();
        readonly Action<string> log;
        readonly string backend;
        List<ISurface> batch=new List<ISurface>();
        int cursor;
        double nextScan,nextReport;
        bool disposed;
        public UnitySession(string backend,string locale,Action<string> report)
        {
            log=report??(_=>{});this.backend=backend;
            string exe;
            using(var self=Process.GetCurrentProcess())exe=self.MainModule.FileName;
            bridge=new LocalBridge(exe,backend,log);
            presentation=new Presentation(bridge,()=>elapsed.Elapsed.TotalSeconds,locale);
        }
        public void Tick()
        {
            if(disposed)return;
            double now=elapsed.Elapsed.TotalSeconds;
            if(cursor>=batch.Count&&now>=nextScan)
            {batch=scanner.Scan();cursor=0;nextScan=now+1;presentation.Prune(now);}
            var frame=Stopwatch.StartNew();
            int count=0;
            while(cursor<batch.Count&&count++<48&&frame.Elapsed.TotalMilliseconds<2)
                presentation.Observe(batch[cursor++]);
            if(now>=nextReport)
            {bridge.Report(presentation.Stats(backend));log(presentation.Summary());nextReport=now+5;}
#if RA_LEGACY_INPUT
            try{if(Input.GetKeyDown(KeyCode.F10))log(presentation.Summary());}catch(Exception){}
#endif
        }
        public void Dispose()
        {
            if(disposed)return;
            disposed=true;presentation.RestoreAll();bridge.Dispose();
        }
    }
}
