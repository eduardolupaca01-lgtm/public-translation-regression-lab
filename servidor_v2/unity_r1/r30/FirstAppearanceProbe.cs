using System;
using System.Collections.Generic;
using Servidor.UnityR5;
using Servidor.UnityR12;
using Servidor.UnityR30;
class FirstAppearanceProbe {
    static int count;
    static void Check(bool ok,string label){if(!ok)throw new Exception(label);count++;Console.WriteLine("PASS "+label);}
    sealed class Store:ITranslationStore {
        public readonly Dictionary<string,string> Answers=new Dictionary<string,string>();
        public readonly HashSet<string> Keys=new HashSet<string>();
        public readonly List<Priority> Priorities=new List<Priority>();
        string Key(Line l){return l.Context+"|"+l.Id+"|"+l.Language+"|"+l.Text;}
        public void Request(Line l,Priority p){Keys.Add(Key(l));Priorities.Add(p);}
        public string Lookup(Line l){string v;return Answers.TryGetValue(Key(l),out v)?v:null;}
        public void Put(Line l,string s){Answers[Key(l)]=s;}
    }
    sealed class Slot:IRenderSlot {
        readonly string id;
        public Slot(string key,string value){id=key;Text=value;}
        public string Text;public int Size=24,Writes,Capacity=1000;public bool Input,Live=true;
        public string Id{get{return id;}}public string Current{get{return Text;}}
        public bool Alive{get{return Live;}}public bool Editable{get{return Input;}}
        public object Capture(){return new object[]{Text,Size};}
        public bool TrySet(string value){Writes++;Text=value;Size=18;return value.Length<=Capacity;}
        public void Restore(object snap){object[] s=(object[])snap;Text=(string)s[0];Size=(int)s[1];}
    }
    static Dictionary<string,string> Values(string value){
        var v=new Dictionary<string,string>();v.Add("count",value);return v;
    }
    static void Main(){
        var memory=new Store();double now=0;bool owned=true,visible=true;int hides=0,shows=0;
        var frame=new FirstAppearance(memory,delegate{return now;},delegate{return owned;},
            delegate(bool v){visible=v;if(v)shows++;else hides++;});
        var line=new Line("dialog","quest","en","Open the door.");
        var no=new Line("choice","quest","en","No");
        var template=new DynamicTemplate("hud","inventory","en","<b>Coins:</b> {count}");
        var a=new Slot("dialog",line.Text);var b=new Slot("choice",no.Text);var hud=new Slot("hud",template.FormatOriginal(Values("25")));
        var units=new PresentationUnit[]{new PresentationUnit(line,a),new PresentationUnit(no,b),new PresentationUnit(template,Values("25"),hud)};
        Check(frame.Begin(units,25)==DisplayState.Waiting&&!visible&&a.Writes==0&&hud.Writes==0,"owner-first-frame-held");
        Check(frame.Total==3&&frame.Ready==1&&frame.RemainingSeconds==25,"preparation-counter");
        frame.Prefetch(new Line[]{new Line("next","quest2","en","Follow me.")},1);
        Check(memory.Priorities[0]==Priority.Current&&memory.Priorities[memory.Priorities.Count-1]==Priority.Next,"current-before-speculation");
        memory.Put(line,"Abre la puerta.");
        Check(frame.Tick()==DisplayState.Waiting&&a.Writes==0&&!visible,"no-partial-dialogue-choice-counter");
        memory.Put(template.Source,"<b>Monedas:</b> {count}");
        Check(frame.Tick()==DisplayState.Translated&&visible&&a.Text=="Abre la puerta."&&b.Text=="No"&&hud.Text=="<b>Monedas:</b> 25","atomic-first-spanish");
        int writes=hud.Writes;frame.Tick();Check(hud.Writes==writes,"no-duplicate-render");
        frame.Close(true);Check(a.Text==line.Text&&hud.Text==template.FormatOriginal(Values("25"))&&hud.Size==24,"exact-authored-rollback");
        foreach(string key in memory.Keys)if(key.Contains("25"))throw new Exception("runtime-value-leak");
        Check(true,"template-only-store-key");
        for(int i=0;i<10000;i++){
            string number=i.ToString(System.Globalization.CultureInfo.InvariantCulture);
            hud.Text=template.FormatOriginal(Values(number));
            frame.Begin(new PresentationUnit[]{new PresentationUnit(template,Values(number),hud)},0);
            if(hud.Text!="<b>Monedas:</b> "+number)throw new Exception("dynamic-value-"+i);
            frame.Close(true);
        }
        Check(memory.Keys.Count==3,"10000-values-one-template-key");
        var delayed=new Line("dialog","late","en","Wait here.");
        a.Text=delayed.Text;int oldWrites=a.Writes;now=10;
        frame.Begin(new PresentationUnit[]{new PresentationUnit(delayed,a)},2);
        now=12;Check(frame.Tick()==DisplayState.Original&&visible,"bounded-first-paint-fallback");
        memory.Put(delayed,"Espera aquí.");
        frame.Tick();Check(a.Text==delayed.Text&&a.Writes==oldWrites,"late-result-not-applied");
        frame.Close(false);
        var skip=new Line("dialog","skip","en","Look here.");
        a.Text=skip.Text;frame.Begin(new PresentationUnit[]{new PresentationUnit(skip,a)},25);
        frame.Skip();memory.Put(skip,"Mira aquí.");frame.Tick();
        Check(frame.State==DisplayState.Original&&a.Text==skip.Text&&visible,"f9-skip-no-late-write");
        frame.Close(false);
        var stale=new Line("dialog","stale","en","Leave now.");
        a.Text=stale.Text;frame.Begin(new PresentationUnit[]{new PresentationUnit(stale,a)},25);
        owned=false;a.Text="New owner text";memory.Put(stale,"Sal ahora.");
        int showCount=shows;frame.Tick();Check(a.Text=="New owner text"&&shows==showCount&&frame.State==DisplayState.Closed,"stale-owner-no-write-or-reveal");
        owned=true;visible=true;
        a.Text=line.Text;a.Input=true;
        bool rejected=false;try{frame.Begin(new PresentationUnit[]{new PresentationUnit(line,a)},0);}catch(ArgumentException){rejected=true;}
        Check(rejected&&visible&&a.Text==line.Text,"editable-control-protected");a.Input=false;
        var shortLine=new Line("dialog","layout","en","Open");
        var second=new Line("choice","layout","en","Yes");
        a.Text=shortLine.Text;a.Size=24;b.Text=second.Text;b.Size=24;a.Capacity=1000;b.Capacity=4;
        memory.Put(shortLine,"Abre ahora mismo");memory.Put(second,"Sí, continuar");
        Check(frame.Begin(new PresentationUnit[]{new PresentationUnit(shortLine,a),new PresentationUnit(second,b)},0)==DisplayState.LayoutRejected&&visible&&a.Text=="Open"&&b.Text=="Yes"&&a.Size==24&&b.Size==24,"whole-frame-layout-rejection-no-clipping");
        frame.Close(true);
        // These are controlled slot contracts, NOT a real Unity glyph/layout test.
        for(int ratio=2;ratio<=3;ratio++){
            var source=new Line("dialog","long"+ratio,"en","Open");
            a.Text=source.Text;a.Capacity=4*ratio;
            string target=new string('á',4*ratio);
            memory.Put(source,target);
            Check(frame.Begin(new PresentationUnit[]{new PresentationUnit(source,a)},0)==DisplayState.Translated&&a.Text==target,"full-"+ratio+"x-controlled-slot");
            frame.Close(true);
        }
        Console.WriteLine("UNITY_R30_CONTROLLED_FIRST_APPEARANCE_PASS cases="+count+" hides="+hides+" shows="+shows);
    }
}
