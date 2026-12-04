using System;
using UnityRA.Native;
static class Fix10Contracts
{
    static void Need(bool b,string s){if(!b)throw new Exception("RA10_"+s);}
    static Unit U(string ctx){return new Unit{Resource="runtime-script/fungus-say",Context=ctx,Locale="en",Text="The ship is ready.",ResourceSha=new string('a',64)};}
    public static void Run()
    {
        var p=new RuntimePreparationIndex();var a=U("one");var b=U("two");
        p.Add(a);p.Add(a);Need(p.Count==1&&p.PendingCount==1&&p.Resolve("en",a.Text).Key==a.Key,"prefetch_identity");
        p.Complete(a,new Reply{State="ready",Text="El barco está listo."});Need(p.ReadyCount==1&&p.PendingCount==0,"prefetch_ready");
        p.Add(b);Need(p.Resolve("en",a.Text)==null,"ambiguous_scripts_mixed");p.Complete(b,new Reply{State="rejected"});Need(p.PendingCount==0&&p.ReadyCount==1,"rejected_not_ready");
        var gate=new UsefulPreparation();var v=new HudView{Elapsed=0,Worker=new WorkerView{Connected=false,State="Iniciando"},Discovering=true};
        Need(gate.Visible(v)&&gate.Remaining(0)==25,"no_bootstrap_window");
        v.Elapsed=5;v.Worker.Connected=true;v.Worker.AgeSeconds=0;v.ScriptsPending=4;Need(gate.Visible(v)&&gate.Remaining(5)==20,"countdown_restarted");
        v.Elapsed=25;Need(!gate.Visible(v),"unbounded_preparation");
        v.Elapsed=26;Need(!gate.Visible(v),"new_dialogue_restarted");
        gate=new UsefulPreparation();v=new HudView{Elapsed=0,Worker=new WorkerView{Connected=true,AgeSeconds=0,InitialTotal=8,InitialPending=0}};
        Need(!gate.Visible(v),"warm_memory_wait");
        Console.WriteLine("RA10_RUNTIME_PREFETCH_AND_BOOTSTRAP_CONTRACTS_PASS");
    }
}
