using System;
using System.Collections.Generic;
using System.Reflection;
using BepInEx.Configuration;
using BepInEx.Logging;
using Mono.Cecil;
namespace UnityRA.Native
{
    // BepInEx's supported preloader phase runs before its entrypoint patch.
    // No Unity assemblies are loaded here and no game assembly is saved to disk.
    public static class BootPatcher
    {
        public static IEnumerable<string> TargetDLLs{get{return new string[0];}}
        public static void Patch(AssemblyDefinition unused){}
        public static void Initialize()
        {
            BootRecord.Mark("loader-entered");
            var log=Logger.CreateLogSource("UnityRA.Boot");
            try
            {
                Type preloader=null;
                foreach(var assembly in AppDomain.CurrentDomain.GetAssemblies())
                    if(assembly.GetName().Name=="BepInEx.Preloader")preloader=assembly.GetType("BepInEx.Preloader.Preloader",false);
                if(preloader==null){log.LogWarning("RA10_ENTRYPOINT_API_UNAVAILABLE");return;}
                var f=preloader.GetField("ConfigEntrypointType",BindingFlags.Static|BindingFlags.NonPublic|BindingFlags.Public);
                var entry=f==null?null:f.GetValue(null) as ConfigEntry<string>;
                if(entry==null){log.LogWarning("RA10_ENTRYPOINT_API_UNAVAILABLE");return;}
                // Respect explicit alternatives; change only the loader default.
                if(entry.Value=="Application")
                {
                    var file=entry.ConfigFile;bool save=file.SaveOnConfigSet;
                    file.SaveOnConfigSet=false;
                    try{entry.Value="MonoBehaviour";}finally{file.SaveOnConfigSet=save;}
                    log.LogInfo("RA10_MONOBEHAVIOUR_ENTRYPOINT_SELECTED");
                }
                BootRecord.Mark("entrypoint-ready");
            }
            catch(Exception e){log.LogWarning("RA10_ENTRYPOINT_"+e.GetType().Name);BootRecord.Mark("entrypoint-check-failed");}
        }
    }
}
