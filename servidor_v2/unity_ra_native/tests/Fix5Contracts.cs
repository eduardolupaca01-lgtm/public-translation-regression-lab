using System;
using System.Linq;
using UnityRA.Native;
static class Fix5Contracts
{
    sealed class Label
    {
        public string Text="Mysterious Voice";
        public int maxVisibleCharacters{get;set;}=1;
    }
    static void Check(bool value,string reason){if(!value)throw new Exception("RA08_FIX5_"+reason);}
    public static void Run()
    {
        for(int source=1;source<60;source++)for(int target=1;target<60;target++)for(int n=0;n<65;n++)
            Check(RevealLease.MapVisible(n,source,target)>=n,"reveal_must_never_decrease");
        var label=new Label();
        var lease=RevealLease.Apply(label,()=>label.Text,v=>label.Text=v,"Mysterious Voice","Voz misteriosa");
        Check(label.maxVisibleCharacters==1&&label.Text=="Voz misteriosa","speaker_first_character_disappeared");
        for(int n=1;n<=16;n++)
        {
            label.maxVisibleCharacters=RevealLease.BeforeGameVisibleWrite(label,n);
            lease.Maintain();Check(label.maxVisibleCharacters>=n,"shorter_name_hidden");
        }
        lease.Release();Check(label.Text=="Voz misteriosa","release_erased_name");
        label=new Label{Text="You died.",maxVisibleCharacters=9};
        lease=RevealLease.Apply(label,()=>label.Text,v=>label.Text=v,"You died.","Tú moriste.");
        for(int n=0;n<3;n++){label.maxVisibleCharacters=RevealLease.BeforeGameVisibleWrite(label,9);Check(label.maxVisibleCharacters==11,"repeated_original_limit");}
        label.Text="Next line";RevealLease.GameTextChanged(label);label.maxVisibleCharacters=0;
        lease.Release();lease.Maintain();Check(label.maxVisibleCharacters==0&&label.Text=="Next line","next_line_modified");
        label=new Label();bool threw=false;
        try{RevealLease.Apply(label,()=>label.Text,v=>{label.Text=v;if(v=="Voz misteriosa")throw new InvalidOperationException();},"Mysterious Voice","Voz misteriosa");}
        catch(InvalidOperationException){threw=true;}
        Check(threw&&label.Text=="Mysterious Voice"&&!RevealLease.IsWriting,"setter_failure_left_partial_state");
        Check(RevealLease.Apply(label,()=>label.Text,v=>label.Text=v,label.Text,"")==null&&label.Text=="Mysterious Voice","empty_translation");
        double now=30;var bridge=new FakeBridge{StartupReleased=true};var p=new Presentation(bridge,()=>now,"en");var s=new Surface{Text="Start",Font=false};
        p.Observe(s);var unit=bridge.Requests.Values.First();bridge.Ready(unit,"Iniciar");p.Observe(s);
        Check(s.Text=="Start"&&p.FontRejected==1,"font_original_preservation");
        s.Font=true;now+=3;p.Observe(s);Check(s.Text=="Iniciar"&&p.Applied==1,"font_never_retried");
        var denied=new Surface{Slot="secret",Text="Account",EditableOrSensitive=true};p.Observe(denied);
        Check(!bridge.Requests.Values.Any(u=>u.Text=="Account"),"editable_field_captured");
        Check(SourceLanguage.Infer("Right?")=="en","short_question");
        Check(SourceLanguage.Infer("Alice")==null,"proper_name_guessed");
        Console.WriteLine("RA08_FIX5_NONDECREASING_REVEAL_ROLLBACK_FONT_RETRY_PASS");
    }
}
