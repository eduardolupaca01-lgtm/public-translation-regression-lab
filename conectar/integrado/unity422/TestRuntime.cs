// Runs in a separate project without game binaries. The actual package
// compiles against the two Harmony versions already present in R20.
using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.IO;
using System.Text;
using UnityRA.R18;
namespace HarmonyLib {
 public class HarmonyMethod{public HarmonyMethod(MethodInfo m){}}
 public class Harmony{public Harmony(string n){} public void Patch(MethodInfo m,HarmonyMethod a,HarmonyMethod b,object c,HarmonyMethod d,object e){}}
}
partial class TestRuntime {
 static void Check(bool ok,string what){if(!ok)throw new Exception(what);}
 static Type T=typeof(Specialized);
 static BindingFlags B=BindingFlags.Static|BindingFlags.NonPublic;
 static void Put(string n,object value){T.GetField(n,B).SetValue(null,value);}
 static object Call(string n,params object[] args){return T.GetMethod(n,B).Invoke(null,args);}
 public class Job {public string Resource,Context,Text,Locale,ResourceSha;}
 public class Answer {public string State="ready",Text;}
 class Worker {
  public string Revision=>new string('a',64);
  public bool Connected=>true;public int PendingRuntimeCount{get;set;}
  public Dictionary<string,Job> requests=new Dictionary<string,Job>();
  public Dictionary<string,string> answers=new Dictionary<string,string>();
  public List<string> promoted=new List<string>();
  public bool Prepare(string r,string c,string text,string l){requests[text]=new Job{Resource=r,Context=c,Text=text,Locale=l,ResourceSha=Revision};return true;}
  public Job ResolvePrepared(string locale,string text){return new Job{Resource="other",Text=text};}
  bool Exact(Job j){return requests.TryGetValue(j.Text,out var q)&&q.Context==j.Context&&q.Locale==j.Locale&&q.Resource==j.Resource&&q.ResourceSha==j.ResourceSha;}
  public bool Enqueue(Job j){if(!Exact(j))throw new Exception("wrong identity");promoted.Add(j.Text);return true;}
  public Answer Read(Job j){return Exact(j)&&answers.TryGetValue(j.Text,out var a)?new Answer{Text=a}:null;}
 }
 class NativeRow{
  public List<int> Codes,Vcolor=new List<int>();public List<float> Pos=new List<float>();
  public NativeRow(string s,int x){Codes=s.Select(c=>(int)c).ToList();Codes.Add(0);
   for(int i=0;i<s.Length;i++){Pos.AddRange(new float[]{x+i,10,x+i+1,8});Vcolor.AddRange(new[]{1,2});}}
 }
 class Msg{public List<NativeRow> Texts=new List<NativeRow>();}
 class Glyph{public int Code;public List<float> Pos;}
 class Spr{public List<int> Codes=new List<int>();public List<Glyph> Texts=new List<Glyph>();}
 class Frame{public List<Spr> Spritetexts=new List<Spr>();}
 class Panel{
  public string SourceText{get;set;}public string text{get;set;}
  public int calls;public int CurrentPoint{get;set;}public float FeedCount{get;set;}=.1f;public float Count{get;set;}=4;public bool IsComplete()=>CurrentPoint>=SourceText.Length;
  public void SetText(string s){calls++;SourceText=s;}public void Complete(){calls++;text=SourceText;}
 }
 static void W(Stream s,int x){s.Write(BitConverter.GetBytes(x));}
 static byte[] Rsct(string line){
  using var m=new MemoryStream();m.Write(Encoding.ASCII.GetBytes("RSCT"));W(m,0);W(m,1);W(m,20);W(m,28);W(m,54321);W(m,28);
  var data=Encoding.Unicode.GetBytes(line+"\0");W(m,data.Length);m.Write(data);return m.ToArray();
 }
 static byte[] Spc(byte[] data){
  using var m=new MemoryStream();var h=new byte[80];Encoding.ASCII.GetBytes("CPS.").CopyTo(h,0);h[40]=1;m.Write(h);
  var name=Encoding.UTF8.GetBytes("demo.rsct");var e=new byte[32];e[0]=2;e[12]=(byte)name.Length;
  var v=new List<byte>();for(int i=0;i<data.Length;i+=8){v.Add(255);v.AddRange(data.Skip(i).Take(8));}
  BitConverter.GetBytes(v.Count).CopyTo(e,4);BitConverter.GetBytes(data.Length).CopyTo(e,8);m.Write(e);m.Write(name);m.WriteByte(0);while(m.Length%16!=0)m.WriteByte(0);
  m.Write(v.ToArray());while(m.Length%16!=0)m.WriteByte(0);return m.ToArray();
 }
 public static void Run(){
  var bridge=new Worker();Put("bridge",bridge);Put("started",true);Put("mode","DANGANRONPA");
  foreach(var x in new[]{"Prepare","Read","ResolvePrepared","Enqueue"})Put(x=="ResolvePrepared"?"resolve":x.ToLowerInvariant(),typeof(Worker).GetMethod(x));
  SetupFaces();string a="Open the gate?",z="¿Abro la puerta?";
  var a1=Rsct(a);var pack=Spc(a1);
  Check(Formats.VisitRsctPack(pack,(n,rows)=>Call("Record",(object)rows))==1,"rsct packed");
  a1[24]=1;bool refused=false;try{Formats.ReadRsct(a1);}catch(InvalidDataException){refused=true;}Check(refused,"bad offset");
  Check(TextPolicy.TryMarkup("<CLT=12>Example<CLT=1>",out _),"numeric tags");
  Call("Pump");Check(bridge.requests.ContainsKey(a),"background");
  bridge.PendingRuntimeCount=999;
  var msg=new Msg();int x1=0;foreach(char c in a)msg.Texts.Add(new NativeRow(c.ToString(),x1++));
  object state=null;Specialized.NativeRenderPrefix(msg,ref state);Specialized.NativeRenderFinal(state,null);
  Call("Pump");Check(bridge.promoted.Contains(a),"already submitted must be promoted");
  bridge.answers[a]=z;
  var before=msg.Texts[0].Codes;
  Specialized.NativeRenderPrefix(msg,ref state);
  var first=msg.Texts[0];Check(string.Concat(first.Codes.Select(c=>(char)c))==z.Replace(" ","")&&first.Pos.Count==4*z.Replace(" ","").Length&&first.Vcolor.Count==2*z.Replace(" ","").Length,"split glyphs");
  var problem=new Exception();Check(Specialized.NativeRenderFinal(state,problem)==problem&&first.Codes==before,"restore references");
  var s=new Spr();for(int i=0;i<a.Length;i++)s.Texts.Add(new Glyph{Code=a[i],Pos=new List<float>{i,1,i+1,1,i+1,0,i,0}});
  var frame=new Frame();frame.Spritetexts.Add(s);var old=s.Texts;
  Specialized.SpriteRenderPrefix(frame,ref state);Check(string.Concat(s.Texts.Select(g=>(char)g.Code))==z,"sprite codes");
  Specialized.NativeRenderFinal(state,null);Check(old==s.Texts&&s.Texts[0].Code==a[0],"sprite restore");
  Console.WriteLine("R21_RSCT_PRIORITY_NATIVE_SPRITE_OK");
  TestAdaptive(bridge);
  Put("mode","OVERLORD");
  var cut=(System.Collections.Concurrent.ConcurrentDictionary<string,string>)T.GetField("cutSources",B).GetValue(null);
  string source="The path is\nstill clear.",key=TextPolicy.Flat(source);
  cut[key]=key;
  var label=new Panel{SourceText=source,text=source,CurrentPoint=source.Length};
  Specialized.DisplayPost(label);Call("Pump");
  bridge.answers[key]="El camino sigue despejado.";
  Specialized.DisplayPost(label);
  Check(label.calls==0&&TextPolicy.Flat(label.text)==bridge.answers[key]&&label.SourceText==source&&label.IsComplete(),"late display only");
  label.CurrentPoint=5;label.text=source.Substring(0,5);Specialized.DisplayPost(label);
  Check(label.text.StartsWith("El")&&!label.IsComplete()&&label.CurrentPoint==5&&label.FeedCount==.1f&&label.Count==4,"preserve native clock");
  Specialized.ClockPrefix(label);
  Check(label.Count==4&&label.FeedCount==.1f&&label.CurrentPoint==5,"normal timer untouched");
  foreach(float rate in new[]{0f,-1f,.0001f,.001f,.003f,.1f,float.NaN,float.PositiveInfinity}){
   label.FeedCount=rate;label.Count=99999f;label.CurrentPoint=1;
   Specialized.ClockPrefix(label);
   float ticks=label.Count+1f/60f;int iteration=0;
   while(ticks>=label.FeedCount&&iteration<4096){ticks-=label.FeedCount;iteration++;}
   Check(iteration>=source.Length-1&&iteration<4096&&label.CurrentPoint==1&&label.SourceText==source&&label.calls==0,"finish progress guard");
  }
  Console.WriteLine("R21_FINISH_SENTINEL_AND_NON_PROGRESS_GUARD_OK");
  var second="Check the map.";cut[second]=second;label.SourceText=second;label.CurrentPoint=second.Length;label.text=second;
  Specialized.DisplayPost(label);Call("Pump");
  label.SourceText="Different scene.";label.text=label.SourceText;bridge.answers[second]="Consulta el mapa.";
  Specialized.DisplayPost(label);Check(label.calls==0&&label.text=="Different scene.","stale bubble");
  Put("en",new Dictionary<string,string>{{"CUTSCENE/A",source}});
  string native=source;Specialized.LocalizePost("CUTSCENE/A",ref native);
  Check(native==source,"native string changed");
  for(int i=0;i<120;i++){
   var text="Scene number "+i+" opens.";
   cut[text]=text;
   label.SourceText=text;label.text=text;label.CurrentPoint=0;
   Specialized.DisplayPost(label);Call("Pump");bridge.answers[text]="La escena número "+i+" empieza ahora.";
   for(int n=1;n<=text.Length;n++){
    label.CurrentPoint=n;label.text=text.Substring(0,n);Specialized.DisplayPost(label);
    Check(label.CurrentPoint==n&&label.SourceText==text&&label.calls==0&&label.IsComplete()==(n==text.Length),"scene cursor");
   }
   Check(label.text==bridge.answers[text],"scene application");
  }
  Console.WriteLine("R21_120_SCENES_LATE_RESPONSE_CURSOR_AND_STALE_REPLY_OK");
 }
}

