// Datos y escenas ficticias para probar el mecanismo CLR de arranque y el catálogo vivo.
using System;
using System.IO;
using System.Diagnostics;
using System.Threading;
using System.Collections.Generic;
using Script=Yukar.Common.Rom.Script;
using Kind=Yukar.Common.Rom.Script.Command.FuncType;
namespace Yukar.Engine {
 public sealed class LocalizedCatalog:Yukar.Common.Catalog {}
}
namespace PruebaHost {
 public static class Inicio {
  public static int Main(){
   string folder=File.ReadAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,".ia-bakin-session-v4"));
   var dm=AppDomain.CurrentDomain.DomainManager;File.WriteAllText(Path.Combine(folder,"host-start"),(dm==null?"no manager":dm.GetType().FullName)+" | "+AppDomain.CurrentDomain.FriendlyName);
   var g=new Yukar.Engine.GameMain();g.catalog=new Yukar.Engine.LocalizedCatalog();
   if(g.catalog.GetType().Assembly.GetType("Yukar.Common.Rom.Script",false)!=null||g.catalog.GetType().BaseType.Assembly!=typeof(Script).Assembly)return 9;
   Yukar.Engine.GameMain.instance=g;
   var s=new Script();var message=new Script.StringAttr("Please open the door.");
   var choice=new Script.StringAttr("Continue");var other=new Script.StringAttr("Go back");
   var actor=new Script.StringAttr("Tomoya");var code=new Script.StringAttr("Continue");
   var count=new Script.IntAttr{value=2};
   var named=new Script.StringAttr(@"\NPL[Alex]Please close the door.");
   var telop=new Script.StringAttr("Welcome to the village.");
   var sprite=new Script.StringAttr("Village map");
   var index=new Script.IntAttr{value=3};
   var node=new Yukar.Common.Rom.LayoutProperties.LayoutNode();
   var cfg=new Yukar.Common.Rom.MenuSettings.MenuItem("Options","KEEP_BUTTON");
   var child=new Yukar.Common.Rom.MenuSettings.MenuItem("Keyboard Bindings","KEEP_BINDINGS");
   cfg.subItems.Add(child);node.MenuSettings.items.Add(cfg);g.catalog.layouts.AllLayoutNodes.Add(node);
   var panel=new Yukar.Engine.TextPanel("Options");
   var manager=new Yukar.Engine.LayoutManager();manager.LayoutDrawer.items.Add(panel);g.freeLayouts.Add(manager);
   s.commands.Add(new Script.Command(Kind.DIALOGUE,message,actor));
   s.commands.Add(new Script.Command(Kind.CHOICES,count,choice,other));
   s.commands.Add(new Script.Command(Kind.OTHER,code));
   s.commands.Add(new Script.Command(Kind.DIALOGUE,named,actor));
   s.commands.Add(new Script.Command(Kind.TELOP,telop,index));
   s.commands.Add(new Script.Command(Kind.SPTEXT,index,sprite));
   g.catalog.items.Add(s);g.mapScene.exclusiveRunner=new Yukar.Engine.Runner(s);
   var future=new Script();var next=new Script.StringAttr("Where is the door?");var answer=new Script.StringAttr("Stay here");
   future.commands.Add(new Script.Command(Kind.MESSAGE,next));
   future.commands.Add(new Script.Command(Kind.CHOICES,new Script.IntAttr{value=1},answer));
   var third=new Script();var thirdMsg=new Script.StringAttr("Close the window.");var thirdChoice=new Script.StringAttr("Wait here");
   third.commands.Add(new Script.Command(Kind.MESSAGE,thirdMsg));
   third.commands.Add(new Script.Command(Kind.CHOICES,new Script.IntAttr{value=1},thirdChoice));
   bool reset=false,advanced=false,changed=false;int checks=0;
   for(int i=0;i<3500;i++){
     g.taskManager.Update();
     if(!reset&&File.Exists(Path.Combine(folder,"bridge-contract"))){g.taskManager.Clear();reset=true;}
     if(actor.value!="Tomoya"||code.value!="Continue"||count.value!=2||index.value!=3||cfg.name!="KEEP_BUTTON"||cfg.actionTargetVariable!="KEEP_BUTTON"||child.name!="KEEP_BINDINGS"||g.catalog.settings.glossary.unknownControl!="CONTROL_KEEP")return 2;
     if(reset&&!advanced&&message.value=="Por favor, abre la puerta."&&choice.value=="Continuar"&&other.value=="Volver"&&named.value==@"\NPL[Alex]Por favor, cierra la puerta."&&telop.value=="Bienvenido al pueblo."&&sprite.value=="Mapa del pueblo"&&cfg.text=="Opciones"&&child.text=="Teclado"&&panel.Current()=="Opciones"&&g.catalog.settings.glossary.askExitGame=="¿Seguro que quieres salir del juego?"&&g.catalog.settings.glossary.yes=="Sí"&&g.catalog.settings.glossary.no=="No"){
       advanced=true;g.taskManager.Clear();g.catalog.items.Add(future);g.mapScene.exclusiveRunner=new Yukar.Engine.Runner(future);
     }
     if(advanced&&!changed&&next.value=="¿Dónde está la puerta?"&&answer.value=="Quedarse aquí"){
       changed=true;g.taskManager.Clear();var oldSettings=g.catalog.settings;g.catalog=new Yukar.Engine.LocalizedCatalog();g.catalog.settings=oldSettings;g.catalog.items.Add(third);
       g.mapScene.exclusiveRunner=new Yukar.Engine.Runner(third);
     }
     if(changed&&thirdMsg.value=="Cierra la ventana."&&thirdChoice.value=="Espera aquí"){
       if(++checks>20){if(Int32.Parse(File.ReadAllText(Path.Combine(folder,"bridge-attach")))<4)return 4;File.WriteAllText(Path.Combine(folder,"result"),"LOCALIZEDCATALOG_TRES_REINICIOS_TELOP_SPRITE_MENUS_GLOSARIO_OK");return 0;}
     }
     Thread.Sleep(15);
   }
   return 3;
  }
 }
}
