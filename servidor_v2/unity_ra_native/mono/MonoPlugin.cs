using BepInEx;
using System;

namespace UnityRA.Native
{
    // BepInEx 5 Mono. The references are supplied by the exact game/profile.
    [BepInPlugin("pe.servidor.unityra","Unity RA","0.8.0")]
    public sealed class MonoPlugin : BaseUnityPlugin
    {
        UnitySession session;
        void Awake()
        {
            try
            {
                var locale=Config.Bind("Translation","SourceLocale","auto","auto, ja or en. Auto does not guess arbitrary Latin/Han text.").Value;
                Logger.LogInfo("RA08_NATIVE_START");
            session=new UnitySession("Mono",locale,s=>Logger.LogInfo(s));
            }catch(Exception){Logger.LogWarning("RA05_STARTUP_UNAVAILABLE");}
        }
        void Update(){if(session!=null)try{session.Tick();}catch(Exception){Logger.LogWarning("RA05_SCAN_FAILED");}}
        void OnDestroy(){if(session!=null)session.Dispose();}
    }
}
