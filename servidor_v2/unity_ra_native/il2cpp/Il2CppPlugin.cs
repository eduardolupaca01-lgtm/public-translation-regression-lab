using System;
using BepInEx;
using BepInEx.Unity.IL2CPP;
using Il2CppInterop.Runtime.Attributes;
using UnityEngine;

namespace UnityRA.Native
{
    [BepInPlugin("pe.servidor.unityra","Unity RA","0.5.0")]
    public sealed class Il2CppPlugin : BasePlugin
    {
        public override void Load()
        {
            try
            {
                var locale=Config.Bind("Translation","SourceLocale","auto","auto, ja or en. Auto does not guess arbitrary Latin/Han text.").Value;
                var driver=AddComponent<RaIl2CppDriver>();
                driver.Initialize(locale,s=>Log.LogInfo(s));
            }catch(Exception){Log.LogWarning("RA05_IL2CPP_STARTUP_UNAVAILABLE");}
        }
    }
    public sealed class RaIl2CppDriver : MonoBehaviour
    {
        UnitySession session;
        Action<string> report;
        public RaIl2CppDriver(IntPtr ptr):base(ptr){}
        // Called by the loader; the private Unity lifecycle methods do not
        // carry managed delegates across native method signatures.
        [HideFromIl2Cpp]
        internal void Initialize(string locale,Action<string> log)
        {report=log;session=new UnitySession("IL2CPP",locale,log);}
        void Update(){if(session!=null)try{session.Tick();}catch(Exception){if(report!=null)report("RA05_SCAN_FAILED");}}
        void OnDestroy(){if(session!=null)session.Dispose();}
    }
}
