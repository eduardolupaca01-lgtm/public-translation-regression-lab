using System;
using System.Collections.Generic;
using UnityRA.Native;
static class Fix6Contracts
{
    public sealed class Label
    {
        public string Text="Welcome home.";
        public int DirectCount=13;
        public int maxVisibleCharacters{get{return DirectCount;}set{DirectCount=value;}}
    }
    public sealed class Font
    {
        public bool Own;
        public List<Font> fallbackFontAssetTable{get;set;}=new List<Font>();
        public bool Has(char c){if(Own)return true;foreach(var f in fallbackFontAssetTable??new List<Font>())if(f.Own)return true;return false;}
    }
    static void Need(bool b,string reason){if(!b)throw new Exception("RA08_FIX6_"+reason);}
    static PlannedUnit Row(string text,int i){return new PlannedUnit{Resource="scenario/test.txt",Context="row/"+i,Locale="en",Text=text,ResourceSha=new string('a',64)};}
    public static void Run()
    {
        var prep=new UsefulPreparation();var v=new HudView{Elapsed=1,Worker=new WorkerView{Connected=false}};
        Need(!prep.Visible(v),"fake countdown before connection");
        v.Worker=new WorkerView{Connected=true,AgeSeconds=0,InitialPending=0,Pending=0,State="idle"};
        Need(!prep.Visible(v),"empty warm preparation");
        v.Worker.Pending=1;Need(!prep.Visible(v),"restarted per-dialogue preparation");
        prep=new UsefulPreparation();v.Worker.InitialPending=12;v.Worker.State="preparing";
        Need(prep.Visible(v),"cold preparation missing");v.Elapsed=2;Need(prep.Remaining(v.Elapsed)==24,"timer after pending work");
        v.Worker.InitialPending=0;Need(!prep.Visible(v),"completed preparation stayed open");
        prep=new UsefulPreparation();v.Elapsed=100;v.Worker.InitialPending=10;Need(prep.Visible(v),"late actual startup");
        v.Elapsed=125;Need(!prep.Visible(v),"preparation exceeded limit");
        var rows=new List<PlannedUnit>();for(int i=0;i<8;i++)rows.Add(Row("The sample is number "+i+".",i));
        var evidence=new LanguageEvidence(rows);
        foreach(var s in new[]{"Happy?","Like...","Easy right?","Fly next to me.","Maybe too nice?","A hurricane of negative emotions."})Need(evidence.Infer(s)=="en","resource evidence excluded natural caption");
        Need(new LanguageEvidence(null).Infer("Alice")==null,"unknown proper name guessed");
        Need(evidence.Infer("Assets/Textures/path")==null&&evidence.Infer("Hola, gracias.")==null,"technical or Spanish relabeled");
        Need(SourceLanguage.Infer("Happy?")=="en","short source not integrated");
        var label=new Label();string translated="Bienvenido a tu hogar.";
        var lease=RevealLease.Apply(label,()=>label.Text,s=>label.Text=s,"Welcome home.",translated);
        label.DirectCount=13;RevealLease.BeforeRender(label);
        Need(label.DirectCount==translated.Length,"direct cap write still clips at render");
        label.DirectCount=0;RevealLease.BeforeRender(label);Need(label.DirectCount==0,"deliberate hidden caption exposed");
        label.Text="Next.";label.DirectCount=2;RevealLease.BeforeRender(label);lease.Release();Need(label.DirectCount==2,"next dialogue cap changed");
        var primary=new Font();var existing=new Font();primary.fallbackFontAssetTable.Add(existing);var own=new Font{Own=true};
        var fonts=new FallbackAttachment();
        Need(fonts.Attach(primary,own,'ú',(font,c)=>((Font)font).Has(c)),"verified fallback not attached");
        Need(fonts.Count==1&&primary.Has('ú'),"fallback proof");fonts.Release();
        Need(primary.fallbackFontAssetTable.Count==1&&ReferenceEquals(primary.fallbackFontAssetTable[0],existing),"foreign fallback removed");
        var bad=new Font{Own=false};Need(!fonts.Attach(primary,bad,'ú',(font,c)=>((Font)font).Has(c))&&fonts.Count==0,"unreadable fallback accepted");
        primary=new Font{fallbackFontAssetTable=null};Need(fonts.Attach(primary,own,'á',(font,c)=>((Font)font).Has(c)),"missing list not created");fonts.Release();Need(primary.fallbackFontAssetTable==null,"owned list not restored");
        var bridge=new FakeBridge{StartupReleased=true};var presentation=new Presentation(bridge,()=>30,"auto");
        var surface=new Surface{Text="Alice"};for(int i=0;i<40;i++)presentation.Observe(surface);Need(presentation.LanguageExcluded==1,"duplicate exclusion counted every frame");
        surface.EditableOrSensitive=true;for(int i=0;i<40;i++)presentation.Observe(surface);Need(presentation.SensitiveExcluded==1,"private observation spam");
        Console.WriteLine("RA08_FIX6_TYPED_PREPARATION_RENDER_LANGUAGE_FALLBACK_CONTRACTS_PASS");
    }
}
