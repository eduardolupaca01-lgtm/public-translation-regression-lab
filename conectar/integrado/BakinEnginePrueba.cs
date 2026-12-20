// Contrato neutral de actualización, distribuido en una segunda biblioteca.
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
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
 public sealed class ScriptRunner {object script;public int cur;public ScriptRunner(Script s){script=s;}[MethodImpl(MethodImplOptions.NoInlining)] public bool Run(){return script!=null;}}
 public sealed class Runner {object script; public int cur;public Runner(Script s,int start=0){script=s;cur=start;} }
 public sealed class Map {public Runner exclusiveRunner;public LayoutMenuController controller=new LayoutMenuController();public LayoutMenuController GetMenuController(){return controller;}}
 public sealed class TextDrawer {public string last;public int color; [MethodImpl(MethodImplOptions.NoInlining)] public void DrawString(string text,int color){last=text;this.color=color;} [MethodImpl(MethodImplOptions.NoInlining)] public void DrawStringSoloColor(int font,string text,int color){last=text;this.color=color;}}
 public sealed class TextRenderer {string text;public TextRenderer(string s){text=s;}public string Current(){return text;}public void Replace(string s){text=s;InitializeText();}[MethodImpl(MethodImplOptions.NoInlining)] public void InitializeText(){}}
 public sealed class VisualSize {public float X=60;}
 public sealed class VisualMenu {public VisualSize size=new VisualSize();public string text="";}
 public sealed class TextPanel {TextRenderer textRenderer;public SpecialTextRenderer specialTextRenderer;public VisualMenu MenuItem{get;set;} public TextPanel(string s){textRenderer=new TextRenderer(s);MenuItem=new VisualMenu{text=s};}[MethodImpl(MethodImplOptions.NoInlining)] public void SetText(string s){textRenderer.Replace(s);}public string Current(){return textRenderer.Current();}public object GetTextDrawer(){return this;}public Tuple<bool,float> GetTextScale(){return Tuple.Create(true,1f);} }
 public sealed class GameContentCreator {public sealed class RenderContent {public string DrawText;public bool HasVariable,HasNamePlate,NeedWordWrap;public List<object> DrawTextParams=new List<object>();public MessageReader.MessageEntry MessageEntry;}}
 public sealed class SpecialTextRenderer {public GameContentCreator.RenderContent renderContent=new GameContentCreator.RenderContent();public string cached;[MethodImpl(MethodImplOptions.NoInlining)] public void InitializeText(){cached=renderContent.DrawText;}}
 public sealed class LayoutDrawer {public List<object> items=new List<object>();public Func<int> maxLineNum=()=>3;public List<object> GetRenderObjects(){return items;}public object GetTextDrawerObject(int index,int usage,object child){return items.Count==0?null:items[0];}}
 public sealed class LayoutStateMessage {public int renderObjectIndex=0;}
 public sealed class LayoutStateChoices {public int renderObjectIndex=0;public int selected=1;}
 public sealed class LayoutMenuController {
  public List<LayoutManager> layouts=new List<LayoutManager>();public LayoutManager message,choices;
  public string[] LastChoices;public int Selected;public bool[] Enabled;
  [MethodImpl(MethodImplOptions.NoInlining)] public void ShowChoices(string[] strs,int winAlign,bool cancellable,int initialSelectIndex,bool[] enableState){LastChoices=strs;Selected=initialSelectIndex;Enabled=enableState;}
 }
 public sealed class LayoutManager {public LayoutDrawer LayoutDrawer{get;set;}public LayoutManager NextlayoutManager{get;set;} public object LayoutState{get;set;} public AbstractRenderObject.GameContent GameContent{get;set;} public bool IsVisibleLayout(){return true;} public LayoutManager(){LayoutDrawer=new LayoutDrawer();GameContent=new AbstractRenderObject.GameContent();}}
 public sealed class MessageReader {
  public string LastMessage;
  [MethodImpl(MethodImplOptions.NoInlining)] public int ReadMessage(string messageString,object drawer,int width,float scale,int maxLineNum,Guid sender,bool wordWrap){LastMessage=messageString;return 17;}
  public static List<string> SplitStringInnerWidth(string text,int width,object drawer,float scale,object font){var a=new List<string>();while(text.Length>width){int sep=text.LastIndexOf(' ',width);if(sep<=0)sep=width;a.Add(text.Substring(0,sep));text=text.Substring(sep).TrimStart();}a.Add(text);return a;}
  public sealed class MessageEntry {
   public sealed class MessageParts {public string text,command,ruby,namePlateString;public float endTime=1,speed=1;public int line=0,size=10;public bool isIcon,wait,useNamePlate;}
   public int id=77;public string text;public float time=10;public object defaultFont=new object();public List<MessageParts> parts=new List<MessageParts>();
   public MessageEntry(string t){text=t;parts.Add(new MessageParts{text=t});}
   [MethodImpl(MethodImplOptions.NoInlining)] public void separateByCommands(float speed,int color){parts[0].text=text;}
  }
 }
 public class AbstractRenderObject {
  public sealed class GameContent {public MessageReader.MessageEntry MessageEntry{get;set;} public List<MessageReader.MessageEntry> ChoicesString{get;set;} public GameContent(){ChoicesString=new List<MessageReader.MessageEntry>();}}
 }

 public sealed class AskExitView {
  public LayoutManager layoutManager=new LayoutManager();
  public TextPanel label=new TextPanel("Do you really want to quit the game?");
  public SpecialTextRenderer special=new SpecialTextRenderer();
  public AskExitView(){layoutManager.LayoutDrawer.items.Add(label);special.renderContent.DrawText="Yes";}
  [MethodImpl(MethodImplOptions.NoInlining)] public void Show(){label.SetText("Do you really want to quit the game?");special.InitializeText();}
  [MethodImpl(MethodImplOptions.NoInlining)] public void Update(){special.InitializeText();}
 }
 public sealed class GameMain {
   public static GameMain instance{get;set;}
   public Yukar.Common.Catalog catalog;
   public TaskManager taskManager=new TaskManager();
   public Map mapScene=new Map();public AskExitView askExitView;
   public List<LayoutManager> freeLayouts=new List<LayoutManager>();
   public void pushTask(string name,Func<bool> task){taskManager.Add(task);}
 }
}
