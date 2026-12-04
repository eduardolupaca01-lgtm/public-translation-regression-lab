using System;
using System.Collections.Generic;
using UnityRA.Native;
static class Fix7Contracts
{
    public sealed class Font
    {
        public string Glyphs="";
        public List<Font> fallbackFontAssetTable {get;set;}
        public bool Has(char ch,bool fallbacks)
        {
            if(Glyphs.IndexOf(ch)>=0)return true;
            if(fallbacks&&fallbackFontAssetTable!=null)foreach(var font in fallbackFontAssetTable)if(font.Glyphs.IndexOf(ch)>=0)return true;
            return false;
        }
    }
    static void Check(bool condition,string reason){if(!condition)throw new Exception("RA08_FIX7_"+reason);}
    static bool Has(object font,char ch){return ((Font)font).Has(ch,true);}
    public static void Run()
    {
        var source=new Font{Glyphs="abc"};var latin=new Font{Glyphs="áéíóúñ¿¡"};
        var pool=new GameFontPool();
        Check(pool.TryAttach(source,'ñ',new object[]{source,latin},Has),"existing_font_not_used");
        Check(source.Glyphs=="abc"&&source.Has('ñ',true)&&pool.Count==1,"primary_font_replaced");
        Check(pool.TryAttach(source,'á',new object[]{latin},Has)&&pool.Count==1,"duplicate_link");
        pool.Release();Check(source.fallbackFontAssetTable==null&&!source.Has('ñ',true),"owned_link_not_restored");
        source.fallbackFontAssetTable=new List<Font>{latin};
        Check(pool.TryAttach(source,'é',new object[]{latin},Has),"existing_link");
        pool.Release();Check(source.fallbackFontAssetTable.Count==1,"foreign_link_removed");
        var cycle=new Font{Glyphs="ü",fallbackFontAssetTable=new List<Font>{source}};
        Check(!pool.TryAttach(source,'ü',new object[]{cycle},Has),"cycle_created");
        Check(!pool.TryAttach(source,'漢',new object[]{latin},Has),"glyph_check_bypassed");
        var cadence=new CaptureCadence();int count=0;
        for(int i=0;i<600;i++)if(cadence.Begin(i/60.0))count++;
        Check(count==200&&cadence.Passes==200,"capture_every_frame");
        Check(!cadence.Begin(double.NaN)&&!cadence.Begin(-1)&&!cadence.Begin(0),"invalid_clock");
        cadence.Record(2.5);cadence.Record(1);Check(cadence.MaxMicroseconds==2500,"performance_high_water");
#if RA_SHIM && RA_REFLECT_UI && !RA_IL2CPP
        NativeFix7Tests.Run();
#endif
        Console.WriteLine("RA08_FIX7_EXISTING_FONT_CYCLE_AND_CAPTURE_CADENCE_PASS");
    }
}
