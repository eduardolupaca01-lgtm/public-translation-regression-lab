#if RA_SHIM && RA_REFLECT_UI && !RA_IL2CPP
using System;
using System.Collections.Generic;
using System.Reflection;
using TMPro;
using UnityRA.Native;
static class NativeFix7Tests
{
    static void Check(bool condition,string reason){if(!condition)throw new Exception("RA08_FIX7_NATIVE_"+reason);}
    public static void Run()
    {
        NativeFontFallback.Release();
        var primary=new TMP_FontAsset{Allow=true,AsciiOnly=true};
        var fallback=new TMP_FontAsset{Allow=false,Extra="áéíóúñü¿¡"};
        UnityEngine.Resources.TestResources["Fonts & Materials/LiberationSans SDF"]=fallback;
        try
        {
            Check(!FontProbe.HasCharacter(primary,'ñ'),"fixture_already_has_glyph");
            int before=NativeGameFonts.ResourceLoads;
            Check(NativeFontFallback.Ensure(primary,'ñ'),"game_resource_fallback_failed");
            Check(FontProbe.HasCharacter(primary,'ñ')&&NativeGameFonts.Count==1,"fallback_not_renderable");
            Check(NativeGameFonts.ResourceLoads==before+1,"resource_not_loaded");
            Check(NativeFontFallback.Ensure(primary,'á'),"second_glyph");
            Check(NativeGameFonts.ResourceLoads==before+1,"resource_loaded_per_character");
            NativeFontFallback.Release();
            Check(primary.fallbackFontAssetTable==null,"fallback_leaked_after_dispose");
            var original=primary.fallbackFontAssetTable=new List<TMP_FontAsset>{fallback};
            NativeFontFallback.Ensure(primary,'ñ');NativeFontFallback.Release();
            Check(object.ReferenceEquals(primary.fallbackFontAssetTable,original)&&original.Count==1,"game_owned_fallback_deleted");
        }
        finally{NativeFontFallback.Release();UnityEngine.Resources.TestResources.Clear();}
#if RA_NATIVE_HOOKS
        NativeWriteHooks.Stop();HarmonyLib.Harmony.FailAfter=-1;NativeWriteHooks.Install();
        foreach(var method in HarmonyLib.Harmony.Installed)
            Check(method.DeclaringType==method.ReflectedType,"inherited_method_patched_again");
        NativeWriteHooks.Stop();
#endif
        Console.WriteLine("RA08_FIX7_NATIVE_RESOURCE_FONT_AND_DECLARED_HOOKS_PASS");
    }
}
#endif
