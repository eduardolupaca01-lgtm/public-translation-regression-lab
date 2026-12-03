#if RA_LIVE_HUD && RA_SHIM && !RA_IL2CPP
using System.Collections.Generic;
namespace UnityEngine
{
    public struct Rect {public Rect(float x,float y,float w,float h){}}
    public static class Screen{public static int width=1280,height=720;}
    public class GUIStyle{public int fontSize;public bool wordWrap;public GUIStyle(){}public GUIStyle(GUIStyle other){}}
    public class GUISkin{public GUIStyle label=new GUIStyle();}
    public enum EventType{KeyDown,Repaint,Layout}
    public class Event{public static Event current=new Event();public EventType type;public KeyCode keyCode;public bool Used;public void Use(){Used=true;}}
    public static class GUIUtility{public static string systemCopyBuffer;}
    public static class GUI
    {
        public static int depth;public static GUISkin skin=new GUISkin();
        public static string Click;
        public static readonly List<string> Texts=new List<string>();
        public static bool Button(Rect rect,string text){Texts.Add(text);if(Click!=text)return false;Click=null;return true;}
        public static void Label(Rect rect,string text,GUIStyle style){Texts.Add(text);}
        public static void Box(Rect rect,string text){Texts.Add(text);}
    }
}
#endif
