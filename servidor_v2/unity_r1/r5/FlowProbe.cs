using System;
using System.Collections.Generic;
using Servidor.UnityR5;
class FlowProbe {
    class Store : ITranslationStore {
        public Dictionary<string,string> Answers=new Dictionary<string,string>();
        public List<string> Requests=new List<string>();
        string Key(Line line){return line.Context+"|"+line.Language+"|"+line.Text;}
        public void Request(Line line,Priority p){Requests.Add(Key(line)+":"+((int)p));}
        public string Lookup(Line line){string v;return Answers.TryGetValue(Key(line),out v)?v:null;}
        public void Put(Line line,string text){Answers[Key(line)]=text;}
    }
    class View : IFrameView {
        public long Revision;public bool RejectSpanish;public List<Line[]> Writes=new List<Line[]>();
        public bool IsCurrent(long r){return r==Revision;}
        public bool TryPresent(long r,Line[] lines){
            if(!IsCurrent(r)||RejectSpanish&&lines[0].Text.StartsWith("Abre"))return false;
            Writes.Add((Line[])lines.Clone());return true;
        }
    }
    static int passed=0;
    static void Check(bool ok,string name){if(!ok)throw new Exception(name);passed++;Console.WriteLine("PASS "+name);}
    static void Main(){
        double now=0;Store s=new Store();View v=new View();
        Func<string,string,bool> quality=delegate(string a,string b){return a!=b&&b!="bad";};
        Flow f=new Flow(v,s,quality,delegate{return now;});
        Line dialogue=new Line("dialogue","scene1","en","Open");
        Line choice1=new Line("left","scene1-choice","en","Yes");
        Line choice2=new Line("right","scene1-choice","en","Decline");
        Line[] frame=new Line[]{dialogue,choice1,choice2};
        v.Revision=f.Begin(frame,1.5,true);
        Check(f.Tick()==DisplayState.Waiting&&v.Writes.Count==0,"first-paint-held");
        s.Put(dialogue,"Abre la puerta");s.Put(choice1,"Sí");
        Check(f.Tick()==DisplayState.Waiting&&v.Writes.Count==0,"no-partial-choice-commit");
        s.Put(choice2,"Rechazar");
        Check(f.Tick()==DisplayState.Translated&&v.Writes.Count==1,"first-paint-spanish");
        Check(v.Writes[0][1].Id=="left"&&v.Writes[0][2].Id=="right"&&v.Writes[0][1].Text=="Sí","choice-identities");
        Check(f.Tick()==DisplayState.Translated&&v.Writes.Count==1,"no-double-render");
        Line next=new Line("n","scene2","ja","次の場面");
        v.Revision=f.Begin(new Line[]{next},1,true);now=2;
        Check(f.Tick()==DisplayState.Original&&v.Writes.Count==2,"bounded-fail-open");
        s.Put(next,"Siguiente escena");
        Check(f.Tick()==DisplayState.Translated&&v.Writes.Count==3,"late-same-scene");
        Line notice=new Line("notice","notice","en","Quest started");
        v.Revision=f.Begin(new Line[]{notice},1,true);v.Revision++;
        s.Put(notice,"Misión iniciada");
        Check(f.Tick()==DisplayState.Closed&&v.Writes.Count==3,"stale-notification-ignored");
        Line other=new Line("other","scene3","en","Open");
        v.Revision=f.Begin(new Line[]{other},25,true);f.Skip();
        Check(f.Tick()==DisplayState.Original&&v.Writes.Count==4,"play-now-releases");
        Check(s.Lookup(other)==null,"context-not-cross-contaminated");
        s.Put(other,"Abre la puerta principal");v.RejectSpanish=true;
        Check(f.Tick()==DisplayState.LayoutRejected&&v.Writes.Count==4,"no-clipped-translation");
        Check(f.Tick()==DisplayState.LayoutRejected&&v.Writes.Count==4,"no-repeat-layout-failure");
        v.RejectSpanish=false;
        Line safe=new Line("save","menu","en","Save");
        v.Revision=f.Begin(new Line[]{safe},0,false);f.Tick();s.Put(safe,"Guardar");
        Check(f.Tick()==DisplayState.Original,"owner-disallows-late");
        f.Prefetch(new Line[]{dialogue,next,notice},2);
        Check(s.Requests[s.Requests.Count-1].EndsWith(":1"),"prefetch-priority");
        Preparation prep=new Preparation(s,delegate{return now;},quality);
        Line later=new Line("later","scene4","en","Later");prep.Start(new Line[]{later,dialogue},25);
        Check(prep.Waiting&&prep.Ready==1&&prep.Total==2&&prep.RemainingSeconds==25,"initial-preparation");
        prep.PlayNow();Check(!prep.Waiting&&prep.Ready==1,"initial-preparation-cancellable");
        prep.Start(new Line[]{later,dialogue},25);s.Put(later,"Después");Check(!prep.Waiting&&prep.Ready==2,"prepared-reopens");
        string full="Un texto español considerablemente más largo.";
        FitDecision fit=FullTextLayout.Choose(full,24,14,delegate(string t,int n){return t==full&&n<=18;},null);
        Check(fit.Mode==FitMode.SmallerFont&&fit.FontSize==18,"full-string-fit");
        fit=FullTextLayout.Choose(full,24,14,delegate(string t,int n){return false;},delegate(string t,int n){return t==full&&n==14;});
        Check(fit.Mode==FitMode.NativeReflow,"native-reflow");
        fit=FullTextLayout.Choose(full,24,14,delegate(string t,int n){return false;},null);
        Check(fit.Mode==FitMode.Unsupported&&fit.FontSize==0,"never-truncate");
        Check(FullTextLayout.Reveal(73,.5)==36&&FullTextLayout.Reveal(73,1)==73,"full-animation");
        Line no=new Line("no","choice","en","No");
        Line yes=new Line("yes","choice","en","Yes");
        s.Put(yes,"Sí");
        int requests=s.Requests.Count;
        v.Revision=f.Begin(new Line[]{yes,no},1.5,true);
        Check(f.Tick()==DisplayState.Translated&&v.Writes[v.Writes.Count-1][1].Text=="No"&&s.Requests.Count==requests+1,"invariant-spanish-choice-does-not-block");
        Line unchanged=new Line("bad","choice","en","Open door");
        s.Put(unchanged,"Open door");v.Revision=f.Begin(new Line[]{unchanged},1.5,true);
        Check(f.Tick()==DisplayState.Waiting,"unchanged-arbitrary-text-still-rejected");
        var residents=new ResidentWindow<int>(4096);
        for(int i=0;i<100001;i++){
            int evicted;
            if(!residents.Admit(i,delegate(int key){return true;},out evicted))throw new Exception("resident cap stopped inventory");
        }
        Check(residents.Count==4096&&residents.Contains(100000)&&!residents.Contains(0),"100001-resident-turnover");
        var blocked=new ResidentWindow<int>(2);int drop;
        blocked.Admit(1,delegate(int k){return false;},out drop);
        blocked.Admit(2,delegate(int k){return false;},out drop);
        Check(!blocked.Admit(3,delegate(int k){return false;},out drop)&&blocked.Count==2,"active-requests-not-evicted");
        Check(blocked.Admit(3,delegate(int k){return k==1;},out drop)&&drop==1&&blocked.Contains(3),"temporary-backpressure-releases");
        Console.WriteLine("UNITY_R5_FLOW_PASS "+passed);
    }
}
