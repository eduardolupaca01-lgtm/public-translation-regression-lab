// Datos y escenas ficticias para probar el mecanismo CLR de arranque y el catálogo vivo.
using System;
using System.IO;
using System.Diagnostics;
using System.Threading;
using System.Collections.Generic;
using MessageEntry=Yukar.Engine.MessageReader.MessageEntry;
using Script=Yukar.Common.Rom.Script;
using Kind=Yukar.Common.Rom.Script.Command.FuncType;
namespace Yukar.Engine {
 public sealed class LocalizedCatalog:Yukar.Common.Catalog {}
}
namespace PruebaHost {
 public static class Inicio {
  public static int Main(){
   string folder=File.ReadAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,".ia-bakin-session-v4"));
   if(File.Exists(Path.Combine(folder,"expect-runtime-reject"))){
     string err=Path.Combine(folder,"bridge-error");
     return File.Exists(err)&&File.ReadAllText(err)=="REPRODUCTOR_HUELLA_NO_VERIFICADA"&&!File.Exists(Path.Combine(folder,"bridge-pid"))?0:43;
   }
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
   // Copias ya materializadas por el lector real ANTES de que la IA toque el catálogo.
   var visibleMessage=new MessageEntry("Please open the door.");
   visibleMessage.time=0;
   visibleMessage.parts[0].endTime=20;
   var visibleChoice=new MessageEntry("Continue");
   visibleChoice.time=0;
   var visibleChoice2=new MessageEntry("Go back");
   var messageLayout=new Yukar.Engine.LayoutManager{LayoutState=new Yukar.Engine.LayoutStateMessage()};
   messageLayout.LayoutDrawer.items.Add(new Yukar.Engine.TextPanel(""));
   messageLayout.GameContent.MessageEntry=visibleMessage;
   var choiceState=new Yukar.Engine.LayoutStateChoices();
   var choiceLayout=new Yukar.Engine.LayoutManager{LayoutState=choiceState};
   choiceLayout.LayoutDrawer.items.Add(new Yukar.Engine.TextPanel(""));
   choiceLayout.GameContent.ChoicesString.Add(visibleChoice);
   choiceLayout.GameContent.ChoicesString.Add(visibleChoice2);
   // Etiqueta copiada por el controlador principal (no está en freeLayouts).
   var quitPanel=new Yukar.Engine.TextPanel("Do you really want to quit the game?");
   choiceLayout.LayoutDrawer.items.Add(quitPanel);
   var specialPanel=new Yukar.Engine.TextPanel("");
   specialPanel.specialTextRenderer=new Yukar.Engine.SpecialTextRenderer();
   specialPanel.specialTextRenderer.renderContent.DrawText="Yes";
   specialPanel.specialTextRenderer.InitializeText();
   choiceLayout.LayoutDrawer.items.Add(specialPanel);
   g.mapScene.controller.message=messageLayout;g.mapScene.controller.choices=choiceLayout;
   g.mapScene.controller.layouts.Add(messageLayout);g.mapScene.controller.layouts.Add(choiceLayout);
   var dynamicMessage=new MessageEntry("The train arrives soon.");
   s.commands.Add(new Script.Command(Kind.DIALOGUE,message,actor));
   s.commands.Add(new Script.Command(Kind.CHOICES,count,choice,other));
   s.commands.Add(new Script.Command(Kind.OTHER,code));
   s.commands.Add(new Script.Command(Kind.DIALOGUE,named,actor));
   s.commands.Add(new Script.Command(Kind.TELOP,telop,index));
   s.commands.Add(new Script.Command(Kind.SPTEXT,index,sprite));
   var advancedLine=new Script.StringAttr("The next station is near the bridge.");
   // El cursor está más allá de 256; el adelanto debe leer desde el cursor real.
   for(int j=0;j<310;j++)s.commands.Add(new Script.Command(Kind.OTHER,code));
   s.commands.Add(new Script.Command(Kind.MESSAGE,advancedLine));
   g.catalog.items.Add(s);g.mapScene.exclusiveRunner=new Yukar.Engine.Runner(s,310);
   var profile=new Yukar.Common.Rom.Cast("KEEP_NAME","The librarian knows all the old stories of the town.");
   g.catalog.casts.Add(profile);
   var descPanel=new Yukar.Engine.TextPanel("");
   descPanel.specialTextRenderer=new Yukar.Engine.SpecialTextRenderer();
   var desc=descPanel.specialTextRenderer.renderContent;
   desc.DrawText="The library opens every morning and has books about the local history and the nearby mountains.";
   desc.NeedWordWrap=true;desc.DrawTextParams.Add(Tuple.Create(desc.DrawText,123));
   descPanel.specialTextRenderer.InitializeText();choiceLayout.LayoutDrawer.items.Add(descPanel);
   // Conserva las referencias no visuales incluso si el texto coincide.
   var shared=new Script.StringAttr("Shared control");
   var bulk=new Script();for(int j=0;j<12000;j++)bulk.commands.Add(new Script.Command(Kind.OTHER,code));
   bulk.commands.Add(new Script.Command(Kind.OTHER,shared));
   s.commands.Add(new Script.Command(Kind.MESSAGE,shared));
   g.catalog.items.Add(bulk);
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
     if(choiceState.selected!=1||visibleMessage.id!=77||visibleMessage.time!=0||visibleMessage.parts[visibleMessage.parts.Count-1].endTime!=20||profile.name!="KEEP_NAME"||shared.value!="Shared control"||visibleChoice.id!=77||visibleChoice2.id!=77||actor.value!="Tomoya"||code.value!="Continue"||count.value!=2||index.value!=3||cfg.name!="KEEP_BUTTON"||cfg.actionTargetVariable!="KEEP_BUTTON"||child.name!="KEEP_BINDINGS"||g.catalog.settings.glossary.unknownControl!="CONTROL_KEEP")return 2;
     if(reset&&!advanced&&advancedLine.value=="La próxima estación está cerca del puente."&&profile.description=="El bibliotecario conoce todas las historias antiguas del pueblo."&&descPanel.specialTextRenderer.cached=="La biblioteca abre cada mañana y tiene libros sobre la historia local y las montañas cercanas."&&((Tuple<string,int>)desc.DrawTextParams[0]).Item2==123&&visibleMessage.parts[0].text=="Por favor, abre la puerta."&&visibleChoice.parts[0].text=="Continuar"&&visibleChoice2.parts[0].text=="Volver"&&specialPanel.specialTextRenderer.cached=="Sí"&&quitPanel.Current()=="¿Seguro que quieres salir del juego?"&&message.value=="Por favor, abre la puerta."&&choice.value=="Continuar"&&other.value=="Volver"&&named.value==@"\NPL[Alex]Por favor, cierra la puerta."&&telop.value=="Bienvenido al pueblo."&&sprite.value=="Mapa del pueblo"&&cfg.text=="Opciones"&&child.text=="Teclado"&&panel.Current()=="Opciones"&&g.catalog.settings.glossary.askExitGame=="¿Seguro que quieres salir del juego?"&&g.catalog.settings.glossary.yes=="Sí"&&g.catalog.settings.glossary.no=="No"){
       advanced=true;messageLayout.GameContent.MessageEntry=dynamicMessage;g.taskManager.Clear();g.catalog.items.Add(future);g.mapScene.exclusiveRunner=new Yukar.Engine.Runner(future);
     }
     if(advanced&&!changed&&dynamicMessage.parts[0].text=="El tren llega pronto."&&next.value=="¿Dónde está la puerta?"&&answer.value=="Quedarse aquí"){
       changed=true;g.taskManager.Clear();var oldSettings=g.catalog.settings;g.catalog=new Yukar.Engine.LocalizedCatalog();g.catalog.settings=oldSettings;g.catalog.items.Add(third);
       g.mapScene.exclusiveRunner=new Yukar.Engine.Runner(third);
     }
     if(changed&&thirdMsg.value=="Cierra la ventana."&&thirdChoice.value=="Espera aquí"){
       if(++checks>20){if(Int32.Parse(File.ReadAllText(Path.Combine(folder,"bridge-attach")))<4)return 4;var reader=new Yukar.Engine.MessageReader();
           if(reader.ReadMessage("The bus leaves at noon.",null,400,1f,3,Guid.Empty,true)!=17||reader.LastMessage!="El autobús sale al mediodía.")return 11;
           if(reader.ReadMessage("The next ferry leaves at sunset.",null,400,1f,3,Guid.Empty,true)!=17||reader.LastMessage!="El próximo ferry sale al atardecer.")return 12;
           var labels=new[]{"Visit the museum","Visit the garden","Visit the library","Go back","Stay here"};
           var enabled=new[]{true,true,false,true,true};
           g.mapScene.controller.ShowChoices(labels,4,true,3,enabled);
           var shown=g.mapScene.controller.LastChoices;
           if(shown==null||shown.Length!=5||shown[0]!="Visitar el museo"||shown[1]!="Visitar el jardín"||shown[2]!="Visitar la biblioteca"||shown[3]!="Volver"||shown[4]!="Quedarse aquí"||labels[0]!="Visit the museum"||g.mapScene.controller.Selected!=3||!Object.ReferenceEquals(enabled,g.mapScene.controller.Enabled)||enabled[2])return 13;
           // Comprobar japonés desde memoria y ante solicitudes nuevas, sin cambiar índices.
           if(reader.ReadMessage("図書館はどこですか？",null,400,1f,3,Guid.Empty,true)!=17||reader.LastMessage!="¿Dónde está la biblioteca?")return 17;
           if(reader.ReadMessage("明日は図書館へ行きます。",null,400,1f,3,Guid.Empty,true)!=17||reader.LastMessage!="Mañana iré a la biblioteca.")return 18;
           var jaLabels=new[]{"はい","いいえ","公園へ行く"};var jaEnabled=new[]{true,false,true};
           g.mapScene.controller.ShowChoices(jaLabels,4,true,2,jaEnabled);
           var jaShown=g.mapScene.controller.LastChoices;
           if(jaShown==null||jaShown.Length!=3||jaShown[0]!="Sí"||jaShown[1]!="No"||jaShown[2]!="Ir al parque"||jaLabels[0]!="はい"||g.mapScene.controller.Selected!=2||!Object.ReferenceEquals(jaEnabled,g.mapScene.controller.Enabled)||jaEnabled[1])return 19;
           var staleChoice=new[]{"やめる","エリア[平原]へ"};
           var staleEnabled=new[]{true,false};
           g.mapScene.controller.ShowChoices(staleChoice,4,true,0,staleEnabled);
           var corrected=g.mapScene.controller.LastChoices;
           if(corrected[0]!="Cancelar"||corrected[1]!="Ir a zona [Llanura]"||staleChoice[0]!="やめる"||staleEnabled[1])return 30;
           var rr=new Yukar.Engine.ScriptRunner(third);if(!rr.Run())return 14;
           g.askExitView=new Yukar.Engine.AskExitView();g.taskManager.Clear();
           g.askExitView.Show();g.askExitView.Update();
           if(g.askExitView.label.Current()!="¿Seguro que quieres salir del juego?"||g.askExitView.special.cached!="Sí")return 15;
           var plate=new MessageEntry("Hola");
           plate.parts[0].useNamePlate=true;plate.parts[0].namePlateString="山田 太郎";plate.separateByCommands(1f,3);
           if(plate.parts[0].namePlateString!="Yamada Tarou")return 20;
           var rich=new Yukar.Engine.SpecialTextRenderer();rich.renderContent.HasVariable=true;
           rich.renderContent.DrawText="攻撃＋50　命中＋45";rich.renderContent.DrawTextParams.Add(Tuple.Create("攻撃＋50",123));rich.renderContent.DrawTextParams.Add(Tuple.Create("　命中＋45",456));
           rich.InitializeText();
           if(rich.cached!="Ataque+50 Precisión+45"||((Tuple<string,int>)rich.renderContent.DrawTextParams[0]).Item2!=123||((Tuple<string,int>)rich.renderContent.DrawTextParams[1]).Item2!=456)return 21;
           // Valores de configuración independientes de MenuItem.text.
           var cfgValue=new Yukar.Engine.TextPanel("Cámara vertical");
           cfgValue.SetText("通常");if(cfgValue.Current()!="Normal")return 22;
           cfgValue.SetText("記憶する");if(cfgValue.Current()!="Recordar")return 23;
           var direct=new Yukar.Engine.TextRenderer("速い");direct.InitializeText();if(direct.Current()!="Rápido")return 24;
           var mixed=new MessageEntry("主人公¿Qué pasa contigo?");
           mixed.separateByCommands(1f,3);
           if(mixed.parts[0].text!="Protagonista, ¿Qué pasa contigo?")return 25;
           var draw=new Yukar.Engine.TextDrawer();
           draw.DrawString("通常",19);if(draw.last!="Normal"||draw.color!=19)return 26;
           draw.DrawStringSoloColor(9,"エリア[平原]へ",20);if(draw.last!="Ir a zona [Llanura]"||draw.color!=20)return 27;
           draw.DrawString("Erosión Lv 1 夜",21);if(draw.last!="Erosión Lv 1 Noche")return 28;
           draw.DrawString(@"\v[夜]",22);if(draw.last!=@"\v[夜]")return 29;
           draw.DrawString("0回",23);if(draw.last!="0 veces"||draw.color!=23)return 31;
           draw.DrawString("１人",24);if(draw.last!="1 persona"||draw.color!=24)return 32;
           draw.DrawString("0",23);draw.DrawString("回",23);if(draw.last!=" v."||draw.color!=23)return 34;
           draw.DrawString("1",24);draw.DrawString("人",24);if(draw.last!=" pers."||draw.color!=24)return 35;
           draw.DrawString("otra etiqueta",24);draw.DrawString("回",24);if(draw.last!="回")return 36;
           var counters=new Yukar.Engine.SpecialTextRenderer();counters.renderContent.HasVariable=true;
           counters.renderContent.DrawText="0回";counters.renderContent.DrawTextParams.Add(Tuple.Create("0",123));counters.renderContent.DrawTextParams.Add(Tuple.Create("回",456));
           counters.InitializeText();
           if(counters.cached!="0 veces"||((Tuple<string,int>)counters.renderContent.DrawTextParams[1]).Item2!=456)return 37;
           bool late=false;
           for(int k=0;k<140;k++){
             draw.DrawString("調査進行度:2",25);g.taskManager.Update();
             if(draw.last=="Avance de investigación: 2"&&draw.color==25){late=true;break;}
             Thread.Sleep(20);
           }
           if(!late)return 33;
           draw.DrawString("調査進行度:3",25);if(draw.last!="Avance de investigación: 3")return 38;
           string longJA="明日は図書館で町の歴史を調べてから友達に会いに行きます。";
           reader.ReadMessage(longJA,null,400,1f,3,Guid.Empty,true);
           if(reader.LastMessage=="Hola.")return 39;
           if(reader.LastMessage!="Mañana investigaré la historia del pueblo en la biblioteca y después iré a ver a mis amigos.")return 40;
           draw.DrawString("調査進行度",25);if(draw.last!="Avance de investigación")return 41;
           draw.DrawString("探索進行度:2",25);if(draw.last!="Avance de exploración: 2")return 42;
           string hooks=File.ReadAllText(Path.Combine(folder,"bridge-hooks"));
           if(!hooks.Contains("OK:MENSAJE,OPCIONES,EVENTO,ETIQUETA,ESPECIAL,CONFIG,ENTRADA,PLACA,SALIDA,MODAL,DRAW0,DRAW1;FALLO:")||hooks.Split(new[]{";FALLO:"},StringSplitOptions.None)[1]!="")return 16;
           File.WriteAllText(Path.Combine(folder,"result"),"BAKIN_PRE_RENDER_EN_JA_MEMORIA_OPCIONES_Y_MODAL_SIN_TAREAS_OK");return 0;}
     }
     Thread.Sleep(15);
   }
   return 3;
  }
 }
}
