#if RA_SHIM && RA_NATIVE_HOOKS && !RA_IL2CPP
// Synthetic interception API. These are never shipped. Native build uses 0Harmony.dll.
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
        public Harmony(string owner){}
        public void Patch(MethodBase original,HarmonyMethod prefix=null,HarmonyMethod postfix=null)
        {
            if(FailAfter>=0&&Installed.Count>=FailAfter)throw new InvalidOperationException("synthetic patch failure");
            Installed.Add(original);
        }
        public void UnpatchAll(string owner){Installed.Clear();}
    }
}
#endif
