// Contrato neutral de actualización, distribuido en una segunda biblioteca.
using System;
using System.Collections.Generic;
using Script=Yukar.Common.Rom.Script;
namespace Yukar.Engine {
 public sealed class TaskManager {
  public object taskListLock=new object();
  List<Func<bool>> tasks=new List<Func<bool>>();
  public void Add(Func<bool> f){if(tasks.Contains(f))throw new InvalidOperationException("Tarea duplicada");tasks.Add(f);}
  public bool HasTask(Func<bool> f){lock(taskListLock){return tasks.Contains(f);}}
  public void Clear(){lock(taskListLock){tasks.Clear();}}
  public void Update(){lock(taskListLock){foreach(var task in tasks.ToArray())if(!task())tasks.Remove(task);}}
 }
 public sealed class Runner {object script; public Runner(Script s){script=s;} }
 public sealed class Map {public Runner exclusiveRunner;}
 public sealed class GameMain {
   public static GameMain instance{get;set;}
   public Yukar.Common.Catalog catalog;
   public TaskManager taskManager=new TaskManager();
   public Map mapScene=new Map();
   public void pushTask(string name,Func<bool> task){taskManager.Add(task);}
 }
}
