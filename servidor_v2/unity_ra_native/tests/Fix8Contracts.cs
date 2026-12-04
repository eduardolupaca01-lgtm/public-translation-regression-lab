using System;
using System.Linq;
using UnityRA.Native;
static class Fix8Contracts
{
    static void Need(bool value,string code){if(!value)throw new Exception("RA08_FIX8_"+code);}
    static void RuntimeWindow()
    {
        var gate=new UsefulPreparation();
        var view=new HudView{Elapsed=0,Worker=new WorkerView{Connected=true,AgeSeconds=0,State="idle",InitialTotal=0,InitialPending=0,Pending=0}};
        Need(!gate.Visible(view),"idle_no_fake_countdown");
        view.Elapsed=12;view.Worker.State="background";view.Worker.Pending=2;
        Need(gate.Visible(view)&&gate.Remaining(view.Elapsed)==25,"runtime_work_starts_window");
        view.Elapsed=14;Need(gate.Visible(view)&&gate.Remaining(view.Elapsed)==23,"clock_not_restarted");
        view.Worker.Pending=0;Need(!gate.Visible(view),"drained_runtime_window");
        view.Elapsed=15;view.Worker.Pending=4;Need(!gate.Visible(view),"no_second_window_per_dialogue");
        gate=new UsefulPreparation();view.Worker.InitialTotal=10;view.Worker.InitialPending=0;view.Worker.Pending=0;
        Need(!gate.Visible(view),"warm_plan_skips");view.Worker.Pending=1;Need(!gate.Visible(view),"warm_plan_does_not_restart");
        gate=new UsefulPreparation();view.Worker.InitialTotal=0;view.Elapsed=1;Need(gate.Visible(view),"runtime_begin");
        view.Elapsed=26;Need(!gate.Visible(view),"bounded_window");
    }
    static void RepliesWithoutMenu()
    {
        double now=30;var bridge=new FakeBridge{StartupReleased=true};var p=new Presentation(bridge,()=>now,"en");
        var s=new Surface{Text="Continue"};p.Observe(s);var unit=bridge.Requests.Values.Single();bridge.Ready(unit,"Continuar");
        p.PumpPending(()=>false);Need(s.Text=="Continue","budget_retains_reply");
        p.PumpPending(()=>true);Need(s.Text=="Continuar"&&s.Writes==1&&bridge.Requests.Count==1,"ready_without_rescan_or_inference");
        p.PumpPending(()=>true);Need(s.Writes==1,"no_repeated_write");p.RestoreAll();Need(s.Text=="Continue","restore");
        bridge=new FakeBridge{StartupReleased=true};p=new Presentation(bridge,()=>now,"en");
        s=new Surface{Text="Continue"};p.Observe(s);unit=bridge.Requests.Values.Single();
        s.Text="Exit";bridge.Ready(unit,"Continuar");p.PumpPending(()=>true);Need(s.Text=="Exit"&&s.Writes==0,"late_reply_keeps_new_text");
        bridge=new FakeBridge{StartupReleased=true};p=new Presentation(bridge,()=>now,"en");s=new Surface();p.Observe(s);unit=bridge.Requests.Values.Single();
        s.EditableOrSensitive=true;bridge.Ready(unit,"Iniciar");p.PumpPending(()=>true);Need(s.Text=="Start"&&s.Writes==0,"late_reply_does_not_write_input");
    }
    public static void Run(){RuntimeWindow();RepliesWithoutMenu();Console.WriteLine("RA08_FIX8_PENDING_REPLY_AND_RUNTIME_PREPARATION_CONTRACTS_PASS");}
}
