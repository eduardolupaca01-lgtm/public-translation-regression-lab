using System;
using System.Collections.Generic;
using UnityRA.Native;
static class Fix4Contracts
{
    sealed class Label
    {
        public string Text="You died.";
        public int maxVisibleCharacters{get;set;}=9;
    }
    public sealed class Font
    {
        public string atlasPopulationMode{get{return "Dynamic";}}
        public bool Searched,Added;
        public bool HasCharacter(char c,bool searchFallbacks,bool tryAddCharacter)
        {Searched=searchFallbacks;Added=tryAddCharacter;return c=='ú'&&searchFallbacks;}
    }
    static void Check(bool b,string why){if(!b)throw new Exception("RA08_FIX4_"+why);}
    public static void Run()
    {
        var label=new Label();
        var lease=RevealLease.Apply(label,()=>label.Text,v=>label.Text=v,"You died.","Tú moriste.");
        Check(label.Text=="Tú moriste."&&label.maxVisibleCharacters==11,"full translation clipped");
        label.maxVisibleCharacters=4;lease.Maintain();
        Check(label.maxVisibleCharacters==4,"early reveal advanced too far");
        label.maxVisibleCharacters=9;lease.Maintain();
        Check(label.maxVisibleCharacters==11,"last translated characters missing");
        lease.Release();Check(label.maxVisibleCharacters==9,"owned cap not restored");
        label=new Label();lease=RevealLease.Apply(label,()=>label.Text,v=>label.Text=v,"You died.","Tú moriste.");
        label.Text="Next dialogue";label.maxVisibleCharacters=2;lease.Release();lease.Maintain();
        Check(label.maxVisibleCharacters==2,"changed next dialogue");
        var f=new Font();Check(FontProbe.HasCharacter(f,'ú')&&f.Searched&&f.Added,"font fallback API");
        Check(SourceLanguage.Infer("Not really...")=="en","short phrase excluded");
        Check(SourceLanguage.Infer("Mysterious Voice")=="en","speaker role excluded");
        Check(SourceLanguage.Infer("ありがとう")=="ja","Japanese");
        Check(SourceLanguage.Infer("Alice")==null,"proper name guessed");
        var row=new PlannedUnit{Resource="localization/en.csv",Context="die",Locale="en",Text="You died.",ResourceSha=new string('a',64)};
        var plan=new PlanIndex(new[]{row});var cache=new PreparedCache(new[]{row},plan);
        Check(cache.Resolve("en","You died.").Key==row.AsUnit().Key,"unique prepared binding");
        var packet=new PreparedPacket{Schema="unity-ra-prepared-v1",Game="g",Plan="p",Next=1,Total=1,Items=new[]{new PreparedItem{Unit=row.AsUnit(),Reply=new Reply{State="ready",Origin="opus",Text="Tú moriste."}}}};
        Check(cache.Accept(packet,"g","p",0)==1&&cache.Read(row.AsUnit()).Text=="Tú moriste.","preload reuse");
        var other=new PlannedUnit{Resource=row.Resource,Context="other",Locale="en",Text=row.Text,ResourceSha=row.ResourceSha};
        var ambiguous=new PreparedCache(new[]{row,other},new PlanIndex(new[]{row,other}));
        Check(ambiguous.Resolve("en",row.Text)==null,"ambiguous context reused");
        bool denied=false;try{cache.Accept(packet,"other-game","p",0);}catch(InvalidOperationException){denied=true;}
        Check(denied,"foreign game preload");
        Console.WriteLine("RA08_FIX4_PRELOAD_REVEAL_LANGUAGE_CONTRACTS_PASS");
    }
}
