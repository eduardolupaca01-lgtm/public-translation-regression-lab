#if RA_SHIM && RA_NATIVE_HOOKS && !RA_IL2CPP
// Synthetic interception API. Never shipped. Match the actual HarmonyX API
// restrictions so an obsolete unpatch call fails here before the native build.
using System;
using System.Collections.Generic;
using System.Reflection;
namespace HarmonyLib
{
    public sealed class HarmonyMethod{public MethodInfo Method;public HarmonyMethod(MethodInfo method){Method=method;}}
    public sealed class Harmony
    {
        public static readonly HashSet<MethodBase> Installed=new HashSet<MethodBase>();
        public static int FailAfter=-1;
        readonly string owner;
        static readonly Dictionary<MethodBase,HashSet<string>> owners=new Dictionary<MethodBase,HashSet<string>>();
        public Harmony(string id){owner=id;}
        public void Patch(MethodBase original,HarmonyMethod prefix=null,HarmonyMethod postfix=null)
        {
            if(FailAfter>=0&&Installed.Count>=FailAfter)throw new InvalidOperationException("synthetic patch failure");
            Installed.Add(original);
            HashSet<string> ids;
            if(!owners.TryGetValue(original,out ids)){ids=new HashSet<string>();owners[original]=ids;}
            ids.Add(owner);
        }
        public void UnpatchSelf()
        {
            foreach(var entry in owners)
            {
                entry.Value.Remove(owner);
                if(entry.Value.Count==0)Installed.Remove(entry.Key);
            }
        }
        [Obsolete("Use UnpatchSelf() to remove only the current instance",true)]
        public void UnpatchAll(string id=null){throw new InvalidOperationException("obsolete API");}
    }
}
#endif
