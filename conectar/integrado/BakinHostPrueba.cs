// Datos y escenas ficticias para probar el mecanismo CLR de arranque y el catálogo vivo.
using System;
using System.IO;
using System.Diagnostics;
using System.Threading;
using System.Collections.Generic;
using Script=Yukar.Common.Rom.Script;
using Kind=Yukar.Common.Rom.Script.Command.FuncType;
namespace Yukar.Engine {
 public sealed class TaskManager {
  public object taskListLock=new object();
  List<Func<bool>> tasks=new List<Func<bool>>();
  public void Add(Func<bool> f){tasks.Add(f);}
  public void Update(){lock(taskListLock){foreach(var task in tasks.ToArray())if(!task())tasks.Remove(task);}}
 }
 public sealed class Runner {object script; public Runner(Script s){script=s;} }
 public sealed class Map {public Runner exclusiveRunner;}
 public sealed class GameMain {
   public static GameMain instance{get;set;}
   public TestCatalog catalog=new TestCatalog();
   public TaskManager taskManager=new TaskManager();
   public Map mapScene=new Map();
   public void pushTask(string name,Func<bool> task){taskManager.Add(task);}
 }
}
namespace PruebaHost {
 public static class Lanzador {
  public static int Main(){
   // Misma relación lanzador -> reproductor; no variables APPDOMAIN_MANAGER ni IA_BAKIN_SESSION.
   Environment.SetEnvironmentVariable("APPDOMAIN_MANAGER_ASM",null);
   Environment.SetEnvironmentVariable("APPDOMAIN_MANAGER_TYPE",null);
   Environment.SetEnvironmentVariable("IA_BAKIN_SESSION",null);
   var p=Process.Start(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"data","bakinplayer.exe"),"/Dic");
   p.WaitForExit();return p.ExitCode;
  }
 }
 public static class Inicio {
  public static int Main(){
   string folder=File.ReadAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,".ia-bakin-session-v4"));
   var dm=AppDomain.CurrentDomain.DomainManager;File.WriteAllText(Path.Combine(folder,"host-start"),(dm==null?"no manager":dm.GetType().FullName)+" | "+AppDomain.CurrentDomain.FriendlyName);
   var g=new Yukar.Engine.GameMain();Yukar.Engine.GameMain.instance=g;
   var s=new Script();var message=new Script.StringAttr("Please open the door.");
   var choice=new Script.StringAttr("Continue");var other=new Script.StringAttr("Go back");
   var actor=new Script.StringAttr("Tomoya");var code=new Script.StringAttr("Continue");
   var count=new Script.IntAttr{value=2};
   s.commands.Add(new Script.Command(Kind.DIALOGUE,message,actor));
   s.commands.Add(new Script.Command(Kind.CHOICES,count,choice,other));
   s.commands.Add(new Script.Command(Kind.OTHER,code));
   g.catalog.items.Add(s);g.mapScene.exclusiveRunner=new Yukar.Engine.Runner(s);
   var future=new Script();var next=new Script.StringAttr("Where is the door?");var answer=new Script.StringAttr("Stay here");
   future.commands.Add(new Script.Command(Kind.MESSAGE,next));
   future.commands.Add(new Script.Command(Kind.CHOICES,new Script.IntAttr{value=1},answer));
   bool advanced=false;int checks=0;
   for(int i=0;i<3500;i++){
     g.taskManager.Update();
     if(actor.value!="Tomoya"||code.value!="Continue"||count.value!=2)return 2;
     if(!advanced&&message.value=="Por favor, abre la puerta."&&choice.value=="Continuar"&&other.value=="Volver"){
       advanced=true;g.catalog.items.Add(future);g.mapScene.exclusiveRunner=new Yukar.Engine.Runner(future);
     }
     if(advanced&&next.value=="¿Dónde está la puerta?"&&answer.value=="Quedarse aquí"){
       if(++checks>20){File.WriteAllText(Path.Combine(folder,"result"),"CATALOGO_VIVO_SEGUNDA_ESCENA_OPCIONES_OK");return 0;}
     }
     Thread.Sleep(15);
   }
   return 3;
  }
 }
}
