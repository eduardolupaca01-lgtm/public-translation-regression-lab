#if RA_LIVE_HUD && RA_SHIM && !RA_IL2CPP
using System;
using System.Linq;
using UnityEngine;
using UnityRA.Native;
static class LiveHudTests
{
    static void Need(bool b,string reason){if(!b)throw new Exception("RA08_HUD_"+reason);}
    public static void Run()
    {
        var hud=new LiveHud();var view=new HudView{Elapsed=1,Worker=new WorkerView{State="validando"}};
        string locale="auto";GUI.Texts.Clear();Event.current=new Event{type=EventType.Repaint};
        hud.Draw(view,v=>locale=v);
        Need(GUI.Texts.Contains("IA Traductora | F10"),"button_before_worker");
        Need(GUI.Texts.Any(s=>s.Contains("24 s")),"countdown");
        Event.current=new Event{type=EventType.KeyDown,keyCode=KeyCode.F10};hud.Draw(view,v=>locale=v);
        Need(hud.Expanded&&Event.current.Used,"f10");
        Event.current=new Event{type=EventType.Repaint};GUI.Click="Ingles";hud.Draw(view,v=>locale=v);Need(locale=="en","selector");
        GUI.Click="Copiar diagnostico";hud.Draw(view,v=>locale=v);
        Need(GUIUtility.systemCopyBuffer.Contains("Aplicaciones: 0")&&!GUIUtility.systemCopyBuffer.Contains("token"),"sanitized_copy");
        view.Elapsed=26;GUI.Texts.Clear();hud.Draw(view,v=>locale=v);
        Need(!GUI.Texts.Any(s=>s.StartsWith("Preparacion inicial:"))&&GUI.Texts.Contains("IA Traductora | F10"),"bounded_preparation");
        Console.WriteLine("RA08_FIX3_NATIVE_HUD_SHIM_PASS_NOT_VISUAL_ACCEPTANCE");
    }
}
#endif
