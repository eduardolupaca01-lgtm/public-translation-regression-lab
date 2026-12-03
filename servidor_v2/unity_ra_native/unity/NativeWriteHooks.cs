#if RA_NATIVE_HOOKS && !RA_IL2CPP
using System;
using System.Collections.Generic;
using System.Reflection;
using System.Threading;
using HarmonyLib;
using UnityEngine;
namespace UnityRA.Native
{
    // These hooks do not replace game methods or alter source setter arguments.
    // They notify the existing protected capture pipeline and correct only the
    // terminal reveal count of the exact translated caption currently leased.
    internal static class NativeWriteHooks
    {
        const string Owner="pe.servidor.unityra.fix5.capture";
        const int Limit=2048;
        static readonly Harmony harmony=new Harmony(Owner);
        static readonly HashSet<MethodBase> patched=new HashSet<MethodBase>();
        static readonly Queue<Component> pending=new Queue<Component>();
        static readonly HashSet<int> queued=new HashSet<int>();
        static int mainThread;
        public static int Errors{get;private set;}
        public static int Events{get;private set;}
        public static int Methods{get{return patched.Count;}}
        static MethodInfo Hook(string name){return typeof(NativeWriteHooks).GetMethod(name,BindingFlags.Static|BindingFlags.NonPublic);}
        public static void Install()
        {
            if(mainThread==0)mainThread=Thread.CurrentThread.ManagedThreadId;
            if(Thread.CurrentThread.ManagedThreadId!=mainThread)return;
            try
            {
                var candidates=new Dictionary<MethodBase,bool>();
                foreach(var a in AppDomain.CurrentDomain.GetAssemblies())
                foreach(var name in new[]{"UnityEngine.UI.Text","TMPro.TMP_Text","UnityEngine.TextMesh"})
                {
                    var t=a.GetType(name,false);if(t==null||!typeof(Component).IsAssignableFrom(t))continue;
                    foreach(var p in t.GetProperties(BindingFlags.Public|BindingFlags.Instance))
                    {
                        var method=p.GetSetMethod();if(method==null||method.GetMethodBody()==null)continue;
                        if(p.Name=="text"&&p.PropertyType==typeof(string))candidates[method]=false;
                        if(p.Name=="maxVisibleCharacters"&&p.PropertyType==typeof(int))candidates[method]=true;
                    }
                    foreach(var method in t.GetMethods(BindingFlags.Public|BindingFlags.Instance))
                    {
                        if(method.Name!="SetText"&&method.Name!="SetCharArray")continue;
                        var args=method.GetParameters();
                        if(method.ReturnType!=typeof(void)||method.ContainsGenericParameters||args.Length==0||method.GetMethodBody()==null)continue;
                        if(args[0].ParameterType==typeof(string)||args[0].ParameterType==typeof(char[]))candidates[method]=false;
                    }
                }
                foreach(var pair in candidates)
                {
                    if(patched.Contains(pair.Key))continue;
                    if(pair.Value)harmony.Patch(pair.Key,prefix:new HarmonyMethod(Hook("VisiblePrefix")));
                    else harmony.Patch(pair.Key,postfix:new HarmonyMethod(Hook("TextPostfix")));
                    patched.Add(pair.Key);
                }
            }
            catch(Exception)
            {
                // HarmonyX: remove only this instance's patches. The legacy
                // UnpatchAll(string) API is an error in the bundled loader.
                Errors++;
                try{harmony.UnpatchSelf();patched.Clear();}catch(Exception){Errors++;}
            }
        }
        static void VisiblePrefix(object __instance,ref int __0)
        {
            if(Thread.CurrentThread.ManagedThreadId!=mainThread)return;
            __0=RevealLease.BeforeGameVisibleWrite(__instance,__0);
        }
        static void TextPostfix(object __instance)
        {
            if(RevealLease.IsWriting||Thread.CurrentThread.ManagedThreadId!=mainThread)return;
            try
            {
                RevealLease.GameTextChanged(__instance);
                var c=__instance as Component;if(c==null)return;
                Events++;
                int id=c.GetInstanceID();
                if(pending.Count<Limit&&queued.Add(id))pending.Enqueue(c);
            }catch(Exception){Errors++;}
        }
        public static void Drain(Action<Component> visit)
        {
            int count=Math.Min(pending.Count,128);
            while(count-->0)
            {
                var c=pending.Dequeue();if(c==null)continue;
                queued.Remove(c.GetInstanceID());
                try{visit(c);}catch(Exception){Errors++;}
            }
            if(pending.Count==0)queued.Clear();
        }
        public static void Stop()
        {
            try{harmony.UnpatchSelf();}catch(Exception){Errors++;}
            patched.Clear();pending.Clear();queued.Clear();
        }
    }
}
#endif
