using System;
using System.Collections.Generic;
using Servidor.UnityR5;
using Servidor.UnityR9;
class R9Probe {
    static int n;
    static void Check(bool yes,string name){if(!yes)throw new Exception(name);n++;Console.WriteLine("PASS "+name);}
    class Store:ITranslationStore{
        public Dictionary<string,string> results=new Dictionary<string,string>();
        public Dictionary<string,Priority> requests=new Dictionary<string,Priority>();
        public void Request(Line l,Priority p){if(!requests.ContainsKey(l.Id)||(int)p<(int)requests[l.Id])requests[l.Id]=p;}
        public string Lookup(Line l){string s;return results.TryGetValue(l.Id,out s)?s:null;}
    }
    class Slot:IRenderSlot{
        public string Key,Text;public int Size=24;public bool EditableFlag,Reject,Active=true;
        public Slot(string k,string t){Key=k;Text=t;}
        public string Id{get{return Key;}}public string Current{get{return Text;}}
        public bool Alive{get{return Active;}}public bool Editable{get{return EditableFlag;}}
        public object Capture(){return new object[]{Text,Size};}
        public bool TrySet(string t){if(Reject)return false;Text=t;Size=18;return true;}
        public void Restore(object s){object[] a=(object[])s;Text=(string)a[0];Size=(int)a[1];}
    }
    static Line L(string id,string text){return new Line(id,"scene","en",text);}
    static void Main(){
        double clock=0;bool owner=true,visible=true;int shows=0;
        Store store=new Store();DeferredStore deferred=new DeferredStore(128);
        var frame=new SceneFrame(deferred,delegate(string source,string translated){return source!=translated;},delegate{return clock;},
            delegate{return owner;},delegate(bool value){visible=value;if(value)shows++;});
        Slot dialog=new Slot("dialog","Open");Slot choice=new Slot("choice","Yes");
        frame.Begin(new Line[]{L("dialog","Open"),L("choice","Yes")},new IRenderSlot[]{dialog,choice},1.5,true);
        Check(!visible&&frame.State==DisplayState.Waiting,"holds-original-before-first-paint");
        deferred.Attach(store);
        Check(store.requests["dialog"]==Priority.Current&&store.requests["choice"]==Priority.Current,"startup-requests-replayed");
        store.results["dialog"]="Abre la puerta principal";
        Check(frame.Tick()==DisplayState.Waiting&&!visible,"no-partial-frame");
        store.results["choice"]="Sí";
        Check(frame.Tick()==DisplayState.Translated&&visible&&shows==1&&dialog.Text=="Abre la puerta principal"&&choice.Text=="Sí","first-view-atomic-spanish");
        frame.Close(true);
        Check(dialog.Text=="Open"&&choice.Text=="Yes"&&dialog.Size==24,"exact-restore");
        Slot notice=new Slot("notice","Quest started");
        frame.Begin(new Line[]{L("notice","Quest started")},new IRenderSlot[]{notice},.5,true);clock=1;
        Check(frame.Tick()==DisplayState.Original&&visible,"deadline-fail-open");
        store.results["notice"]="Misión iniciada";
        Check(frame.Tick()==DisplayState.Translated&&notice.Text=="Misión iniciada","late-same-notification");
        owner=false;notice.Text="New scene";
        frame.Close(true);Check(notice.Text=="New scene","old-owner-not-restored");
        owner=true;Slot a=new Slot("a","Start"),b=new Slot("b","Continue");
        store.results["a"]="Comenzar";store.results["b"]="Continuar la aventura";
        b.Reject=true;
        // The authored original stays readable on failure. Refuse only the translation.
        b.Reject=false;store.results.Remove("b");
        frame.Begin(new Line[]{L("a","Start"),L("b","Continue")},new IRenderSlot[]{a,b},1,true);
        b.Reject=true;store.results["b"]="Continuar la aventura";
        Check(frame.Tick()==DisplayState.Closed&&visible&&a.Text=="Start"&&b.Text=="Continue","failed-commit-releases-visibility");
        b.Reject=false;Slot no=new Slot("no","No");
        frame.Begin(new Line[]{L("no","No")},new IRenderSlot[]{no},1,true);
        Check(frame.State==DisplayState.Translated&&visible&&no.Text=="No","invariant-choice");
        frame.Close(false);
        Slot input=new Slot("input","Player");input.EditableFlag=true;
        bool blocked=false;try{frame.Begin(new Line[]{L("input","Player")},new IRenderSlot[]{input},1,true);}catch(ArgumentException){blocked=true;}
        Check(blocked&&visible&&input.Text=="Player","editable-input-fails-open");
        var prep=new SessionPreparation(deferred,delegate{return clock;},delegate(string x,string y){return x!=y;});
        Check(!prep.Waiting&&!prep.Diagnostics,"clean-main-menu");
        prep.Start(new Line[]{L("later","Next")});Check(prep.Waiting&&prep.Total==1&&prep.Ready==0&&prep.RemainingSeconds==25,"optional-entry-preparation");
        prep.ToggleDiagnostics();Check(prep.Diagnostics&&prep.Waiting,"diagnostics-independent");
        prep.PlayNow();Check(!prep.Waiting&&prep.Diagnostics,"F9-does-not-cancel-worker");
        var pending=new DeferredStore(128);
        for(int i=0;i<128;i++)pending.Request(L("future"+i,"Next"),Priority.Inventory);
        pending.Request(L("foreground","Now"),Priority.Current);
        Store live=new Store();pending.Attach(live);
        Check(live.requests.Count==128&&live.requests["foreground"]==Priority.Current,"startup-bounded-priority");
        Check(TextContract.Valid("<color=red>Open</color> {player} 25%\r\n[Enter]","<color=red>Abre</color> {player} 25%\r\n[Enter]"),"native-controls-preserved");
        Check(!TextContract.Valid("Open {player} 25%","Abre {other} 25%")&&!TextContract.Valid("Open 25%","Abre 30%"),"native-control-corruption-rejected");
        Check(!TextContract.Valid("<b>Open</b>","<b>Abre")&&!TextContract.Valid("Open","Open"),"native-partial-output-rejected");
        Console.WriteLine("UNITY_R9_OWNER_FLOW_PASS "+n);
    }
}
