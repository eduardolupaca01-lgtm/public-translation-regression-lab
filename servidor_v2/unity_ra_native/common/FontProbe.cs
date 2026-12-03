using System;
using System.Reflection;
namespace UnityRA.Native
{
    public static class FontProbe
    {
        public static bool HasCharacter(object font,char ch)
        {
            if(font==null)return false;
            var t=font.GetType();
            var extended=t.GetMethod("HasCharacter",new[]{typeof(char),typeof(bool),typeof(bool)});
            if(extended!=null&&extended.ReturnType==typeof(bool))
            {
                var mode=t.GetProperty("atlasPopulationMode",BindingFlags.Public|BindingFlags.Instance);
                var value=mode==null?null:mode.GetValue(font,null);
                bool dynamic=value!=null&&value.ToString().StartsWith("Dynamic",StringComparison.Ordinal);
                // Search the game's own fallbacks; add only to its dynamic
                // atlas. No font download, replacement or bundled font.
                return (bool)extended.Invoke(font,new object[]{ch,true,dynamic});
            }
            var simple=t.GetMethod("HasCharacter",new[]{typeof(int)});
            if(simple!=null&&simple.ReturnType==typeof(bool))return (bool)simple.Invoke(font,new object[]{(int)ch});
            simple=t.GetMethod("HasCharacter",new[]{typeof(char)});
            return simple!=null&&simple.ReturnType==typeof(bool)&&(bool)simple.Invoke(font,new object[]{ch});
        }
    }
}
