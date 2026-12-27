using System;
using System.Collections.Generic;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using HarmonyLib;
namespace UnityRA.R23 {
public static class Native {
 const BindingFlags All=BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Static|BindingFlags.Instance;
 const string Resource="specialized/typed-text-table-v1";
 static object bridge; static MethodInfo prepare,resolve,read,enqueue; static Type unitType; static Harmony harmony;
 static volatile bool stopped,active; static int ticks,seen,applied,errors,hooks,resources,prepared,returned,late;
 static int mainThread; static string root,revision="";
 static readonly Stopwatch clock=Stopwatch.StartNew();
 static readonly ConcurrentQueue<string> pending=new(), urgent=new();
 static readonly ConcurrentDictionary<string,byte> queued=new(), priority=new(), submitted=new(), terminal=new(), rendered=new();
 static readonly ConcurrentDictionary<string,string> done=new();
 static readonly Dictionary<string,object> jobs=new();
 static readonly List<Lease> labels=new();
 static readonly Regex Control=new(@"<[^<>]*>|\{[^{}]*\}|%(?:\d+\$)?[a-zA-Z]|\\[nrt]",RegexOptions.Compiled);
 static readonly Regex Identifier=new(@"^[A-Za-z0-9_]+(?:[./\\:-][A-Za-z0-9_]+)+$|^[A-Z0-9]+_[A-Z0-9_]+$",RegexOptions.Compiled);
 static long lastReport,lastPump;
 [ThreadStatic] static bool writing;
 sealed class Lease {public object Label;public string Source;public long Changed;}
 static Type Find(string n){foreach(var a in AppDomain.CurrentDomain.GetAssemblies()){if(a.GetName().Name!="Assembly-CSharp")continue;var t=a.GetType(n,false);if(t!=null)return t;}return null;}
 static MethodInfo Method(Type t,string n,Type result,params Type[] args){var m=t?.GetMethod(n,All,null,args,null);return m!=null&&m.ReturnType==result?m:null;}
 static object Get(object o,string n){return o?.GetType().GetProperty(n,All)?.GetValue(o);}
 static bool Valid(string s){return !string.IsNullOrWhiteSpace(s)&&s.Length<=1800&&s.Any(char.IsLetter)&&!s.Contains('\uFFFD')&&!s.Any(c=>char.IsControl(c)&&c!='\r'&&c!='\n'&&c!='\t')&&!Identifier.IsMatch(s.Trim())&&!s.Contains("://")&&!s.Contains("＠")&&!s.Contains("@")&&!s.Contains("\\")&&!(s.Trim().Length==1)&&!s.Contains("<")&&!s.Contains(">");}
 static string Lang(string s){return s.Any(c=>c>=0x3040&&c<=0x30ff||c>=0x3400&&c<=0x9fff)?"ja":"en";}
 static string Hash(string s){return Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(s))).ToLowerInvariant();}
 static object Exact(string s){if(jobs.TryGetValue(s,out var u))return u;u=Activator.CreateInstance(unitType);foreach(var kv in new[]{("Resource",Resource),("Context",Hash(s)),("Text",s),("Locale",Lang(s)),("ResourceSha",revision)})unitType.GetField(kv.Item1,All).SetValue(u,kv.Item2);jobs[s]=u;return u;}
 static void Queue(string s,bool now){if(!Valid(s)||rendered.ContainsKey(s)||terminal.ContainsKey(s)||done.ContainsKey(s)||queued.Count>=16000)return;if(queued.TryAdd(s,0))pending.Enqueue(s);if(now&&priority.TryAdd(s,0))urgent.Enqueue(s);}
 static bool Compatible(string src,string dst){return Valid(dst)&&dst!=src&&dst.Length<=Math.Max(60,src.Length*4)&&Control.Matches(src).Select(m=>m.Value).SequenceEqual(Control.Matches(dst).Select(m=>m.Value));}
 static string Ready(string s){if(!Valid(s)||rendered.ContainsKey(s))return null;if(done.TryGetValue(s,out var val))return val;if(terminal.ContainsKey(s)||bridge==null)return null;try{
  object ans=null;bool exact=false;if(submitted.ContainsKey(s)&&revision.Length==64){ans=read.Invoke(bridge,new[]{Exact(s)});exact=ans!=null;}
  if(ans==null){var u=resolve.Invoke(bridge,new object[]{Lang(s),s});if(u!=null)ans=read.Invoke(bridge,new[]{u});}
  if(ans==null)return null;var t=ans.GetType();var state=t.GetField("State",All)?.GetValue(ans) as string;var text=t.GetField("Text",All)?.GetValue(ans) as string;
  if(state=="ready"&&Compatible(s,text)){done.TryAdd(s,text);rendered.TryAdd(text,0);return text;}
  if(exact&&(state=="rejected"||state=="failed"||state=="ready"))terminal.TryAdd(s,0);
 }catch{errors++;}return null;}
 static string Translate(string s){if(!active||stopped||writing||Thread.CurrentThread.ManagedThreadId!=mainThread||!Valid(s)||rendered.ContainsKey(s))return s;seen++;var ready=Ready(s);if(ready!=null){applied++;return ready;}Queue(s,true);return s;}
 static void Pump(){if(!(Get(bridge,"Connected") is bool c&&c))return;var rev=Get(bridge,"Revision") as string;if(rev==null||rev.Length!=64)return;if(revision!=rev){revision=rev;jobs.Clear();submitted.Clear();terminal.Clear();done.Clear();rendered.Clear();foreach(var s in queued.Keys)pending.Enqueue(s);}
 var sw=Stopwatch.StartNew();int free=Math.Max(0,32-(Get(bridge,"PendingRuntimeCount") is int n?n:0));
 for(int i=0;i<8&&sw.Elapsed.TotalMilliseconds<1.2;i++){bool first=urgent.TryDequeue(out var s);if(first)priority.TryRemove(s,out _);else if(free<=0||!pending.TryDequeue(out s))break;
  if(done.ContainsKey(s)||terminal.ContainsKey(s)||(!first&&submitted.ContainsKey(s)))continue;
  try{if(!submitted.ContainsKey(s)){if(!((bool)prepare.Invoke(bridge,new object[]{Resource,Hash(s),s,Lang(s)}))){if(first)Queue(s,true);else pending.Enqueue(s);break;}submitted.TryAdd(s,0);prepared++;free--;}if(first)enqueue.Invoke(bridge,new[]{Exact(s)});}catch{errors++;break;}
 }}
 static void Patch(MethodInfo m,string prefix=null,string postfix=null){if(m==null)return;try{harmony.Patch(m,prefix==null?null:new HarmonyMethod(typeof(Native).GetMethod(prefix)),postfix==null?null:new HarmonyMethod(typeof(Native).GetMethod(postfix)));hooks++;}catch(Exception e){errors++;Report("hook "+m.DeclaringType.Name+"."+m.Name+" "+e.GetType().Name);}}
 public static void Result(ref string __result){try{var s=__result;__result=Translate(s);if(s!=__result)returned++;}catch{errors++;}}
 public static void Prefix(ref string __0){try{__0=Translate(__0);}catch{errors++;}}
 // The typed game-font surface is also used by some menus. Refuse
 // editable, user/account/leaderboard and unknown shared controls. Master
 // catalogue returns and the concrete conversation hooks are independent.
 static MethodInfo typeLookup,typeFrom;static object[] inputTypes;
 static bool SafeFont(object label){
  try{
   if(label==null)return false;var t=Get(label,"transform");int depth=0;
   if(inputTypes==null){
    typeLookup=bridge.GetType().Assembly.GetType("UnityRA.Native.IlApi")?.GetMethod("Type",All,null,new[]{typeof(string)},null);
    var nativeType=AppDomain.CurrentDomain.GetAssemblies().Select(a=>a.GetType("Il2CppInterop.Runtime.Il2CppType",false)).FirstOrDefault(x=>x!=null);
    typeFrom=nativeType?.GetMethod("From",All,null,new[]{typeof(Type)},null);
    if(typeLookup==null||typeFrom==null)return false;
    var found=new List<object>();
    foreach(var kind in new[]{"UnityEngine.UI.InputField","TMPro.TMP_InputField"}){
     var type=typeLookup.Invoke(null,new object[]{kind}) as Type;if(type==null)continue;
     var it=typeFrom.Invoke(null,new object[]{type});if(it==null)return false;found.Add(it);
    }
    inputTypes=found.ToArray();
   }
   while(t!=null&&depth++<64){
    var name=(Get(t,"name") as string??"").ToLowerInvariant();
    if(new[]{"input","password","account","username","nickname","playername","ranking","leaderboard","friend","profile","email","search","editfield","textbox"}.Any(name.Contains))return false;
    foreach(var it in inputTypes){
     var get=t.GetType().GetMethods(All).FirstOrDefault(m=>m.Name=="GetComponents"&&!m.IsGenericMethod&&m.GetParameters().Length==1&&m.GetParameters()[0].ParameterType.IsInstanceOfType(it));
     if(get==null)return false;
     var arr=get.Invoke(t,new[]{it});var length=Get(arr,"Length");if(length==null||Convert.ToInt32(length)!=0)return false;
    }
    t=Get(t,"parent");
   }
   return depth>0&&depth<64;
  }catch{return false;}
 }
 public static void FontPrefix(object __instance,ref string __0){try{if(Valid(__0)&&!rendered.ContainsKey(__0)&&SafeFont(Underlying(__instance)))__0=Translate(__0);}catch{errors++;}}
 static object Underlying(object instance){foreach(var name in new[]{"_text","Fukidasi","Text","InfomationText","InfomtionText"}){var o=Get(instance,name);if(o!=null&&o.GetType().GetProperty("text",All)?.PropertyType==typeof(string))return o;}return null;}
 // Register actual game-owned non-editable presentation labels. Never read arbitrary input fields or background pixels.
 static void Register(object label){if(label==null)return;try{var s=Get(label,"text") as string;if(!Valid(s)||rendered.ContainsKey(s))return;var id=GetId(label);if(id==0)return;for(int i=0;i<labels.Count;i++)if(GetId(labels[i].Label)==id){if(labels[i].Source!=s){labels[i].Source=s;labels[i].Changed=clock.ElapsedMilliseconds;}return;}if(labels.Count>=128)labels.RemoveAt(0);labels.Add(new Lease{Label=label,Source=s,Changed=clock.ElapsedMilliseconds});}catch{errors++;}}
 static int GetId(object label){try{return (int)label.GetType().GetMethod("GetInstanceID",All,null,Type.EmptyTypes,null).Invoke(label,null);}catch{return 0;}}
 public static void LabelPost(object __instance){try{if(active&&!writing&&Thread.CurrentThread.ManagedThreadId==mainThread){var label=Underlying(__instance);if(__instance.GetType().FullName!="GameFont"||SafeFont(label))Register(label);}}catch{errors++;}}
 public static void TalkPost(object __instance){try{var font=Get(__instance,"TalkText");if(font!=null)Register(Underlying(font));}catch{errors++;}}
 static bool CanRender(object label,string s){try{var font=Get(label,"font");if(font==null)return false;var has=font.GetType().GetMethod("HasCharacter",All,null,new[]{typeof(char)},null);if(has==null)return false;foreach(char c in s.Distinct())if(!char.IsWhiteSpace(c)&&!(bool)has.Invoke(font,new object[]{c}))return false;return true;}catch{return false;}}
 static int cursor;
 static void Refresh(){var sw=Stopwatch.StartNew();for(int n=0;n<Math.Min(8,labels.Count)&&sw.Elapsed.TotalMilliseconds<1.2;n++){if(cursor>=labels.Count)cursor=0;var l=labels[cursor++];try{
  var v=Get(l.Label,"text") as string;if(v!=l.Source){if(Valid(v)&&!rendered.ContainsKey(v)){l.Source=v;l.Changed=clock.ElapsedMilliseconds;}else{labels.Remove(l);cursor--; }continue;}
  if(clock.ElapsedMilliseconds-l.Changed<180)continue;var spanish=Ready(l.Source);if(spanish==null){Queue(l.Source,true);continue;}if(!CanRender(l.Label,spanish))continue;
  if((Get(l.Label,"text") as string)!=l.Source)continue;writing=true;try{l.Label.GetType().GetProperty("text",All).SetValue(l.Label,spanish);if((Get(l.Label,"text") as string)==spanish){late++;applied++;labels.Remove(l);cursor--;}}finally{writing=false;}
 }catch{labels.Remove(l);cursor--;errors++;}}}
 public static void Tick(object b){try{if(stopped||b==null)return;if(!active){
  if(++ticks%10!=1)return;
  var table=Find("Lib.Text.TextMasterData");var id=Find("Lib.Text.ETextID");var talk=Find("GameTalk.TalkDispCtrl");var font=Find("GameFont");if(id==null||!id.IsEnum||Method(table,"GetText",typeof(string),id)==null||Method(talk,"SetScriptTextSprite",typeof(void),typeof(string),typeof(int),typeof(int),typeof(bool))==null||Method(font,"SetText",typeof(void),typeof(string))==null)return;
  bridge=b;var bt=b.GetType();prepare=bt.GetMethod("Prepare",new[]{typeof(string),typeof(string),typeof(string),typeof(string)});resolve=bt.GetMethod("ResolvePrepared",new[]{typeof(string),typeof(string)});read=bt.GetMethods().Single(m=>m.Name=="Read"&&m.GetParameters().Length==1);enqueue=bt.GetMethods().Single(m=>m.Name=="Enqueue"&&m.GetParameters().Length==1);if(prepare==null||resolve==null||read==null||enqueue==null)return;unitType=resolve.ReturnType;
  root=Path.GetDirectoryName(Process.GetCurrentProcess().MainModule.FileName);mainThread=Thread.CurrentThread.ManagedThreadId;harmony=new Harmony("pe.servidor.unityra.r23.typed");active=true;
  Patch(Method(table,"GetText",typeof(string),id),null,"Result");
  Patch(Method(Find("Lib.Text.TextMasterScriptableObject"),"GetText",typeof(string),id),null,"Result");
  Patch(Method(talk,"SetScriptTextSprite",typeof(void),typeof(string),typeof(int),typeof(int),typeof(bool)),"Prefix","TalkPost");
  Patch(Method(font,"SetText",typeof(void),typeof(string)),"FontPrefix","LabelPost");
  Patch(Method(font,"AddText",typeof(void),typeof(string),typeof(bool)),null,"LabelPost");
  Patch(Method(Find("SetInfomationText"),"SetText",typeof(void),typeof(string)),"Prefix","LabelPost");
  Patch(Method(Find("GamePlayer.TalkFukidasiManager"),"FukidasiStart",typeof(void),typeof(string)),"Prefix","LabelPost");
  Report("R23 typed renderer hooks="+hooks);
  new Thread(()=>{try{foreach(var dir in Directory.GetDirectories(root,"*_Data")){var aa=Path.Combine(dir,"StreamingAssets","aa");if(!Directory.Exists(aa))continue;foreach(var p in Directory.GetFiles(aa,"mastertexttable_assets_all_*.bundle",SearchOption.AllDirectories).Take(4)){if(stopped)break;foreach(var row in Tables.Read(p)){if(stopped)break;Queue(row,false);}Interlocked.Increment(ref resources);}}}catch(Exception e){Interlocked.Increment(ref errors);Report("catalog "+e.GetType().Name);}}){IsBackground=true,Priority=ThreadPriority.BelowNormal}.Start();
 }
 long now=clock.ElapsedMilliseconds;if(now-lastPump>=40){lastPump=now;Pump();Refresh();}
 if(now-lastReport>=5000){lastReport=now;Report(Summary());}
 }catch(Exception e){if(++errors<=5)Report("Tick "+e.GetType().Name);}}
 public static string Summary(){return "R23 nativo | Tablas "+resources+" | Detectados "+queued.Count+" | Enviados "+prepared+" | Capturas "+seen+" | Aplicados "+applied+" | Refrescos "+late+" | Hooks "+hooks+" | Errores "+errors;}
 public static string Augment(string s){return active?s+"\nR23 | Tabla: "+resources+" | Cola: "+prepared+"/"+queued.Count+"\nNativo: "+seen+"/"+applied+" | Hooks: "+hooks+" | Errores: "+errors:s;}
 public static void Stats(object s){if(!active||s==null)return;try{foreach(var kv in new[]{("Observed",seen),("Applied",applied),("HookMethods",hooks),("HookEvents",seen),("CaptureErrors",errors)}){var f=s.GetType().GetField(kv.Item1,All);if(f!=null)f.SetValue(s,(int)f.GetValue(s)+kv.Item2);}}catch{}}
 static void Report(string s){try{if(string.IsNullOrEmpty(root))return;var d=Path.Combine(root,"IA Traductora");Directory.CreateDirectory(d);File.AppendAllText(Path.Combine(d,"unity-r23-diagnostic.log"),DateTime.UtcNow.ToString("o")+" "+s+Environment.NewLine);}catch{}}
 public static void Stop(){stopped=true;try{typeof(Harmony).GetMethod("UnpatchSelf")?.Invoke(harmony,null);}catch{}labels.Clear();}
}
}
