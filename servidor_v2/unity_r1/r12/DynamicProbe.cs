using System;
using System.Collections.Generic;
using System.Globalization;
using Servidor.UnityR5;
using Servidor.UnityR12;
class DynamicProbe {
    static int n;
    static void Check(bool ok,string name){if(!ok)throw new Exception(name);n++;Console.WriteLine("PASS "+name);}
    class Store:ITranslationStore{
        public Dictionary<string,string> Answers=new Dictionary<string,string>();
        public HashSet<string> Unique=new HashSet<string>();
        public string Last;
        string Key(Line l){return l.Context+"|"+l.Id+"|"+l.Language+"|"+l.Text;}
        public void Request(Line l,Priority p){Last=l.Text;Unique.Add(Key(l));}
        public string Lookup(Line l){string answer;return Answers.TryGetValue(Key(l),out answer)?answer:null;}
        public void Set(DynamicTemplate t,string value){Answers[Key(t.Source)]=value;}
    }
    class Slot:IRenderSlot{
        public string Text="";public int Size=24,Writes;
        public bool IsAlive=true,Input,Reject;
        public string Id{get{return "hud";}}public string Current{get{return Text;}}
        public bool Alive{get{return IsAlive;}}public bool Editable{get{return Input;}}
        public object Capture(){return new object[]{Text,Size};}
        public bool TrySet(string s){Writes++;Text=s;Size=18;return !Reject;}
        public void Restore(object snap){var a=(object[])snap;Text=(string)a[0];Size=(int)a[1];}
    }
    static Dictionary<string,string> V(string k,string v){var d=new Dictionary<string,string>();d.Add(k,v);return d;}
    static bool Throws(Action action){try{action();return false;}catch(ArgumentException){return true;}}
    static void Main(){
        var count=new DynamicTemplate("hud","inventory","en","<color=red>Coins:</color> {count}");
        var store=new Store();var slot=new Slot();bool owner=true;
        var binding=new DynamicBinding(store,slot,delegate{return owner;});
        slot.Text=" <color=red>Coins:</color> 1";
        Check(!binding.Observe(count,V("count","1")),"must-match-authored-original");
        slot.Text=count.FormatOriginal(V("count","1"));
        Check(binding.Observe(count,V("count","1"))&&binding.Tick()==DynamicState.Waiting,"no-partial-first-output");
        store.Set(count,"<color=red>Monedas:</color> {count}");
        Check(binding.Tick()==DynamicState.Translated&&slot.Text=="<color=red>Monedas:</color> 1","formatted-native-control");
        Check(binding.Restore()&&slot.Text=="<color=red>Coins:</color> 1"&&slot.Size==24,"restores-latest-original");
        for(int i=0;i<10000;i++){
            var values=V("count",i.ToString(CultureInfo.InvariantCulture));
            slot.Text=count.FormatOriginal(values);slot.Size=24;
            if(!binding.Observe(count,values)||binding.Tick()!=DynamicState.Translated||slot.Text!="<color=red>Monedas:</color> "+values["count"])
                throw new Exception("dynamic-value-"+i);
        }
        Check(store.Unique.Count==1&&store.Last==count.Source.Text,"10000-values-one-template-key");
        var name=new DynamicTemplate("hud","greeting","en","Welcome, {player}!");
        store.Set(name,"¡Bienvenido, {player}!");
        var who=V("player","María 日本語");
        slot.Text=name.FormatOriginal(who);slot.Size=24;
        Check(binding.Observe(name,who)&&binding.Tick()==DynamicState.Translated&&slot.Text=="¡Bienvenido, María 日本語!","name-not-translated");
        Check(store.Last==name.Source.Text&&!store.Last.Contains("María"),"runtime-values-not-sent");
        var pair=new DynamicTemplate("hud","stats","en","{first} / {last} / {first}");
        var names=V("first","25");names.Add("last","40");
        Check(pair.FormatTranslated("{first} de {last} / {first}",names)=="25 de 40 / 25","repeated-placeholders-exact");
        Check(Throws(delegate{pair.FormatTranslated("{last} de {first} / {first}",names);}),"placeholder-order-protected");
        Check(Throws(delegate{pair.FormatTranslated("{first} de {last}",names);}),"missing-placeholder-protected");
        Check(Throws(delegate{new DynamicTemplate("hud","stats","en","Coins: {count:plural:coin|coins}");}),"smart-logic-requires-owner");
        Check(Throws(delegate{new DynamicTemplate("hud","stats","en","<color={value}>Coins</color> {count}");}),"dynamic-markup-forbidden");
        foreach(string value in new string[]{"<b>x</b>","{count}","[Enter]","\nline","%s","\u202ehello","\ud800"}){
            Check(Throws(delegate{name.FormatOriginal(V("player",value));}),"unsafe-value-rejected");
        }
        Check(Throws(delegate{name.FormatOriginal(V("wrong","Ana"));}),"wrong-variable-rejected");
        slot.Text=name.FormatOriginal(V("player","Ana"));binding.Observe(name,V("player","Ana"));
        slot.Text="Another screen";owner=false;
        Check(binding.Tick()==DynamicState.Invalidated&&slot.Text=="Another screen","stale-screen-safe");
        owner=true;slot.Text=count.FormatOriginal(V("count","55"));slot.Size=24;slot.Reject=true;
        binding.Observe(count,V("count","55"));
        Check(binding.Tick()==DynamicState.LayoutRejected&&slot.Text=="<color=red>Coins:</color> 55"&&slot.Size==24,"fit-failure-rolls-back");
        int writes=slot.Writes;binding.Tick();Check(slot.Writes==writes,"no-repeated-failed-layout");
        slot.Reject=false;slot.Input=true;Check(!binding.Observe(count,V("count","55")),"editable-protected");
        slot.Input=false;var singular=new DynamicTemplate("hud","singular","en","{count} coin");
        var plural=new DynamicTemplate("hud","plural","en","{count} coins");
        store.Set(singular,"{count} moneda");store.Set(plural,"{count} monedas");
        slot.Text=singular.FormatOriginal(V("count","1"));binding.Observe(singular,V("count","1"));
        Check(binding.Tick()==DynamicState.Translated&&slot.Text=="1 moneda","owner-singular-variant");
        slot.Text=plural.FormatOriginal(V("count","2"));binding.Observe(plural,V("count","2"));
        Check(binding.Tick()==DynamicState.Translated&&slot.Text=="2 monedas","owner-plural-variant");
        Console.WriteLine("UNITY_R12_DYNAMIC_PASS "+n);
    }
}
