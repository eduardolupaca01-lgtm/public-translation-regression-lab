using System;
using Servidor.UnityR2;
class Probe {
    class Fake : ISurface {
        public string Text="Open";public bool IsAlive=true,Input=false,Allow=true; public int Count;
        public string Current {get{return Text;}}
        public bool Alive {get{return IsAlive;}}
        public bool Editable {get{return Input;}}
        public bool TryDisplay(string text){if(!Allow)return false;Text=text;return true;}
        public void Reveal(double fraction){Count=Layout.RevealedCount(Text.Length,fraction);}
    }
    static void Check(bool ok,string name){if(!ok)throw new Exception(name);Console.WriteLine("PASS "+name);}
    static void Main(){
        Fake f=new Fake();Projection p=new Projection(f,delegate(string a,string b){return a!=b;});
        Ticket t=p.Begin("Open",0.5);
        Check(p.Accept(t,"Abre la puerta principal."),"same-native-surface");
        Check(f.Text=="Abre la puerta principal.","full-text-not-truncated");
        Check(f.Count==f.Text.Length/2,"animation-recomputed");
        p.SetReveal(1);Check(f.Count==f.Text.Length,"complete-animation");
        Check(p.Restore()&&f.Text=="Open","restore-original");
        Ticket old=p.Begin("Open",1);Ticket next=p.Begin("Next",1);
        Check(!p.Accept(old,"Abre"),"stale-generation");
        Check(p.Accept(next,"Siguiente"),"current-generation");
        f.Text="Game update";Check(!p.Accept(next,"Otra"),"external-owner-protected");
        Check(!p.Restore()&&f.Text=="Game update","external-text-not-overwritten");
        f.Input=true;Check(p.Begin("Player",1)==null,"editable-field-protected");
        f.Input=false;Ticket live=p.Begin("Open",1);f.IsAlive=false;Check(!p.Accept(live,"Abre"),"destroyed-control-protected");
        f.IsAlive=true;Ticket fit=p.Begin("Open",1);f.Allow=false;Check(!p.Accept(fit,"Abre la puerta")&&f.Text=="Open","layout-failure-keeps-original");
        string text="Una frase larga";int s=Layout.LargestReadable(text,20,10,delegate(string full,int size){return full==text&&size<=13;});
        Check(s==13,"largest-fitting-font");
        Check(Layout.LargestReadable(text,20,10,delegate(string full,int size){return false;})==0,"native-reflow-required");
        Check(Layout.RevealedCount(39,1)==39&&Layout.RevealedCount(39,.5)==19,"native-count");
    }
}
