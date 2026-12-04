#if RA_SHIM && RA_REFLECT_UI && !RA_IL2CPP
using System;
using System.Linq;
using UnityEngine;
using UnityEngine.UI;
using UnityRA.Native;
static class NativeFix8Tests
{
    static void Need(bool ok,string code){if(!ok)throw new Exception("RA08_FIX8_REGISTRY_"+code);}
    public static void Run()
    {
        UnityEngine.Object.All.Clear();RuntimeObjectIndex.Reset();
        var publicText=new GameObject().Add<Text>();publicText.text="Continue";
        var privateText=new GameObject().Add<Text>();privateText.text="Private value";
        var input=new GameObject().Add<InputField>();input.textComponent=privateText;
        RuntimeObjectIndex.DiscoverFixture();var visited=RuntimeObjectIndex.Visits;
        Need(RuntimeObjectIndex.Ready&&RuntimeObjectIndex.Complete,"initial_privacy_ready");var guard=new FieldProtection();
        for(int n=0;n<100;n++)
        {
            Need(guard.Refresh(),"protection");var raw=RuntimeObjectIndex.Texts(typeof(Text));
            Need(raw.Contains(publicText)&&raw.Contains(privateText),"retained_components");
            Need(guard.Protected(privateText)&&!guard.Protected(publicText),"detached_input_reference");
        }
        Need(RuntimeObjectIndex.Visits==visited,"capture_does_not_rediscover");
        var added=new GameObject().Add<Text>();added.text="Start";RuntimeObjectIndex.Track(added);
        Need(RuntimeObjectIndex.Texts(typeof(Text)).Contains(added),"lifecycle_registration");
        var lateInput=new GameObject().Add<InputField>();lateInput.textComponent=added;RuntimeObjectIndex.Track(lateInput);
        Need(guard.Refresh()&&guard.Protected(added),"late_input_protection");
        RuntimeObjectIndex.Reset();UnityEngine.Object.All.Clear();
        Console.WriteLine("RA08_FIX8_INCREMENTAL_REGISTRY_PRIVACY_CONTRACTS_PASS_NOT_FPS_ACCEPTANCE");
    }
}
#endif
