#if RA_SHIM && RA_NATIVE_HOOKS && !RA_IL2CPP
using System;
using System.Linq;
using System.Reflection;
using UnityRA.Native;
using UnityEngine;
using UnityEngine.UI;
static class WriteHookTests
{
    static void Check(bool value,string reason){if(!value)throw new Exception("RA08_FIX5_HOOK_"+reason);}
    static void Notify(Component c){typeof(NativeWriteHooks).GetMethod("TextPostfix",BindingFlags.NonPublic|BindingFlags.Static).Invoke(null,new object[]{c});}
    public static void Run()
    {
        UnityEngine.Object.All.Clear();NativeWriteHooks.Stop();HarmonyLib.Harmony.FailAfter=1;
        NativeWriteHooks.Install();Check(NativeWriteHooks.Methods==0&&HarmonyLib.Harmony.Installed.Count==0,"rollback");
        HarmonyLib.Harmony.FailAfter=-1;NativeWriteHooks.Install();Check(NativeWriteHooks.Methods>=2,"known_setters");
        var go=new GameObject();var text=go.Add<Text>();text.text="Start";
        Notify(text);Notify(text);int count=0;NativeWriteHooks.Drain(c=>{Check(c==text,"wrong_component");count++;});Check(count==1,"dedup");
        Notify(text);int deferred=0;
        NativeWriteHooks.Drain(c=>deferred++,()=>false);
        Check(deferred==0&&NativeWriteHooks.HasPending,"budget_dropped_notification");
        NativeWriteHooks.Drain(c=>deferred++,()=>true);
        Check(deferred==1&&!NativeWriteHooks.HasPending,"deferred_notification_not_retried");
        var bridge=new FakeBridge{StartupReleased=true};var presenter=new Presentation(bridge,()=>30,"en");var scanner=new SurfaceScanner();
        var input=new GameObject().Add<InputField>();var privateText=new GameObject().Add<Text>();privateText.text="Private value";input.textComponent=privateText;
        // A stopped clock isolates privacy from host/JIT timing. Budget
        // deferral is asserted above using deterministic callbacks.
        Notify(privateText);Notify(text);scanner.ProcessChanges(presenter,new System.Diagnostics.Stopwatch());
        Check(bridge.Requests.Count==1&&bridge.Requests.Values.Single().Text=="Start","input_protection");
        NativeWriteHooks.Stop();Check(HarmonyLib.Harmony.Installed.Count==0,"uninstall");
        Console.WriteLine("RA08_FIX5_WRITE_CAPTURE_PRIVACY_ROLLBACK_SHIM_PASS");
    }
}
#endif
