using System;
using System.Collections;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading;
using HarmonyLib;

namespace UnityRA.R18 { // Assembly-name ABI retained for authenticated R18 core.
public static class Specialized {
 const BindingFlags All=BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance|BindingFlags.Static;
 static object bridge; static MethodInfo prepare,resolve,read,enqueue; static Harmony harmony;
 static string mode="",root=""; static bool started,disposed,scannerStarted;
 static int hooks,seen,applied,errors,resources,skipped,accepted,refused,rejected,visibleMissing,late,invalid,staticHits;
 static volatile bool creatingNative,startFinished; static volatile string phase="Detectando";
 static readonly Stopwatch clock=Stopwatch.StartNew();
 static readonly ConcurrentQueue<string> pending=new ConcurrentQueue<string>(), urgent=new ConcurrentQueue<string>();
 static readonly ConcurrentDictionary<string,byte> queued=new ConcurrentDictionary<string,byte>(StringComparer.Ordinal),submitted=new ConcurrentDictionary<string,byte>(StringComparer.Ordinal),terminal=new ConcurrentDictionary<string,byte>(StringComparer.Ordinal),priorityQueued=new ConcurrentDictionary<string,byte>(StringComparer.Ordinal),rendered=new ConcurrentDictionary<string,byte>(StringComparer.Ordinal);
 static readonly ConcurrentDictionary<string,string> done=new ConcurrentDictionary<string,string>(StringComparer.Ordinal),nativeByText=new ConcurrentDictionary<string,string>(StringComparer.Ordinal);
 static volatile Dictionary<string,string> es,en,ja; static long lastReport,lastDiagnostic,startAt,lastRefresh,lastBridgeRead; static int next,catalogCursor;
 static string[] keys=new string[0];static int bridgeRuntimeReady,bridgeRuntimePending;static bool connected;
 static Type Find(string n){foreach(var a in AppDomain.CurrentDomain.GetAssemblies()){if(a.GetName().Name!="Assembly-CSharp")continue;var t=a.GetType(n,false);if(t!=null)return t;}return null;}
 static MethodInfo Method(Type t,string n,Type result,params Type[] args){var m=t?.GetMethod(n,All,null,args,null);return m!=null&&m.ReturnType==result?m:null;}
 static object Prop(object o,string name){try{return o?.GetType().GetProperty(name,All)?.GetValue(o,null);}catch{return null;}}
 static int Num(string name){return Prop(bridge,name) is int v?v:0;}
 static string Lang(string s){return s.Any(c=>c>=0x3040&&c<=0x30ff||c>=0x3400&&c<=0x9fff)?"ja":"en";}
 static bool Valid(string s){return TextPolicy.Natural(s)&&!TextPolicy.Placeholder(s);}
 static string Context(string s){using(var sha=System.Security.Cryptography.SHA256.Create())return BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(s))).Replace("-","").ToLowerInvariant();}
 static void Queue(string source,bool priority=false){
  if(TextPolicy.TryMarkup(source,out var parts)){foreach(var part in parts)if(!part.StartsWith("<",StringComparison.Ordinal))Queue(part,priority);return;}
  string s=TextPolicy.Flat(source);if(!Valid(s)||rendered.ContainsKey(s)||disposed)return;
  if(queued.Count>=75000&&!queued.ContainsKey(s)){Interlocked.Increment(ref refused);return;}
  bool fresh=queued.TryAdd(s,0);if(priority&&!submitted.ContainsKey(s)&&priorityQueued.TryAdd(s,0))urgent.Enqueue(s);else if(fresh)pending.Enqueue(s);
 }
 static string Ready(string s){
  if(!Valid(s)||bridge==null||rendered.ContainsKey(s))return null;
  if(done.TryGetValue(s,out string cached))return cached;if(terminal.ContainsKey(s))return null;
  try{var unit=resolve.Invoke(bridge,new object[]{Lang(s),s});if(unit==null)return null;var ans=read.Invoke(bridge,new[]{unit});if(ans==null)return null;var t=ans.GetType();var state=t.GetField("State")?.GetValue(ans) as string;var text=TextPolicy.Flat(t.GetField("Text")?.GetValue(ans) as string);
   if(state=="ready"&&Valid(text)&&text!=s){done.TryAdd(s,text);rendered.TryAdd(text,0);return text;}
   if(state=="rejected"||state=="failed"||state=="ready"){if(terminal.TryAdd(s,0))Interlocked.Increment(ref rejected);}
  }catch{Interlocked.Increment(ref errors);}return null;
 }
 static string Translate(string original,bool mark=true){
  if(TextPolicy.TryMarkup(original,out var parts)){
   bool changed=false,waiting=false;var output=new StringBuilder();
   foreach(var part in parts){
    if(part.StartsWith("<",StringComparison.Ordinal)||!Valid(TextPolicy.Flat(part))){output.Append(part);continue;}
    string p=part.Trim();int first=part.IndexOf(p,StringComparison.Ordinal);string value=Translate(p,false);
    if(value==p){Queue(p,mark);if(!terminal.ContainsKey(TextPolicy.Flat(p)))waiting=true;output.Append(part);}
    else{output.Append(part.Substring(0,first)).Append(value).Append(part.Substring(first+p.Length));changed=true;}
   }
   if(mark)seen++;if(waiting||!changed){if(mark)visibleMissing++;return original;}if(mark)applied++;return output.ToString();
  }
  string s=TextPolicy.Flat(original);if(!Valid(s)||rendered.ContainsKey(s))return original;
  if(mark)Interlocked.Increment(ref seen);
  if(nativeByText.TryGetValue(s,out string own)){if(mark)Interlocked.Increment(ref applied);return TextPolicy.Reflow(own,original.Count(c=>c=='\n')+1);}
  var result=Ready(s);if(result!=null){if(mark)Interlocked.Increment(ref applied);return TextPolicy.Reflow(result,original.Count(c=>c=='\n')+1);}
  Queue(s,mark);if(mark)Interlocked.Increment(ref visibleMissing);return original;
 }
 static void Patch(MethodInfo m,string pre,string post,string final=null){if(m==null)return;try{
  harmony.Patch(m,pre==null?null:new HarmonyMethod(typeof(Specialized).GetMethod(pre)),post==null?null:new HarmonyMethod(typeof(Specialized).GetMethod(post)),null,final==null?null:new HarmonyMethod(typeof(Specialized).GetMethod(final)),null);hooks++;
 }catch(Exception e){errors++;Report("hook "+m.DeclaringType.Name+"."+m.Name+" "+e.GetType().Name);}}
 public static void Tick(object b){try{if(disposed||b==null)return;
  if(!started){
   if(++next%10!=1)return;
   var lm=Find("LocalizeManager");var fk=Find("FukidasiText");var init=Find("InitializeScene");var common=Find("CommonTextManager");var dm=Find("DraEncoder");var msg=Find("Msg.TextList");root=Path.GetDirectoryName(Process.GetCurrentProcess().MainModule.FileName);
   if(Method(lm,"GetValue",typeof(string),typeof(string))!=null&&Method(fk,"SetText",typeof(void),typeof(string))!=null)mode="OVERLORD";
   else if(init!=null&&common!=null&&msg!=null&&Method(dm,"Decrypt",typeof(string),typeof(string))!=null&&File.Exists(DataPath("StreamingAssets/Initialpack/common-data.tp"))&&Directory.Exists(DataPath("StreamingAssets/Data")))mode="DANGANRONPA";
   else return;
   bridge=b;var bt=b.GetType();prepare=bt.GetMethod("Prepare",new[]{typeof(string),typeof(string),typeof(string),typeof(string)});resolve=bt.GetMethod("ResolvePrepared",new[]{typeof(string),typeof(string)});read=bt.GetMethods().Single(m=>m.Name=="Read"&&m.GetParameters().Length==1);enqueue=bt.GetMethods().Single(m=>m.Name=="Enqueue"&&m.GetParameters().Length==1);if(prepare==null||resolve==null||read==null||enqueue==null)return;
   started=true;startAt=clock.ElapsedMilliseconds;harmony=new Harmony("pe.servidor.unityra.r19.specialized");Hud.Start(Summary);
   if(mode=="OVERLORD"){
    Patch(Method(lm,"GetValue",typeof(string),typeof(string)),null,"LocalizePost");Patch(Method(Find("LocalizeText"),"GetText",typeof(string),typeof(string)),null,"LocalizePost");Patch(Method(fk,"SetText",typeof(void),typeof(string)),"RenderPrefix",null);
    new Thread(Overlord){IsBackground=true,Name="IA catalogo Unity",Priority=ThreadPriority.BelowNormal}.Start();
   }else{
    foreach(var name in new[]{"CommonTextManager","HelpCommonTextManager","CreditCommonTextManager"}){var t=Find(name);if(t==null)continue;foreach(var m in t.GetMethods(All))if(m.ReturnType==typeof(string)&&m.Name=="GetLanguageDataByGroupAndKey")Patch(m,null,"StringPost");}
    foreach(var name in new[]{"PackFileSystem","DirectFileSystem","CfsFileSystem","Game.UnionFileSystem"})Patch(Method(Find(name),"ReadAllBytes",typeof(byte[]),typeof(string)),null,"FilePost");
    Patch(Method(Find("TextManager"),"doRender",typeof(void),msg),"NativeRenderPrefix",null,"NativeRenderFinal");
    var sprite=Find("Msg.SpriteTextList");if(sprite!=null)Patch(Method(Find("SpriteTextManager"),"doRender",typeof(void),sprite),"SpriteRenderPrefix",null,"NativeRenderFinal");
    // Do not bypass the real initialization coroutine or video/pack verification.
    // The optional static SkipTitleMovie is deliberately not changed.
    foreach(var t in init.GetNestedTypes(All))if(t.Name.StartsWith("<Start>")||t.Name.StartsWith("<CreateNativeData>")||t.Name.StartsWith("<preloadAssets>"))Patch(Method(t,"MoveNext",typeof(bool)),"StagePrefix","StagePost","StageFinal");
    phase="Inicio: medicion de carga nativa";
   }
   Report("R19 activado "+mode+" hooks="+hooks);
  }
  long now=clock.ElapsedMilliseconds;
  if(now-lastBridgeRead>=250){lastBridgeRead=now;connected=Prop(bridge,"Connected") is bool v&&v;bridgeRuntimeReady=Num("PreparedRuntimeCount");bridgeRuntimePending=Num("PendingRuntimeCount");}
  if(mode=="DANGANRONPA"&&!scannerStarted&&!creatingNative&&(startFinished||now-startAt>=60000)){
   scannerStarted=true;new Thread(Dangan){IsBackground=true,Name="IA catalogo TP",Priority=ThreadPriority.BelowNormal}.Start();
  }
  if(now-lastDiagnostic>=10000){lastDiagnostic=now;Report(Summary().Replace("\n"," | "));}
  if(now-lastReport>=180){lastReport=now;if(connected){
   var sw=Stopwatch.StartNew();for(int i=0;i<12&&sw.ElapsedMilliseconds<5;i++){
    bool priority=urgent.TryDequeue(out string s);if(priority)priorityQueued.TryRemove(s,out _);
    if(!priority){if(creatingNative||bridgeRuntimePending>=256||!pending.TryDequeue(out s))break;}
    if(done.ContainsKey(s)||terminal.ContainsKey(s)||submitted.ContainsKey(s))continue;
    try{
     if((bool)prepare.Invoke(bridge,new object[]{"specialized/"+mode.ToLowerInvariant(),Context(s),s,Lang(s)})){submitted.TryAdd(s,0);accepted++;var unit=resolve.Invoke(bridge,new object[]{Lang(s),s});if(priority&&unit!=null)enqueue.Invoke(bridge,new[]{unit});}
     else if(!(Prop(bridge,"Connected") is bool ok&&ok)||string.IsNullOrEmpty(Prop(bridge,"Revision") as string)){if(priority){if(priorityQueued.TryAdd(s,0))urgent.Enqueue(s);}else pending.Enqueue(s);break;}
     else {if(terminal.TryAdd(s,0))refused++;}
    }catch{errors++;if(priority){if(priorityQueued.TryAdd(s,0))urgent.Enqueue(s);}else pending.Enqueue(s);break;}
   }
  }}
  if(mode=="OVERLORD"&&now-lastRefresh>=220){lastRefresh=now;RefreshNative();}
 }catch(Exception e){errors++;if(errors<=5)Report("Tick "+e.GetType().Name);}}
 public static bool UseHud(){return started&&Hud.Available;}
 public static void Stop(){disposed=true;Hud.Stop();try{if(harmony!=null)typeof(Harmony).GetMethod("UnpatchSelf")?.Invoke(harmony,null);}catch{}}
 static string DataPath(string relative){try{foreach(var d in Directory.GetDirectories(root,"*_Data",SearchOption.TopDirectoryOnly)){var p=Path.Combine(d,relative);if(Directory.Exists(p)||File.Exists(p))return p;}}catch{}return Path.Combine(root,relative);}
 static string Source(string key){if(en!=null&&en.TryGetValue(key,out string eng)&&Valid(eng))return eng;if(ja!=null&&ja.TryGetValue(key,out string jap)&&Valid(jap))return jap;return null;}
 static string Localized(string key,string original,bool mark){
  if(es==null||en==null)return original;
  if(es.TryGetValue(key,out string spanish)&&!TextPolicy.Placeholder(spanish)){if(mark)Interlocked.Increment(ref staticHits);return spanish;}
  var source=Source(key);return source!=null?Translate(source,mark):original;
 }
 public static void LocalizePost(string __0,ref string __result){try{if(started&&!string.IsNullOrEmpty(__0))__result=Localized(__0,__result,true);}catch{errors++;}}
 sealed class Bubble{public WeakReference Target;public string Source;public long At;}
 static readonly List<Bubble> bubbles=new List<Bubble>();static bool refreshing;
 public static void RenderPrefix(object __instance,ref string __0){
  try{if(!started||refreshing||!Valid(TextPolicy.Flat(__0)))return;
   string source=__0;__0=Translate(source);
   if(__0==source&&__instance!=null){if(bubbles.Count>=12)bubbles.RemoveAt(0);bubbles.Add(new Bubble{Target=new WeakReference(__instance),Source=source,At=clock.ElapsedMilliseconds});}
  }catch{errors++;}
 }
 static void RefreshNative(){
  // Apply ready results to the current game's native localization dictionary.
  // Only keys whose observed value still equals a known original/placeholder.
  try{
   var dict=Find("LocalizeManager")?.GetProperty("LocalizedData",All)?.GetValue(null,null);if(dict!=null&&keys.Length>0){
    var item=dict.GetType().GetProperty("Item",new[]{typeof(string)});var contains=Method(dict.GetType(),"ContainsKey",typeof(bool),typeof(string));
    if(item!=null&&item.CanRead&&item.CanWrite&&contains!=null){
     for(int x=0;x<12;x++){string k=keys[catalogCursor++%keys.Length];if(!(bool)contains.Invoke(dict,new object[]{k}))continue;string old=item.GetValue(dict,new object[]{k}) as string;var source=Source(k);if(source==null)continue;
      if(TextPolicy.Flat(old)!=TextPolicy.Flat(source)&&!TextPolicy.Placeholder(old)&&(!ja.TryGetValue(k,out string j)||TextPolicy.Flat(j)!=TextPolicy.Flat(old)))continue;
      string output=Localized(k,old,false);if(output!=old&&!TextPolicy.Placeholder(output)&&output!=source){item.SetValue(dict,output,new object[]{k});staticHits++;}
     }
    }
   }
  }catch{errors++;}
  for(int i=bubbles.Count-1;i>=0;i--){try{
   var b=bubbles[i];var t=b.Target.Target;if(t==null||clock.ElapsedMilliseconds-b.At>30000){bubbles.RemoveAt(i);continue;}
   var current=Prop(t,"SourceText") as string;if(TextPolicy.Flat(current)!=TextPolicy.Flat(b.Source)){bubbles.RemoveAt(i);continue;}
   var output=Translate(b.Source,false);if(output==b.Source)continue;
   var set=Method(t.GetType(),"SetText",typeof(void),typeof(string));if(set==null){bubbles.RemoveAt(i);continue;}
   bool complete=Method(t.GetType(),"IsComplete",typeof(bool))?.Invoke(t,null) is bool doneNow&&doneNow;
   refreshing=true;try{set.Invoke(t,new object[]{output});if(complete)Method(t.GetType(),"Complete",typeof(void))?.Invoke(t,null);late++;applied++;}finally{refreshing=false;}
   bubbles.RemoveAt(i);
  }catch{bubbles.RemoveAt(i);errors++;}}
 }
 public static void StringPost(object[] __args,ref string __result){try{if(!started||__args==null||__args.Length==0)return;var group=Convert.ToString(__args[0])??"";if(group.IndexOf("CharaName",StringComparison.OrdinalIgnoreCase)>=0||group.IndexOf("CharacterName",StringComparison.OrdinalIgnoreCase)>=0)return;__result=Translate(__result);}catch{errors++;}}
 public static void FilePost(string __0,ref byte[] __result){
  // Native initialization copies and verifies hashed original data. Do not rewrite it.
  // In-game readers can consume already-ready translations, preserving SPC/STXT IDs.
  try{if(!started||creatingNative||!startFinished||__result==null||__result.Length>12*1024*1024||string.IsNullOrEmpty(__0)||(!__0.EndsWith(".stx",StringComparison.OrdinalIgnoreCase)&&!__0.EndsWith(".spc",StringComparison.OrdinalIgnoreCase))||__0.IndexOf("_ZH",StringComparison.OrdinalIgnoreCase)>=0)return;
   if(!__0.EndsWith("_US.spc",StringComparison.OrdinalIgnoreCase)&&!__0.EndsWith("_JP.spc",StringComparison.OrdinalIgnoreCase)&&!__0.EndsWith("_US.stx",StringComparison.OrdinalIgnoreCase)&&!__0.EndsWith("_JP.stx",StringComparison.OrdinalIgnoreCase))return;
   __result=Formats.ReplaceFile(__result,s=>Translate(s,false));
  }catch{errors++;}
 }
 sealed class Swap{public object Row;public FieldInfo[] Fields;public object[] Values;}
 static void SwapFields(List<Swap> swaps,object row,FieldInfo[] fields,object[] values){
  var old=fields.Select(f=>f.GetValue(row)).ToArray();var swap=new Swap{Row=row,Fields=fields,Values=old};swaps.Add(swap);
  for(int i=0;i<fields.Length;i++)fields[i].SetValue(row,values[i]);
 }
 static string Decode(IList<int> cs){if(cs==null||cs.Count<2||cs.Count>1800||cs.Any(c=>c<32&&c!=10&&c!=13||c>65535))return null;return new string(cs.Select(c=>(char)c).ToArray());}
 public static void NativeRenderPrefix(object __0,ref object __state){
  var swaps=new List<Swap>();__state=swaps;try{
   var rows=__0?.GetType().GetField("Texts",All)?.GetValue(__0) as IEnumerable;if(rows==null)return;
   foreach(var row in rows){
    var t=row.GetType();var c=t.GetField("Codes",All);var p=t.GetField("Pos",All);var v=t.GetField("Vcolor",All);if(c==null||p==null||v==null)continue;
    var codes=c.GetValue(row) as IList<int>;var src=Decode(codes);if(!Valid(TextPolicy.Flat(src))&&!TextPolicy.TryMarkup(src,out _)){invalid++;continue;}
    string trans=Translate(src);if(trans==src)continue;
    if(!TextPolicy.TryMarkup(src,out _)&&trans.Length==codes.Count&&codes.Select((x,i)=>(x==10||x==13)==(trans[i]==10||trans[i]==13)).All(x=>x)&&c.FieldType==typeof(List<int>)){SwapFields(swaps,row,new[]{c},new object[]{trans.Select(ch=>(int)ch).ToList()});}
    else if(TextPolicy.RebuildSafe(codes,p.GetValue(row) as IList<float>,v.GetValue(row) as IList<int>,trans,out var nc,out var np,out var nv)&&c.FieldType==typeof(List<int>)&&p.FieldType==typeof(List<float>)&&v.FieldType==typeof(List<int>))
     SwapFields(swaps,row,new[]{c,p,v},new object[]{nc,np,nv});
    else {skipped++; applied--;}
   }
  }catch{errors++;}
 }
 public static void SpriteRenderPrefix(object __0,ref object __state){
  var swaps=new List<Swap>();__state=swaps;try{
   var rows=__0?.GetType().GetField("Spritetexts",All)?.GetValue(__0) as IEnumerable;if(rows==null)return;
   foreach(var row in rows){var f=row.GetType().GetField("Codes",All);var codes=f?.GetValue(row) as IList<int>;var src=Decode(codes);if(!Valid(TextPolicy.Flat(src))&&!TextPolicy.TryMarkup(src,out _))continue;string output=Translate(src);if(output==src)continue;
    if(f.FieldType==typeof(List<int>)&&!TextPolicy.TryMarkup(src,out _)&&output.Length==codes.Count)SwapFields(swaps,row,new[]{f},new object[]{output.Select(c=>(int)c).ToList()});else{skipped++;applied--;}
   }
  }catch{errors++;}
 }
 public static Exception NativeRenderFinal(object __state,Exception __exception){try{if(__state is List<Swap> swaps)for(int k=swaps.Count-1;k>=0;k--)for(int n=0;n<swaps[k].Fields.Length;n++)swaps[k].Fields[n].SetValue(swaps[k].Row,swaps[k].Values[n]);}catch{errors++;}return __exception;}
 static readonly Dictionary<object,long> stages=new Dictionary<object,long>();
 public static void StagePrefix(object __instance){try{var name=__instance.GetType().Name;if(name.StartsWith("<CreateNativeData>"))creatingNative=true;if(stages.Count<64&&!stages.ContainsKey(__instance)){stages[__instance]=clock.ElapsedMilliseconds;phase="Carga: "+name;Report(phase);}}catch{}}
 public static void StagePost(object __instance,bool __result){try{if(__result)return;var name=__instance.GetType().Name;if(name.StartsWith("<CreateNativeData>"))creatingNative=false;if(name.StartsWith("<Start>"))startFinished=true;if(stages.TryGetValue(__instance,out long t)){phase="Etapa completa: "+name+" "+(clock.ElapsedMilliseconds-t)+" ms";Report(phase);stages.Remove(__instance);}}catch{}}
 public static Exception StageFinal(object __instance,Exception __exception){if(__exception!=null){if(__instance.GetType().Name.StartsWith("<CreateNativeData>"))creatingNative=false;Report("Carga: "+__exception.GetType().Name);}return __exception;}
 static void Report(string msg){try{var dir=Path.Combine(root,"IA Traductora","diagnostico-unity-r19");Directory.CreateDirectory(dir);File.AppendAllText(Path.Combine(dir,"etapas.log"),DateTime.UtcNow.ToString("o")+" "+msg+Environment.NewLine);}catch{}}
 static void Overlord(){try{
  var files=Directory.GetFiles(DataPath("StreamingAssets"),"localize_assets_all_*.bundle",SearchOption.AllDirectories);if(files.Length!=1)throw new InvalidDataException("LOCALIZATION_BUNDLE_COUNT");
  var tables=Formats.Localize(files[0]);var a=tables["es"];var j=tables["ja"];var e=tables["en"];es=a;ja=j;en=e;resources=tables.Count;
  keys=e.Keys.OrderBy(k=>k.StartsWith("CUTSCENE/",StringComparison.Ordinal)?0:1).ThenBy(k=>k,StringComparer.Ordinal).ToArray();
  foreach(var k in keys){var source=Source(k);if(source==null)continue;if(a.TryGetValue(k,out string v)&&!TextPolicy.Placeholder(v)){nativeByText.TryAdd(TextPolicy.Flat(source),TextPolicy.Flat(v));}else Queue(source);}
  phase="Catalogo: "+e.Count+" claves";Report(phase);
 }catch(Exception e){errors++;phase="Catalogo no reconocido: "+e.GetType().Name;Report(phase);}}
 static void Dangan(){try{
  var decode=Method(Find("DraEncoder"),"Decrypt",typeof(string),typeof(string));var data=DataPath("StreamingAssets/Data");
  if(Directory.Exists(data))foreach(var dat in Directory.GetFiles(data,"*.dat")){if(disposed)break;try{if(new FileInfo(dat).Length>4*1024*1024)continue;var csv=(string)decode.Invoke(null,new object[]{File.ReadAllText(dat)});Formats.VisitCsv(csv,s=>Queue(s));Interlocked.Increment(ref resources);}catch{Interlocked.Increment(ref errors);}}
  var p=DataPath("StreamingAssets/Initialpack");foreach(var pack in Directory.GetFiles(p,"*.tp").OrderBy(x=>Path.GetFileName(x)=="common-data.tp"?0:1)){if(disposed)break;Formats.ReadTP(pack,(name,buf)=>{if(disposed)return;try{Formats.VisitFile(buf,s=>Queue(s));Interlocked.Increment(ref resources);Thread.Sleep(2);}catch{Interlocked.Increment(ref errors);}});}
  phase="Catalogos TP revisados";Report(phase);
 }catch(Exception e){errors++;phase="TP: "+e.GetType().Name;Report(phase);}}
 public static string Summary(){return "IA Traductora | UNITY | F10\nR19 · "+mode+" · "+phase+"\nOPUS: "+(connected?"conectado":"sin conexion") +" | Hooks: "+hooks+"\nRecursos: "+resources+" | Detectados: "+queued.Count+"\nEnviados: "+accepted+" | Listos: "+bridgeRuntimeReady+"\nCapturas: "+seen+" | Aplicaciones: "+applied+"\nNativo: "+staticHits+" | Refrescos: "+late+"\nPor enviar: "+pending.Count+" | OPUS en cola: "+bridgeRuntimePending+"\nSin respuesta visible: "+visibleMissing+"\nRechazos: "+rejected+" | Filtro: "+refused+"\nGeometria: "+skipped+" | No legible: "+invalid+"\nErrores: "+errors+" | Tiempo: "+(clock.ElapsedMilliseconds/1000)+" s";}
}
}
