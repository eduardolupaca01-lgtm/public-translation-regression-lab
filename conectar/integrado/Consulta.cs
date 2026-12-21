using System;
using System.Windows.Forms;
using System.Drawing;
using System.IO;
using System.Collections.Generic;
using System.Text;

// Solo en la prueba de Windows. Contrato mínimo de los campos públicos de Bakin.
namespace Yukar.Engine {
 public class BakinObject {
  public TestCatalog catalog=new TestCatalog();
  public virtual void Start(){} public virtual void BeforeUpdate(){} public virtual void Destroy(){}
 }
 public class TestCatalog {
  public List<Yukar.Common.Rom.Script> items=new List<Yukar.Common.Rom.Script>();
  public List<Yukar.Common.Rom.Script> getFilteredItemList<T>(){return items;}
 }
}
namespace Yukar.Common.Rom {
 public class Script {
  public const string CANCEL_BRANCH_NAME="CANCEL_BRANCH";
  public class Attr {public virtual int GetInt(){return 0;}}
  public class StringAttr:Attr {public string value;public StringAttr(string s){value=s;}}
  public class IntAttr:Attr {public int value;public override int GetInt(){return value;}}
  public class Command {
   public enum FuncType {MESSAGE,DIALOGUE,CHOICES,OTHER}
   public FuncType type;public List<Attr> attrList=new List<Attr>();
   public Command(FuncType t,params Attr[] a){type=t;attrList.AddRange(a);}
  }
  public List<Command> commands=new List<Command>();
 }
}
namespace Neutral {
 using Script=Yukar.Common.Rom.Script;
 using Type=Yukar.Common.Rom.Script.Command.FuncType;
 public class Consulta {
  [STAThread] public static void Main(){
    var form=new Form{Text="DialogSample",StartPosition=FormStartPosition.CenterScreen,ClientSize=new Size(740,480)};
    string phrase="Please open the door.";
    var label=new Label{Text=phrase,AutoSize=true,Left=30,Top=310,Font=new Font("Arial",18)};
    form.Controls.Add(label);
    var plugin=new Bakin.IATraductoraBakin();
    var d=new Script.StringAttr(phrase);
    var c1=new Script.StringAttr("Continue");
    var c2=new Script.StringAttr("Go back");
    var omit=new Script.StringAttr("Continue");
    var actor=new Script.StringAttr("Tomoya");
    var cancel=new Script.StringAttr(Script.CANCEL_BRANCH_NAME);
    var s=new Script();
    s.commands.Add(new Script.Command(Type.DIALOGUE,d,actor));
    s.commands.Add(new Script.Command(Type.CHOICES,new Script.IntAttr{value=3},c1,c2,cancel,new Script.IntAttr()));
    s.commands.Add(new Script.Command(Type.OTHER,omit));
    plugin.catalog.items.Add(s);
    bool bakin=Environment.GetEnvironmentVariable("IA_BAKIN_SESSION")!=null;
    if(bakin)plugin.Start();
    var clock=new Timer{Interval=32};
    clock.Tick+=(o,e)=>{
      if(bakin){
        plugin.BeforeUpdate();
        if(c1.value=="Continuar"&&c2.value=="Volver"&&d.value!=phrase&&actor.value=="Tomoya"&&omit.value=="Continue"&&cancel.value==Script.CANCEL_BRANCH_NAME)
          label.Text=d.value;
      }else {
        string file=File.Exists("messages.json")?"messages.json":"Data/MapData/test.mps";
        try{
          var raw=Encoding.UTF8.GetString(File.ReadAllBytes(file));
          string firstChoice=file.EndsWith(".mps",StringComparison.OrdinalIgnoreCase)?"Seguir":"Continuar";
          if(raw.Contains(firstChoice)&&raw.Contains("Volver")&&!raw.Contains(phrase))label.Text="Recurso comprobado";
        }catch(IOException){}
      }
      if(label.Text!=phrase)form.Text="DialogSample ES";
    };
    form.Shown+=(o,e)=>{form.Activate();clock.Start();};
    Timer stop=new Timer{Interval=75000};stop.Tick+=(o,e)=>{form.Close();};stop.Start();
    Application.Run(form);plugin.Destroy();
  }
 }
}

