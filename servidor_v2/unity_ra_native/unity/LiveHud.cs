#if RA_LIVE_HUD && !RA_IL2CPP
using System;
using UnityEngine;
namespace UnityRA.Native
{
    // Status-only overlay; translated dialogues still use their native components.
    internal sealed class LiveHud
    {
        bool expanded,skip;
        double lastToggle=-1;
        public bool Expanded{get{return expanded;}}
        public void Draw(HudView v,Action<string> setLocale)
        {
            var e=Event.current;
            if(e!=null&&e.type==EventType.KeyDown&&e.keyCode==KeyCode.F10&&v.Elapsed-lastToggle>.15)
            {expanded=!expanded;lastToggle=v.Elapsed;e.Use();}
            var savedDepth=GUI.depth;
            try
            {
                GUI.depth=-10000;
                float width=Math.Min(520,Math.Max(260,Screen.width-24));
                float x=Math.Max(8,Screen.width-width-12);
                if(GUI.Button(new Rect(Math.Max(8,Screen.width-212),12,200,36),"IA Traductora | F10"))expanded=!expanded;
                var style=new GUIStyle(GUI.skin.label){fontSize=16,wordWrap=true};
                bool preparing=!skip&&!v.StartupReleased&&v.SecondsRemaining>0;
                if(preparing)
                {
                    GUI.Box(new Rect(x,54,width,105),"");
                    var w=v.Worker??new WorkerView();
                    string message="Preparacion inicial: "+v.SecondsRemaining+" s\nListos: "+(w.Prepared+w.CacheHits)+" | Pendientes: "+w.Pending;
                    if(!w.Connected)message+=" | Conectando IA";
                    GUI.Label(new Rect(x+12,62,width-24,58),message,style);
                    if(GUI.Button(new Rect(x+12,124,width-24,27),"Continuar sin esperar"))skip=true;
                }
                if(!expanded)return;
                float y=preparing?166:54;
                GUI.Box(new Rect(x,y,width,285),"");
                GUI.Label(new Rect(x+12,y+10,width-24,180),v.Summary(),style);
                GUI.Label(new Rect(x+12,y+192,width-24,24),"Idioma de origen (solo textos del juego)",style);
                float part=(width-32)/3;
                if(GUI.Button(new Rect(x+8,y+220,part,28),"Automatico"))setLocale("auto");
                if(GUI.Button(new Rect(x+16+part,y+220,part,28),"Ingles"))setLocale("en");
                if(GUI.Button(new Rect(x+24+part*2,y+220,part,28),"Japones"))setLocale("ja");
                if(GUI.Button(new Rect(x+12,y+252,width-24,25),"Copiar diagnostico"))GUIUtility.systemCopyBuffer=v.Summary();
            }
            finally{GUI.depth=savedDepth;}
        }
    }
}
#endif
