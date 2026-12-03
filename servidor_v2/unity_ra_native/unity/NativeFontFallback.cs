#if RA_REFLECT_UI && !RA_IL2CPP
using System;
using System.Collections.Generic;
using System.Reflection;
using UnityEngine;
namespace UnityRA.Native
{
    internal static class NativeFontFallback
    {
        static readonly FallbackAttachment attached=new FallbackAttachment();
        static readonly Dictionary<Type,object> generated=new Dictionary<Type,object>();
        static readonly HashSet<long> failed=new HashSet<long>();
        public static int Count{get{return attached.Count;}}
        public static int Failures{get;private set;}
        // Only additional Latin/punctuation glyphs needed for Spanish. Never
        // download a font, mutate a font file, or relax the glyph proof.
        public static bool Ensure(object font,char ch)
        {
            var unity=font as UnityEngine.Object;
            if(unity==null||ch<0x00a0||ch>0x024f&&!(ch>=0x2000&&ch<=0x206f))return false;
            long key=((long)unity.GetInstanceID()<<16)|(long)ch;
            if(failed.Contains(key))return false;
            try
            {
                var t=font.GetType();object fallback;
                if(!generated.TryGetValue(t,out fallback))
                {
                    if(generated.Count>=4)return false;
                    var source=t.GetProperty("sourceFontFile",BindingFlags.Public|BindingFlags.Instance);
                    var native=source==null?null:source.GetValue(font,null) as Font;
                    if(native==null||!native.HasCharacter(ch))
                    {
                        var create=typeof(Font).GetMethod("CreateDynamicFontFromOSFont",new[]{typeof(string[]),typeof(int)});
                        native=create==null?null:create.Invoke(null,new object[]{new[]{"Arial","Segoe UI","Liberation Sans","DejaVu Sans"},32}) as Font;
                    }
                    if(native==null)throw new InvalidOperationException("SYSTEM_FONT_UNAVAILABLE");
                    var make=t.GetMethod("CreateFontAsset",BindingFlags.Static|BindingFlags.Public,null,new[]{typeof(Font)},null);
                    if(make==null)throw new InvalidOperationException("DYNAMIC_ATLAS_API_UNAVAILABLE");
                    fallback=make.Invoke(null,new object[]{native});
                    if(fallback==null)throw new InvalidOperationException("DYNAMIC_ATLAS_UNAVAILABLE");
                    generated[t]=fallback;
                }
                if(attached.Attach(font,fallback,ch,FontProbe.HasCharacter))return true;
            }
            catch(Exception){}
            if(failed.Count<128)failed.Add(key);
            Failures++;return false;
        }
        public static void Release(){attached.Release();failed.Clear();}
    }
}
#endif
