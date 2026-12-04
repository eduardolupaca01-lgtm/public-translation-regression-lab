#if RA_REFLECT_UI && !RA_IL2CPP
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Reflection;
using UnityEngine;
#if !RA_SHIM
using UnityEngine.SceneManagement;
#endif
namespace UnityRA.Native
{
    // Main-thread registry. Text observation never performs a global search.
    internal static class RuntimeObjectIndex
    {
        static readonly Dictionary<int,Component> texts=new Dictionary<int,Component>();
        static readonly Dictionary<int,Component> inputs=new Dictionary<int,Component>();
        static readonly Dictionary<string,Type> types=new Dictionary<string,Type>();
        static IEnumerator<Component> discovery;
        static bool started,invalid,privacyReady,textsBootstrapped;
        static volatile bool typesDirty;
        public static bool Ready{get{return started&&privacyReady&&!invalid;}}
        public static bool Complete{get{return started&&discovery==null&&!invalid;}}
        public static int Visits{get;private set;}
        public static int GlobalQueries{get;private set;}
        public static int Failures{get;private set;}
        public static int DiscoveryMaxUS{get;private set;}
        public static int TextCount{get{return texts.Count;}}
        public static Type Known(string name)
        {
            if(typesDirty){types.Clear();typesDirty=false;}
            Type value;if(types.TryGetValue(name,out value))return value;
            value=null;
            foreach(var a in AppDomain.CurrentDomain.GetAssemblies())
            {
                var found=a.GetType(name,false);if(found==null)continue;
                if(value!=null&&value!=found)throw new InvalidOperationException("RA08_AMBIGUOUS_API");
                value=found;
            }
            types[name]=value;return value;
        }
        public static bool IsInput(Component c)
        {
            for(var t=c.GetType();t!=null;t=t.BaseType)
                if(t.FullName=="UnityEngine.UI.InputField"||t.FullName=="TMPro.TMP_InputField")return true;
            return false;
        }
        public static bool IsText(Component c)
        {
            for(var t=c.GetType();t!=null;t=t.BaseType)
                if(t.FullName=="UnityEngine.UI.Text"||t.FullName=="TMPro.TMP_Text"||t.FullName=="UnityEngine.TextMesh")return true;
            return false;
        }
        public static void Track(Component c)
        {
            if(c==null||c.gameObject==null)return;
            var target=IsInput(c)?inputs:IsText(c)?texts:null;if(target==null)return;
            if(target.Count>=8192&&!target.ContainsKey(c.GetInstanceID())){invalid=true;Failures++;return;}
            target[c.GetInstanceID()]=c;
        }
        public static UnityEngine.Object[] Inputs(Type type){return Snapshot(inputs,type);}
        public static UnityEngine.Object[] Texts(Type type){return Snapshot(texts,type);}
        static UnityEngine.Object[] Snapshot(Dictionary<int,Component> items,Type type)
        {
            var result=new List<UnityEngine.Object>();var dead=new List<int>();
            foreach(var pair in items)
                if(pair.Value==null)dead.Add(pair.Key);
                else if(type.IsInstanceOfType(pair.Value))result.Add(pair.Value);
            foreach(var key in dead)items.Remove(key);
            return result.ToArray();
        }
        public static T[] Texts<T>() where T:Component
        {
            var raw=Texts(typeof(T));var result=new T[raw.Length];
            for(int i=0;i<raw.Length;i++)result[i]=(T)raw[i];return result;
        }
        static void AssemblyLoaded(object sender,AssemblyLoadEventArgs args){typesDirty=true;}
        public static void Begin()
        {
            if(started)return;
            started=true;invalid=false;privacyReady=false;types.Clear();
            AppDomain.CurrentDomain.AssemblyLoad+=AssemblyLoaded;
            discovery=Enumerate().GetEnumerator();
#if !RA_SHIM
            SceneManager.sceneLoaded+=SceneLoaded;SceneManager.sceneUnloaded+=SceneUnloaded;
#endif
        }
#if !RA_SHIM
        static void SceneLoaded(Scene scene,LoadSceneMode mode){Restart();}
        static void SceneUnloaded(Scene scene){Restart();}
#endif
        static void Restart()
        {
            privacyReady=false;
            if(discovery!=null)discovery.Dispose();discovery=Enumerate().GetEnumerator();
        }
        public static void Step()
        {
            Begin();if(discovery==null)return;var watch=Stopwatch.StartNew();
            try
            {
                for(int n=0;n<24&&watch.Elapsed.TotalMilliseconds<.75;n++)
                {
                    if(!discovery.MoveNext()){discovery.Dispose();discovery=null;privacyReady=true;break;}
                    Visits=(int)Math.Min(int.MaxValue,(long)Visits+1);Track(discovery.Current);
                }
            }
            catch(Exception){invalid=true;Failures++;if(discovery!=null)discovery.Dispose();discovery=null;}
            finally{DiscoveryMaxUS=Math.Max(DiscoveryMaxUS,(int)Math.Min(int.MaxValue,watch.Elapsed.TotalMilliseconds*1000));}
        }
        static IEnumerable<Component> Enumerate()
        {
#if RA_SHIM
            var snapshot=UnityEngine.Object.All.ToArray();
            foreach(var o in snapshot)yield return o as Component;
#else
            // Input snapshots occur once per scene generation, never per text
            // notification. This preserves detached placeholder protections.
            foreach(var name in new[]{"UnityEngine.UI.InputField","TMPro.TMP_InputField"})
            {
                var type=Known(name);if(type==null)continue;
                GlobalQueries++;var all=Resources.FindObjectsOfTypeAll(type);
                if(all.Length>8192)throw new InvalidOperationException("RA08_INPUT_LIMIT");
                yield return null;
                foreach(var item in all)yield return item as Component;
            }
            privacyReady=true;
            // One bootstrap includes pre-existing DontDestroyOnLoad labels.
            // Later scenes use resumable traversal and lifecycle notifications.
            if(!textsBootstrapped)
            {
                textsBootstrapped=true;
                foreach(var name in new[]{"UnityEngine.UI.Text","TMPro.TMP_Text","UnityEngine.TextMesh"})
                {
                    var type=Known(name);if(type==null)continue;
                    GlobalQueries++;var all=UnityEngine.Object.FindObjectsOfType(type);
                    if(all.Length>8192)throw new InvalidOperationException("RA08_TEXT_LIMIT");
                    yield return null;
                    foreach(var item in all)yield return item as Component;
                }
            }
            int count=SceneManager.sceneCount;
            for(int si=0;si<count;si++)
            {
                var scene=SceneManager.GetSceneAt(si);if(!scene.IsValid()||!scene.isLoaded)continue;
                var roots=new List<GameObject>();scene.GetRootGameObjects(roots);yield return null;
                foreach(var root in roots)
                {
                    if(root==null)continue;
                    var stack=new Stack<KeyValuePair<Transform,int>>();
                    var node=root.transform;int child=-1;
                    while(node!=null)
                    {
                        if(child==-1)
                        {
                            var components=node.GetComponents<Component>();
                            if(components.Length>1024)throw new InvalidOperationException("RA08_COMPONENT_LIMIT");
                            foreach(var c in components)yield return c;
                            child=0;
                        }
                        if(node!=null&&child<node.childCount)
                        {
                            if(stack.Count>=256)throw new InvalidOperationException("RA08_HIERARCHY_LIMIT");
                            stack.Push(new KeyValuePair<Transform,int>(node,child+1));node=node.GetChild(child);child=-1;
                        }
                        else
                        {
                            if(stack.Count==0)break;
                            var old=stack.Pop();node=old.Key;child=old.Value;
                        }
                        yield return null;
                    }
                }
            }
#endif
        }
        public static void Reset()
        {
#if !RA_SHIM
            if(started){SceneManager.sceneLoaded-=SceneLoaded;SceneManager.sceneUnloaded-=SceneUnloaded;}
#endif
            if(discovery!=null)discovery.Dispose();discovery=null;
            if(started)AppDomain.CurrentDomain.AssemblyLoad-=AssemblyLoaded;
            texts.Clear();inputs.Clear();types.Clear();started=false;invalid=false;typesDirty=false;privacyReady=false;textsBootstrapped=false;
            Visits=GlobalQueries=Failures=DiscoveryMaxUS=0;
        }
#if RA_SHIM
        public static void DiscoverFixture()
        {
            Reset();Begin();for(int i=0;i<10000&&!Complete;i++)Step();
            if(!Complete)throw new Exception("RA08_FIX8_DISCOVERY_FIXTURE");
        }
#endif
    }
}
#endif
