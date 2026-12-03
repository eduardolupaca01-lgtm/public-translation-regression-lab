using System;
using System.Collections.Generic;
using UnityRA.Native;

sealed class FakeBridge : ITranslationBridge
{
    public bool Connected{get;set;}=true;
    public bool StartupReleased{get;set;}
    public string Revision{get;set;}=new string('a',64);
    public PlanIndex Plan{get;set;}=new PlanIndex(null);
    public readonly Dictionary<string,Unit> Requests=new Dictionary<string,Unit>();
    public readonly Dictionary<string,Reply> Replies=new Dictionary<string,Reply>();
    public bool Enqueue(Unit u){Requests[u.Key]=u;return true;}
    public Reply Read(Unit u){Reply r;return Replies.TryGetValue(u.Key,out r)?r:null;}
    public void Ready(Unit u,string output){Replies[u.Key]=new Reply{State="ready",Text=output};}
    public void Dispose(){}
}
sealed class Surface : ISurface
{
    public string Slot{get;set;}="slot";
    public string Kind{get;set;}="ugui";
    public string Context{get;set;}="scene/0/1";
    public bool Alive{get;set;}=true;
    public bool EditableOrSensitive{get;set;}
    public string Text="Start";
    public bool Font=true;
    public int Writes;
    public Unit Proof;
    public string Read(){return Text;}
    public bool CanRender(string translated){return Font;}
    public void Set(string translated){Text=translated;Writes++;}
    public Unit PreparedProof(string original){return Proof;}
}
static class Program
{
    static int count;
    static void Check(bool value,string msg){if(!value)throw new Exception(msg);count++;}
    static Unit Only(FakeBridge b){foreach(var p in b.Requests.Values)return p;throw new Exception("missing request");}
    static void StartupAndNative()
    {
        double now=0;var b=new FakeBridge();var p=new Presentation(b,()=>now,"en");var s=new Surface();
        p.Observe(s);var u=Only(b);b.Ready(u,"Empezar");now=24.99;p.Observe(s);Check(s.Text=="Start"&&s.Writes==0,"gate early");
        now=25;p.Observe(s);Check(s.Text=="Empezar"&&s.Writes==1,"gate/application");
        p.Observe(s);Check(b.Requests.Count==1&&s.Writes==1,"translated feedback");
        p.RestoreAll();Check(s.Text=="Start"&&s.Writes==2,"own restore");
        b=new FakeBridge{StartupReleased=true};p=new Presentation(b,()=>0,"en");s=new Surface();p.Observe(s);b.Ready(Only(b),"Empezar");p.Observe(s);
        Check(s.Text=="Empezar","early complete gate");
    }
    static void StaleAndContexts()
    {
        var b=new FakeBridge{StartupReleased=true};var p=new Presentation(b,()=>30,"en");var s=new Surface();
        p.Observe(s);var old=Only(b);s.Text="Continue";b.Ready(old,"Empezar");p.Observe(s);Check(s.Text=="Continue","late answer");
        Unit newer=null;foreach(var u in b.Requests.Values)if(u.Text=="Continue")newer=u;
        b.Ready(newer,"Continuar");p.Observe(s);Check(s.Text=="Continuar","new answer");
        s.Text="Exit";p.RestoreAll();Check(s.Text=="Exit","game changed before restore");
        b=new FakeBridge{StartupReleased=true};p=new Presentation(b,()=>30,"en");
        var a=new Surface{Slot="A",Context="scene/1"};var c=new Surface{Slot="B",Context="scene/2"};
        p.Observe(a);p.Observe(c);Check(b.Requests.Count==2,"same text different context");
        foreach(var u in b.Requests.Values)b.Ready(u,u.Context=="scene/1"?"Iniciar":"Comenzar");
        p.Observe(a);p.Observe(c);Check(a.Text=="Iniciar"&&c.Text=="Comenzar","context isolation");
        a.Context="scene/moved";p.Observe(a);Check(a.Text=="Iniciar"&&b.Requests.Count==2,"moved translation not requeued");
        a.Text="Start";b.Revision=new string('b',64);p.Observe(a);Check(a.Text=="Start"&&b.Requests.Count==3,"revision invalidation");
    }
    static void Exclusions()
    {
        var b=new FakeBridge{StartupReleased=true};var p=new Presentation(b,()=>30,"en");
        var input=new Surface{EditableOrSensitive=true};p.Observe(input);Check(b.Requests.Count==0&&input.Writes==0,"editable");
        var s=new Surface{Font=false};p.Observe(s);b.Ready(Only(b),"Empezar");p.Observe(s);Check(s.Text=="Start"&&p.FontRejected==1,"font guard");
        var ja=new Surface{Slot="jp",Text="こんにちは"};p.Observe(ja);Check(b.Requests.Count==1,"explicit English avoids Japanese");
        b=new FakeBridge{StartupReleased=true};p=new Presentation(b,()=>30,"auto");p.Observe(new Surface());Check(b.Requests.Count==0,"unknown Latin");
        p.Observe(new Surface{Text="開始"});Check(b.Requests.Count==0,"ambiguous Han");
        p.Observe(new Surface{Text="こんにちは"});Check(Only(b).Locale=="ja","kana");
    }
    static void ExactPlan()
    {
        var row=new PlannedUnit{Resource="StreamingAssets/locale/menu.csv",Context="key:start",Locale="en",Text="Start",ResourceSha=new string('c',64)};
        var b=new FakeBridge{Plan=new PlanIndex(new[]{row}),StartupReleased=true};var p=new Presentation(b,()=>30,"auto");var s=new Surface{Proof=row.AsUnit()};
        p.Observe(s);Check(Only(b).Resource==row.Resource,"exact static binding");
        var other=new Surface{Slot="other",Context="scene/2"};p.Observe(other);
        Check(b.Requests.Count==2,"static text does not borrow unrelated context");
        foreach(var u in b.Requests.Values)if(u.Context=="scene/2")Check(u.Resource=="runtime/ugui","dynamic identity");
        var raw=Wire.Encode(row.AsUnit());var read=Wire.Decode<Unit>(raw);
        Check(read.Key==row.AsUnit().Key,"wire fields");
        var reply=Wire.Decode<Reply>(System.Text.Encoding.UTF8.GetBytes("{\"state\":\"ready\",\"text\":\"Iniciar\",\"origin\":\"opus\"}"));
        Check(reply.State=="ready"&&reply.Text=="Iniciar","wire reply");
        var stats=Wire.Decode<PresentationStats>(Wire.Encode(p.Stats("Mono")));
        Check(stats.Backend=="Mono"&&stats.Observed==2,"wire counters");
    }
    static void Recovery()
    {
        var budget=new RecoveryBudget();
        Check(budget.NextDelay(false)==0,"never duplicate live worker");
        Check(budget.NextDelay(true)==1000,"first retry");
        Check(budget.NextDelay(true)==2000,"second retry");
        Check(budget.NextDelay(true)==0,"retry cap");
    }
    static void Main(){Recovery();StartupAndNative();StaleAndContexts();Exclusions();ExactPlan();Console.WriteLine("UNITY_RA05_CORE_PASS "+count);
#if RA_SHIM
        NativeSurfaceTests.Run();
#endif
    }
}
