using System;
using System.Collections;
using System.Collections.Generic;
using System.Collections.Concurrent;
using System.Reflection;
using System.Threading;
using System.Linq;
using System.Diagnostics;
using System.Text.RegularExpressions;
namespace UnityRA.R18 {
public static partial class Specialized {
 static readonly ConcurrentDictionary<string,object> jobs=new ConcurrentDictionary<string,object>();
 static readonly ConcurrentDictionary<string,byte> promoted=new ConcurrentDictionary<string,byte>();
 static readonly ConcurrentQueue<string> near=new ConcurrentQueue<string>();
 static readonly ConcurrentDictionary<string,byte> hinted=new ConcurrentDictionary<string,byte>();
 static readonly ConcurrentDictionary<string,string> known=new ConcurrentDictionary<string,string>(StringComparer.Ordinal);
 static readonly ConcurrentDictionary<string,string> compact=new ConcurrentDictionary<string,string>(StringComparer.Ordinal);
 static readonly ConcurrentDictionary<string,Tuple<string[],int>> following=new ConcurrentDictionary<string,Tuple<string[],int>>();
 static int rsctCount,rsctFiles,bubbleWrites,rowWrites,spriteWrites,promotions,verified,unreadableRows,letters,grouped;
 static int depth;static volatile bool quickStarted;
 static void Queue(string source,bool priority=false){
  if(TextPolicy.TryMarkup(source,out var parts)){foreach(var part in parts)if(!part.StartsWith("<",StringComparison.Ordinal))Queue(part,priority);return;}
  string s=TextPolicy.Flat(source);if(!Valid(s)||rendered.ContainsKey(s)||disposed||terminal.ContainsKey(s)||done.ContainsKey(s))return;
  if(!priority&&queued.Count>=63500&&!queued.ContainsKey(s))return;
  bool fresh=queued.TryAdd(s,0);
  if(priority){if(!promoted.ContainsKey(s)&&priorityQueued.TryAdd(s,0))urgent.Enqueue(s);}
  else if(fresh)pending.Enqueue(s);
 }
 static string Clean(string s){return string.IsNullOrEmpty(s)?s:TextPolicy.Flat(Regex.Replace(s,@"<CLT=[a-zA-Z0-9.]+>",""));}
 static string Tight(string s){return s.Replace(" ","");}
 static void Record(string[] rows){
  for(int i=0;i<rows.Length&&!disposed;i++){
   string s=Clean(rows[i]);if(!Valid(s))continue;
   known.TryAdd(s,s);
   string key=Tight(s);if(key.Length>=5&&compact.TryGetValue(key,out string other)&&other!=s)compact[key]="";
   else if(key.Length>=5)compact.TryAdd(key,s);
   following.TryAdd(s,Tuple.Create(rows,i));
   Queue(s);
   if(s!=TextPolicy.Flat(rows[i]))Queue(rows[i]);
  }
 }
 static string Canonical(string s){
  if(string.IsNullOrEmpty(s))return s;
  if(known.TryGetValue(s,out var v))return v;
  if(compact.TryGetValue(Tight(s),out var full)&&full.Length!=0)return full;
  return s;
 }
 static void Ahead(string s){
  if(!following.TryGetValue(s,out var scene)||!hinted.TryAdd(s,0))return;
  for(int j=scene.Item2+1;j<Math.Min(scene.Item1.Length,scene.Item2+9);j++){
   string a=Clean(scene.Item1[j]);if(Valid(a)&&!submitted.ContainsKey(a)&&near.Count<64)near.Enqueue(a);
  }
 }
 // Same identity as LocalBridge.Prepare. ResolvePrepared can select a different
 // resource holding identical text. Always read the exact job we scheduled.
 static object Exact(string s){
  if(jobs.TryGetValue(s,out object unit))return unit;
  var type=resolve.ReturnType;unit=Activator.CreateInstance(type,true);
  type.GetField("Resource",All).SetValue(unit,"specialized/"+mode.ToLowerInvariant());
  type.GetField("Context",All).SetValue(unit,Context(s));type.GetField("Text",All).SetValue(unit,s);
  type.GetField("Locale",All).SetValue(unit,Lang(s));type.GetField("ResourceSha",All).SetValue(unit,Prop(bridge,"Revision"));
  return jobs.GetOrAdd(s,unit);
 }
 static void Pump(){
  var sw=Stopwatch.StartNew();int free=Math.Max(0,36-Num("PendingRuntimeCount"));
  for(int i=0;i<8&&sw.ElapsedMilliseconds<5;i++){
   bool visible=urgent.TryDequeue(out var s);
   if(visible)priorityQueued.TryRemove(s,out _);
   else if(creatingNative||free<=0||(!near.TryDequeue(out s)&&!pending.TryDequeue(out s)))break;
   if(done.ContainsKey(s)||terminal.ContainsKey(s)||(!visible&&submitted.ContainsKey(s)))continue;
   try{
    if(!submitted.ContainsKey(s)){
     bool ok=(bool)prepare.Invoke(bridge,new object[]{"specialized/"+mode.ToLowerInvariant(),Context(s),s,Lang(s)});
     if(!ok){
      if(!(Prop(bridge,"Connected") is bool active&&active)||string.IsNullOrEmpty(Prop(bridge,"Revision") as string)){
       if(visible)Queue(s,true);else pending.Enqueue(s);break;
      }
      if(terminal.TryAdd(s,0))refused++;continue;
     }
     submitted.TryAdd(s,0);accepted++;free--;
    }
    if(visible&&(bool)enqueue.Invoke(bridge,new[]{Exact(s)})){promoted.TryAdd(s,0);promotions++;}
   }catch(Exception e){if(++errors<5)Report("Cola "+e.GetType().Name);if(visible)Queue(s,true);else pending.Enqueue(s);break;}
  }
 }
 static string Ready(string s){
  if(!Valid(s)||bridge==null||rendered.ContainsKey(s))return null;
  if(done.TryGetValue(s,out string cached))return cached;if(terminal.ContainsKey(s))return null;
  try{
   object ans=null;
   if(submitted.ContainsKey(s))ans=read.Invoke(bridge,new[]{Exact(s)});
   bool exact=ans!=null;
   if(ans==null){
    var u=resolve.Invoke(bridge,new object[]{Lang(s),s});
    if(u!=null)ans=read.Invoke(bridge,new[]{u});
   }
   if(ans==null)return null;
   var t=ans.GetType();string state=t.GetField("State",All)?.GetValue(ans) as string;
   string text=TextPolicy.Flat(t.GetField("Text",All)?.GetValue(ans) as string);
   if(state=="ready"&&Valid(text)&&text!=s){done.TryAdd(s,text);rendered.TryAdd(text,0);return text;}
   if(exact&&(state=="rejected"||state=="failed"||state=="ready")&&terminal.TryAdd(s,0))rejected++;
  }catch(Exception e){if(++errors<5)Report("Leer "+e.GetType().Name);}
  return null;
 }
 static void PriorityCatalog(){
  try{
   var path=DataPath("StreamingAssets/Initialpack/common-data.tp");
   Formats.ReadTP(path,(name,buf)=>{
    rsctCount=Formats.VisitRsctPack(buf,(table,rows)=>{rsctFiles++;Record(rows);});
    Report("RSCT tablas="+rsctFiles+" filas="+rsctCount);
   },n=>n.EndsWith("/rsc_text_package_US.spc",StringComparison.OrdinalIgnoreCase));
  }catch(Exception e){errors++;Report("RSCT "+e.GetType().Name);}
 }
 sealed class Bubble {public object Target;public string Source;public long At;public bool Standard;}
 static readonly List<Bubble> bubbles=new List<Bubble>();static bool refreshing;
 static Type manager;
 static string Gen(string source){
  if(string.IsNullOrEmpty(source))return source;
  if(en!=null&&en.ContainsKey(source))return Localized(source,source,true);
  return Translate(source);
 }
 static object KeyOf(object target){return Prop(target,"Pointer")??target;}
 static void Track(object target,string source,bool standard){
  if(target==null||string.IsNullOrEmpty(source))return;
  var key=KeyOf(target);
  for(int i=bubbles.Count-1;i>=0;i--){
   if(!Equals(KeyOf(bubbles[i].Target),key))continue;
   if(bubbles[i].Source==source){bubbles[i].At=clock.ElapsedMilliseconds;return;}
   bubbles.RemoveAt(i);
  }
  if(bubbles.Count>=32)bubbles.RemoveAt(0);
  bubbles.Add(new Bubble{Target=target,Source=source,Standard=standard,At=clock.ElapsedMilliseconds});
 }
 public static void ManagerPrefix(ref string __2){try{if(started&&!refreshing)__2=Gen(__2);}catch{errors++;}}
 public static void MessagePrefix(ref string __0){try{if(started&&!refreshing)__0=Gen(__0);}catch{errors++;}}
 public static void RenderPrefix(object __instance,ref string __0){
  try{if(!started||refreshing||string.IsNullOrEmpty(__0))return;
   string original=__0;__0=Gen(original);if(__0==original&&!rendered.ContainsKey(TextPolicy.Flat(original)))Track(__instance,original,false);
  }catch{errors++;}
 }
 public static void UiPrefix(object __instance,ref string __0){
  if(!started||refreshing||depth!=0||string.IsNullOrEmpty(__0))return;
  try{depth++;string s=Canonical(Clean(__0));if(!known.ContainsKey(s))return;
   var value=Translate(__0);if(value!=__0){__0=value;verified++;}else Track(__instance,__0,true);
  }catch{errors++;}finally{depth--;}
 }
 static void PatchUi(string asm,string type){
  var a=AppDomain.CurrentDomain.GetAssemblies().FirstOrDefault(v=>v.GetName().Name==asm);
  Patch(Method(a?.GetType(type,false),"set_text",typeof(void),typeof(string)),"UiPrefix",null);
 }
 static bool Active(object target){
  if(target==null)return false;
  var a=Prop(target,"isActiveAndEnabled");if(a is bool on)return on;
  var go=Prop(target,"gameObject");return !(Prop(go,"activeInHierarchy") is bool live)||live;
 }
 static void Poll(){
  var cut=manager?.GetProperty("Current",All)?.GetValue(null,null);
  var arr=Prop(cut,"Fukidasi");if(arr==null)return;
  var item=arr.GetType().GetProperties(All).FirstOrDefault(p=>p.Name=="Item"&&p.GetIndexParameters().Length==1);
  if(item==null)return;
  int count=Math.Min(24,Convert.ToInt32(Prop(arr,"Length")??Prop(arr,"Count")??0));
  for(int i=0;i<count;i++){
   var popup=item.GetValue(arr,new[]{Convert.ChangeType(i,item.GetIndexParameters()[0].ParameterType)});
   var t=Prop(popup,"Message");if(!Active(t))continue;
   var source=Prop(t,"SourceText") as string;
   if(string.IsNullOrWhiteSpace(source))source=Prop(t,"text") as string;
   if(!string.IsNullOrWhiteSpace(source)&&!rendered.ContainsKey(TextPolicy.Flat(source)))Track(t,source,false);
  }
 }
 static void RefreshBubbles(){
  if(mode=="OVERLORD")try{Poll();}catch(Exception e){if(++errors<4)Report("Escena "+e.GetType().Name);}
  for(int i=bubbles.Count-1;i>=0;i--){
   try{
    var b=bubbles[i];object t=b.Target;
    if(clock.ElapsedMilliseconds-b.At>45000||!Active(t)){bubbles.RemoveAt(i);continue;}
    var label=Prop(t,"text") as string;
    string src=b.Standard?label:Prop(t,"SourceText") as string;
    if(string.IsNullOrEmpty(src))src=label;
    if(string.IsNullOrEmpty(src))continue;
    if(Clean(src)!=Clean(b.Source)){
     if(!b.Standard&&Clean(b.Source).StartsWith(Clean(src),StringComparison.Ordinal))continue;
     bubbles.RemoveAt(i);continue;
    }
    var output=Gen(b.Source);if(output==b.Source)continue;
    var type=t.GetType();bool ok=false;refreshing=true;
    try{
     if(!b.Standard){
      var set=Method(type,"SetText",typeof(void),typeof(string));
      if(set!=null){
       bool complete=Method(type,"IsComplete",typeof(bool))?.Invoke(t,null) is bool finished&&finished;
       set.Invoke(t,new object[]{output});
       if(complete)Method(type,"Complete",typeof(void))?.Invoke(t,null);
       ok=Clean(Prop(t,"SourceText") as string)==Clean(output)||Clean(Prop(t,"text") as string)==Clean(output);
      }
     }
     if(!ok&&Clean(Prop(t,"text") as string)==Clean(b.Source)){
      var field=type.GetProperty("text",All);
      if(field!=null&&field.CanWrite){field.SetValue(t,output,null);ok=Clean(Prop(t,"text") as string)==Clean(output);}
     }
    }finally{refreshing=false;}
    if(ok){bubbleWrites++;late++;verified++;}else{errors++;if(errors<4)Report("Cuadro sin confirmar");}
    bubbles.RemoveAt(i);
   }catch(Exception e){bubbles.RemoveAt(i);if(++errors<4)Report("Cuadro "+e.GetType().Name);}
  }
 }
 static void PatchOverlord(){
  manager=Find("CutSceneManager");
  var cm=manager?.GetMethods(All).FirstOrDefault(m=>m.Name=="SetFukidasi"&&m.GetParameters().Length==9&&m.GetParameters()[2].ParameterType==typeof(string));
  var fm=Find("Fukidasi")?.GetMethods(All).FirstOrDefault(m=>m.Name=="SetMessage"&&m.GetParameters().Length==8&&m.GetParameters()[0].ParameterType==typeof(string));
  Patch(cm,"ManagerPrefix",null);Patch(fm,"MessagePrefix",null);
 }
}
}
