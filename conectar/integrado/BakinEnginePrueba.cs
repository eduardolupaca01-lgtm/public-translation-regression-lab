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
 public sealed class TextRenderer {string text;public TextRenderer(string s){text=s;}public string Current(){return text;}public void Replace(string s){text=s;}}
 public sealed class TextPanel {TextRenderer textRenderer;public TextPanel(string s){textRenderer=new TextRenderer(s);}public void SetText(string s){textRenderer.Replace(s);}public string Current(){return textRenderer.Current();}}
 public sealed class LayoutDrawer {public List<object> items=new List<object>();public List<object> GetRenderObjects(){return items;}}
 public sealed class LayoutManager {public LayoutDrawer LayoutDrawer{get;set;}public LayoutManager NextlayoutManager{get;set;}public LayoutManager(){LayoutDrawer=new LayoutDrawer();}}
 public sealed class GameMain {
   public static GameMain instance{get;set;}
   public Yukar.Common.Catalog catalog;
   public TaskManager taskManager=new TaskManager();
   public Map mapScene=new Map();
   public List<LayoutManager> freeLayouts=new List<LayoutManager>();
   public void pushTask(string name,Func<bool> task){taskManager.Add(task);}
 }
}
