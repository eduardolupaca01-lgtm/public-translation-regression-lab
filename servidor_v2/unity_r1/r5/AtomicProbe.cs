using System;
using Servidor.UnityR5;
class AtomicProbe {
    class Slot : IRenderSlot {
        public string Key,Text;public int FontSize=24;public bool Valid=true,Input=false,Accept=true,Throw=false;
        public Slot(string id,string text){Key=id;Text=text;}
        public string Id {get{return Key;}}
        public string Current {get{return Text;}}
        public bool Alive {get{return Valid;}}
        public bool Editable {get{return Input;}}
        public object Capture(){return new object[]{Text,FontSize};}
        public bool TrySet(string value){Text=value;FontSize=14;if(Throw)throw new Exception("test");return Accept;}
        public void Restore(object snapshot){var a=(object[])snapshot;Text=(string)a[0];FontSize=(int)a[1];}
    }
    static int n;
    static void Check(bool ok,string msg){if(!ok)throw new Exception(msg);n++;Console.WriteLine("PASS "+msg);}
    static void Main(){
        Slot a=new Slot("left","Open"),b=new Slot("right","Close");
        AtomicFrameView view=new AtomicFrameView(delegate(long r){return r==1;});
        view.Bind(1,new IRenderSlot[]{a,b});
        Line[] translated={new Line("left","choice","en","Abrir"),new Line("right","choice","en","Cerrar")};
        b.Accept=false;
        Check(!view.TryPresent(1,translated)&&a.Text=="Open"&&b.Text=="Close"&&a.FontSize==24&&b.FontSize==24,"failed-choice-rolls-back-all-native-properties");
        b.Accept=true;b.Throw=true;
        bool caught=false;try{view.TryPresent(1,translated);}catch(Exception){caught=true;}
        Check(caught&&a.Text=="Open"&&b.Text=="Close"&&a.FontSize==24&&b.FontSize==24,"native-exception-rolls-back");
        b.Throw=false;
        Check(!view.TryPresent(1,new Line[]{translated[1],translated[0]}),"wrong-order-blocked");
        Check(view.TryPresent(1,translated)&&a.Text=="Abrir"&&b.Text=="Cerrar","atomic-native-frame");
        Check(view.RestoreOriginal(1)&&a.Text=="Open"&&b.Text=="Close"&&a.FontSize==24,"exact-original-layout");
        view.Bind(1,new IRenderSlot[]{a,b});b.Text="Changed by game";
        Check(!view.TryPresent(1,translated)&&b.Text=="Changed by game"&&!view.RestoreOriginal(1),"external-owner-not-overwritten");
        b.Text="Close";view.Bind(1,new IRenderSlot[]{a,b});b.Input=true;
        Check(!view.TryPresent(1,translated),"editable-field-refused");
        Console.WriteLine("UNITY_R5_ATOMIC_PASS "+n);
    }
}
