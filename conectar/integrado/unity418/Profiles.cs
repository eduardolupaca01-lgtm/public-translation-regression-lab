using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading;
using HarmonyLib;

namespace UnityRA.R18 {
// Runs only when the exact game API signatures and resources match. No game assemblies
// are redistributed; the authenticated RA17/Mono adapter and local OPUS remain in charge.
public static class Specialized {
 static object bridge; static MethodInfo prepare,resolve,read,enqueue; static Harmony harmony;
 static string mode="", root=""; static bool started, disposed; static int hooks,seen,applied,errors,resources,skipped;
 static volatile bool creatingNative; static volatile string phase="Detectando"; static readonly Stopwatch clock=Stopwatch.StartNew();
 static readonly ConcurrentQueue<string> pending=new ConcurrentQueue<string>();
 static readonly ConcurrentDictionary<string,byte> queued=new ConcurrentDictionary<string,byte>(StringComparer.Ordinal);
 static readonly ConcurrentDictionary<string,byte> rendered=new ConcurrentDictionary<string,byte>(StringComparer.Ordinal);
 static readonly ConcurrentDictionary<string,string> done=new ConcurrentDictionary<string,string>(StringComparer.Ordinal);
 static volatile Dictionary<string,string> es,en,ja; static int next, preparedAttempts; static long lastReport,lastDiagnostic;
 static Type Find(string name) { foreach(var a in AppDomain.CurrentDomain.GetAssemblies()) { if(a.GetName().Name!="Assembly-CSharp")continue; var t=a.GetType(name,false);if(t!=null)return t; }return null; }
 static MethodInfo Method(Type t,string n,Type result,params Type[] args) { var m=t?.GetMethod(n,BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance|BindingFlags.Static,null,args,null);return m!=null&&m.ReturnType==result?m:null; }
 static string Language(string s) { return s.Any(c=>c>=0x3040&&c<=0x30ff||c>=0x3400&&c<=0x9fff)?"ja":"en"; }
 static bool Valid(string s) { return !string.IsNullOrWhiteSpace(s)&&s.Length<=4096&&s.Length>=2&&s.Any(char.IsLetter)&&s.IndexOf('\0')<0&&!s.StartsWith("http",StringComparison.OrdinalIgnoreCase)&&!s.Contains("\\")&&!s.Contains("<")&&!s.Contains(">")&&!s.Contains("{")&&!s.Contains("}")&&!s.Contains("%")&&!s.Contains("$")&&!s.Any(c=>char.IsControl(c)&&c!='\r'&&c!='\n'&&c!='\t'); }
 static string Context(string s) { using(var sha=System.Security.Cryptography.SHA256.Create())return BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(s))).Replace("-","").ToLowerInvariant(); }
 static string Translate(string s,bool mark=true) { if(!Valid(s)||bridge==null||rendered.ContainsKey(s))return s; if(mark)Interlocked.Increment(ref seen); if(done.TryGetValue(s,out string v)){if(mark)Interlocked.Increment(ref applied);return v;} try {
   string lang=Language(s);var unit=resolve.Invoke(bridge,new object[]{lang,s}); if(unit!=null){var reply=read.Invoke(bridge,new[]{unit});if(reply!=null){var t=reply.GetType();var state=(string)t.GetField("State").GetValue(reply);var text=(string)t.GetField("Text").GetValue(reply);if(state=="ready"&&Valid(text)&&text!=s&&text.Count(c=>c=='\n')==s.Count(c=>c=='\n')){done.TryAdd(s,text);rendered.TryAdd(text,0);if(mark)Interlocked.Increment(ref applied);return text;}}}
   if(mark){prepare.Invoke(bridge,new object[]{"specialized/"+mode.ToLowerInvariant(),Context(s),s,lang});var active=resolve.Invoke(bridge,new object[]{lang,s});if(active!=null)enqueue.Invoke(bridge,new[]{active});}
 }catch{Interlocked.Increment(ref errors);}return s; }
 static void Queue(string s) { if(!Valid(s))return;if(queued.Count>=3200)return; if(queued.TryAdd(s,0)){if(!disposed)pending.Enqueue(s);} }
 static void Patch(MethodInfo m,string pre,string post) { if(m==null)return;try{harmony.Patch(m,pre==null?null:new HarmonyMethod(typeof(Specialized).GetMethod(pre)),post==null?null:new HarmonyMethod(typeof(Specialized).GetMethod(post)));hooks++;}catch{errors++;} }
 public static void Tick(object b) { try { if(disposed)return; if(!started){if(++next%10!=1)return;var lm=Find("LocalizeManager");var fk=Find("FukidasiText");var init=Find("InitializeScene");var common=Find("CommonTextManager");var dm=Find("DraEncoder"); root=Path.GetDirectoryName(Process.GetCurrentProcess().MainModule.FileName);
   if(Method(lm,"GetValue",typeof(string),typeof(string))!=null&&Method(fk,"SetText",typeof(void),typeof(string))!=null)mode="OVERLORD";
   else if(init?.GetField("SkipTitleMovie",BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance)?.FieldType==typeof(bool)&&common!=null&&Method(dm,"Decrypt",typeof(string),typeof(string))!=null&&Directory.Exists(DataPath("StreamingAssets/Initialpack")))mode="DANGANRONPA";
   else return;
   bridge=b;var bt=b.GetType();prepare=bt.GetMethod("Prepare",new[]{typeof(string),typeof(string),typeof(string),typeof(string)});resolve=bt.GetMethod("ResolvePrepared",new[]{typeof(string),typeof(string)});read=bt.GetMethods().Single(m=>m.Name=="Read"&&m.GetParameters().Length==1);enqueue=bt.GetMethods().Single(m=>m.Name=="Enqueue"&&m.GetParameters().Length==1);if(prepare==null||resolve==null||read==null||enqueue==null)return;
   started=true;harmony=new Harmony("pe.servidor.unityra.r18.specialized");
   if(mode=="OVERLORD"){
     Patch(Method(lm,"GetValue",typeof(string),typeof(string)),null,"LocalizePost");Patch(Method(Find("LocalizeText"),"GetText",typeof(string),typeof(string)),null,"LocalizePost");Patch(Method(fk,"SetText",typeof(void),typeof(string)),"RenderPrefix",null);
     new Thread(Overlord){IsBackground=true,Name="IA catalogo Unity",Priority=ThreadPriority.BelowNormal}.Start();
   }else{
     foreach(var name in new[]{"CommonTextManager","HelpCommonTextManager"})foreach(var m in Find(name).GetMethods(BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance|BindingFlags.Static))if(m.ReturnType==typeof(string)&&m.Name=="GetLanguageDataByGroupAndKey")Patch(m,null,"StringPost");
     foreach(var name in new[]{"PackFileSystem","DirectFileSystem","CfsFileSystem","Game.UnionFileSystem"})Patch(Method(Find(name),"ReadAllBytes",typeof(byte[]),typeof(string)),null,"FilePost");
     Patch(Method(Find("Msg.TextList"),"Process",typeof(void)),"TextListPrefix",null);
     Patch(Method(init,"Awake",typeof(void)),"InitPrefix",null);foreach(var m in init.GetMethods(BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic))if(m.Name=="Start"&&m.GetParameters().Length==0)Patch(m,"InitPrefix",null);
     foreach(var t in init.GetNestedTypes(BindingFlags.NonPublic|BindingFlags.Public))if(t.Name.StartsWith("<Start>")||t.Name.StartsWith("<CreateNativeData>")||t.Name.StartsWith("<preloadAssets>"))Patch(Method(t,"MoveNext",typeof(bool)),"StagePrefix","StagePost");
     new Thread(Dangan){IsBackground=true,Name="IA catalogo TP",Priority=ThreadPriority.BelowNormal}.Start();
   }
   Hud.Start(Summary);phase="Catalogando";
 }
 if(clock.ElapsedMilliseconds-lastDiagnostic>=10000){lastDiagnostic=clock.ElapsedMilliseconds;Report(Summary().Replace("\n"," | "));}
 if(clock.ElapsedMilliseconds-lastReport>=250){lastReport=clock.ElapsedMilliseconds;for(int i=0;i<12&&pending.TryDequeue(out string s);i++){if(!done.ContainsKey(s)) {try{if(!((bool)prepare.Invoke(bridge,new object[]{"specialized/"+mode.ToLowerInvariant(),Context(s),s,Language(s)}))){if(!((bool)bridge.GetType().GetProperty("Connected").GetValue(bridge,null))){pending.Enqueue(s);break;}}else preparedAttempts++;}catch{errors++;}}} }
 }catch{errors++;} }
 public static bool UseHud(){return started&&Hud.Available;}
 public static void Stop(){disposed=true;Hud.Stop();try{if(harmony!=null)typeof(Harmony).GetMethod("UnpatchSelf")?.Invoke(harmony,null);}catch{}}
 static string DataPath(string relative) { try{foreach(var d in Directory.GetDirectories(root,"*_Data",SearchOption.TopDirectoryOnly)){var p=Path.Combine(d,relative);if(Directory.Exists(p)||File.Exists(p))return p;}}catch{}return Path.Combine(root,relative); }
 public static void LocalizePost(string __0,ref string __result){try{if(!started||string.IsNullOrEmpty(__0)||en==null||es==null)return;string spanish,english,japanese;if(es.TryGetValue(__0,out spanish)&&!string.IsNullOrWhiteSpace(spanish)&&spanish!="仮"&&spanish!="TMP"){__result=spanish;return;}if(en.TryGetValue(__0,out english)&&Valid(english)&&english!="仮"){__result=Translate(english);return;}if(ja!=null&&ja.TryGetValue(__0,out japanese)&&Valid(japanese)&&japanese!="仮")__result=Translate(japanese);}catch{errors++;}}
 public static void RenderPrefix(ref string __0){try{if(!started||__0==null||en==null)return; if(done.TryGetValue(__0,out string v)){__0=v;return;}if(en.Values.Contains(__0)||ja!=null&&ja.Values.Contains(__0))__0=Translate(__0);}catch{errors++;}}
 public static void StringPost(object[] __args,ref string __result){try{if(!started||__args==null||__args.Length==0)return;var group=Convert.ToString(__args[0])??"";if(group.IndexOf("CharaName",StringComparison.OrdinalIgnoreCase)>=0||group.IndexOf("CharacterName",StringComparison.OrdinalIgnoreCase)>=0)return;__result=Translate(__result);}catch{errors++;}}
 public static void FilePost(string __0,ref byte[] __result){try{if(!started||creatingNative||__result==null||__result.Length>32*1024*1024||string.IsNullOrEmpty(__0)||(!__0.EndsWith(".stx",StringComparison.OrdinalIgnoreCase)&&!__0.EndsWith(".spc",StringComparison.OrdinalIgnoreCase)))return; // only the selected English/Japanese resource, never a Chinese table or binary strings.
 if(__0.IndexOf("_ZH",StringComparison.OrdinalIgnoreCase)>=0)return;var orig=__result; __result=Formats.ReplaceFile(orig,s=>Translate(s));}catch{errors++;}}
 public static void TextListPrefix(object __instance){ // Mesh coordinates/color arrays must continue to correspond 1:1 with codes.
 try{var list=__instance.GetType().GetField("Texts")?.GetValue(__instance) as System.Collections.IEnumerable;if(list==null)return;foreach(var row in list){var codes=row?.GetType().GetField("Codes")?.GetValue(row) as System.Collections.IList;if(codes==null||codes.Count<2||codes.Count>4096)continue;var sb=new StringBuilder();foreach(var code in codes){if(!(code is int c)||c<32||c>65535){sb.Clear();break;}sb.Append((char)c);}var s=sb.ToString();var translated=Translate(s);if(translated!=s&&translated.Length==codes.Count){for(int i=0;i<codes.Count;i++)codes[i]=(int)translated[i];}else if(translated!=s)skipped++;}}catch{errors++;}}
 public static void InitPrefix(object __instance){try{var f=__instance.GetType().GetField("SkipTitleMovie",BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic);if(f?.FieldType==typeof(bool)){f.SetValue(__instance,true);phase="Inicio: intro opcional omitida";}}catch{errors++;}}
 static readonly Dictionary<object,long> stages=new Dictionary<object,long>();
 public static void StagePrefix(object __instance){try{if(__instance.GetType().Name.StartsWith("<CreateNativeData>"))creatingNative=true;if(stages.Count<64&&!stages.ContainsKey(__instance)){stages[__instance]=clock.ElapsedMilliseconds;phase="Carga: "+__instance.GetType().Name;}}catch{}}
 public static void StagePost(object __instance,bool __result){try{if(!__result&&__instance.GetType().Name.StartsWith("<CreateNativeData>"))creatingNative=false;if(!__result&&stages.TryGetValue(__instance,out long t)){phase="Etapa completa: "+__instance.GetType().Name+" "+(clock.ElapsedMilliseconds-t)+" ms";Report(phase);stages.Remove(__instance);}}catch{}}
 static void Report(string msg){try{var dir=Path.Combine(root,"IA Traductora","diagnostico-unity-r18");Directory.CreateDirectory(dir);File.AppendAllText(Path.Combine(dir,"etapas.log"),DateTime.UtcNow.ToString("o")+" "+msg+Environment.NewLine);}catch{}}
 static void Overlord(){try{var dirs=DataPath("StreamingAssets");var files=Directory.GetFiles(dirs,"localize_assets_all_*.bundle",SearchOption.AllDirectories);if(files.Length!=1)throw new InvalidDataException("LOCALIZATION_BUNDLE_COUNT");var tables=Formats.Localize(files[0]);es=tables["es"];ja=tables["ja"];en=tables["en"];resources=tables.Count;foreach(var p in en){if(es.TryGetValue(p.Key,out string v)&&(string.IsNullOrWhiteSpace(v)||v=="仮"||v=="TMP")){if(Valid(p.Value)&&p.Value!="仮")Queue(p.Value);else if(ja.TryGetValue(p.Key,out string j))Queue(j);}}phase="Catalogo: "+en.Count+" claves";Report(phase);}catch(Exception e){errors++;phase="Catalogo no reconocido: "+e.GetType().Name;Report(phase);}}
 static void Dangan(){try{var decode=Method(Find("DraEncoder"),"Decrypt",typeof(string),typeof(string));var data=DataPath("StreamingAssets/Data");if(Directory.Exists(data))foreach(var dat in Directory.GetFiles(data,"*.dat")){if(disposed)break;try{if(new FileInfo(dat).Length>4*1024*1024)continue;var csv=(string)decode.Invoke(null,new object[]{File.ReadAllText(dat)});Formats.VisitCsv(csv,s=>{if(queued.Count<700)Queue(s);});Interlocked.Increment(ref resources);}catch{Interlocked.Increment(ref errors);}}var p=DataPath("StreamingAssets/Initialpack");foreach(var pack in Directory.GetFiles(p,"*.tp").OrderBy(x=>Path.GetFileName(x)=="common-data.tp"?0:1)){if(disposed)break;Formats.ReadTP(pack,(name,buf)=>{if(disposed)return;try{Formats.VisitFile(buf,Queue);Interlocked.Increment(ref resources);Thread.Sleep(3);}catch{Interlocked.Increment(ref errors);}});}phase="Paquetes TP revisados; anticipacion acotada";Report(phase);}catch(Exception e){errors++;phase="TP: "+e.GetType().Name;Report(phase);}}
 public static string Summary(){return "IA Traductora | UNITY | F10\n"+mode+" · "+phase+"\nHooks: "+hooks+" | Recursos: "+resources+"\nCapturas: "+seen+" | Aplicaciones: "+applied+"\nCola local: "+pending.Count+" | Errores: "+errors+"\nGeometria protegida: "+skipped+"\nTiempo: "+(clock.ElapsedMilliseconds/1000)+" s";}
}
}
