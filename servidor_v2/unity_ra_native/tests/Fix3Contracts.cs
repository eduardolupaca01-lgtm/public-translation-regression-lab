using System;
using System.IO;
using UnityRA.Native;
static class Fix3Contracts
{
    static void Require(bool b,string s){if(!b)throw new Exception("RA08_FIX3_"+s);}
    public static void Run()
    {
        Require(SourceLanguage.Infer("Start")=="en","EN_MENU");
        Require(SourceLanguage.Infer("You have found a new item.")=="en","EN_DIALOGUE");
        Require(SourceLanguage.Infer("こんにちは")=="ja","JA");
        Require(SourceLanguage.Infer("Alice")==null&&SourceLanguage.Infer("任務")==null,"UNKNOWN_NOT_GUESSED");
        var b=new FakeBridge{StartupReleased=false};var p=new Presentation(b,()=>1,"auto");var s=new Surface{Text="Start"};
        p.Observe(s);Require(b.Requests.Count==1,"LIVE_EN_WITH_EMPTY_PLAN");
        foreach(var u in b.Requests.Values)b.Ready(u,"Empezar");p.Observe(s);
        Require(s.Text=="Empezar"&&!p.StartupReleased,"READY_NOT_BLOCKED_BY_PREPARATION");
        p.ChangeLocale("ja");Require(s.Text=="Start","LOCALE_CHANGE_RESTORES_OWN_TEXT");
        var hud=new HudView{Elapsed=1,Worker=new WorkerView{Prepared=304,CacheHits=71,Pending=1291},Applied=0};
        Require(hud.SecondsRemaining==24&&hud.Summary().Contains("Listos: 375")&&hud.Summary().Contains("Aplicaciones: 0"),"HUD_SEPARATE_METRICS");
        var dir=Path.Combine(Path.GetTempPath(),"ra08-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(dir);
        try{
            var current=Path.Combine(dir,InstallFolder.Current);Directory.CreateDirectory(current);
            Require(InstallFolder.Resolve(dir)==current,"CURRENT_FOLDER");
            var legacy=Path.Combine(dir,InstallFolder.Legacy);Directory.CreateDirectory(legacy);
            bool rejected=false;try{InstallFolder.Resolve(dir);}catch(IOException){rejected=true;}Require(rejected,"TWO_FOLDERS_REJECTED");
        }finally{Directory.Delete(dir,true);}
        Console.WriteLine("RA08_FIX3_LIVE_CORE_PASS");
    }
}
