// Arranque CLR optativo. Adaptación temporal del texto de presentación; no escribe binarios del juego.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading;

[assembly: AssemblyVersion("1.0.0.0")]
namespace IA.Bakin {
 public sealed class Inicio : AppDomainManager {
    Timer timer;
    Puente puente;
    object game, attachedManager;
    Func<bool> callback;
    int attachments;
    string folder;
    int inTimer;
    readonly Dictionary<string,string> runtimeHashes=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
    bool runtimeVerified;
    bool ReadRuntimeManifest(){
      string manifest=Path.Combine(folder,"runtime-manifest");
      if(!File.Exists(manifest)||new FileInfo(manifest).Length>1024)return false;
      foreach(string line in File.ReadAllLines(manifest,Encoding.ASCII)){
        var parts=line.Split('\t');
        if(parts.Length!=2||!new[]{"bakinplayer.exe","bakinengine.dll","common.dll"}.Contains(parts[0])||
           !System.Text.RegularExpressions.Regex.IsMatch(parts[1],@"^[0-9a-f]{64}$")||runtimeHashes.ContainsKey(parts[0]))return false;
        runtimeHashes.Add(parts[0],parts[1]);
      }
      return runtimeHashes.Count==3;
    }
    bool RuntimeFile(string key,string path){
      string expected;
      if(String.IsNullOrEmpty(path)||!runtimeHashes.TryGetValue(key,out expected)||
        !String.Equals(Path.GetFullPath(path),Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,key)),StringComparison.OrdinalIgnoreCase))return false;
      using(var file=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
      using(var sha=System.Security.Cryptography.SHA256.Create()){
        return String.Equals(BitConverter.ToString(sha.ComputeHash(file)).Replace("-",""),expected,StringComparison.OrdinalIgnoreCase);
      }
    }
    public override void InitializeNewDomain(AppDomainSetup setup){
        try{
          string exe=Process.GetCurrentProcess().ProcessName;
          if(!exe.Equals("bakinplayer",StringComparison.OrdinalIgnoreCase))return;
          string pointer=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,".ia-bakin-session-v4");
          if(!File.Exists(pointer))return;
          folder=File.ReadAllText(pointer,Encoding.UTF8).Trim();
          if(!Path.IsPathRooted(folder)||!File.Exists(Path.Combine(folder,"ia-session-v3")))return;
          if(!ReadRuntimeManifest()||!RuntimeFile("bakinplayer.exe",Process.GetCurrentProcess().MainModule.FileName)){
            File.WriteAllText(Path.Combine(folder,"bridge-error"),"REPRODUCTOR_HUELLA_NO_VERIFICADA");return;
          }
          File.WriteAllText(Path.Combine(folder,"bridge-pid"),Process.GetCurrentProcess().Id.ToString(System.Globalization.CultureInfo.InvariantCulture));
          File.WriteAllText(Path.Combine(folder,"bridge-boot"),"CLR_INICIO");
          // Solo afecta al proceso del reproductor. No heredar el gestor a aplicaciones ajenas.
          Environment.SetEnvironmentVariable("APPDOMAIN_MANAGER_ASM",null);
          Environment.SetEnvironmentVariable("APPDOMAIN_MANAGER_TYPE",null);
          timer=new Timer(Attach,null,80,125);
        }catch(Exception e){try{if(!String.IsNullOrEmpty(folder))File.WriteAllText(Path.Combine(folder,"bridge-error"),"INICIO_"+e.GetType().Name);}catch{} }
    }
    void Attach(object ignored){
        if(Interlocked.Exchange(ref inTimer,1)!=0)return;
        try{
            if(!File.Exists(Path.Combine(folder,"ia-session-v3"))){if(timer!=null)timer.Dispose();return;}
            var asm=AppDomain.CurrentDomain.GetAssemblies().FirstOrDefault(a=>a.GetType("Yukar.Engine.GameMain",false)!=null);
            if(asm==null)return;
            if(!runtimeVerified){
              var common=AppDomain.CurrentDomain.GetAssemblies().FirstOrDefault(a=>a.GetName().Name.Equals("common",StringComparison.OrdinalIgnoreCase));
              if(common==null)return;
              if(!RuntimeFile("bakinengine.dll",asm.Location)||!RuntimeFile("common.dll",common.Location)){
                File.WriteAllText(Path.Combine(folder,"bridge-error"),"BIBLIOTECAS_HUELLA_NO_VERIFICADA");timer.Dispose();return;
              }
              runtimeVerified=true;
            }
            Type t=asm.GetType("Yukar.Engine.GameMain",true);
            object g=t.GetProperty("instance",BindingFlags.Public|BindingFlags.Static).GetValue(null,null);
            if(g==null||t.GetField("catalog").GetValue(g)==null)return;
            object manager=t.GetField("taskManager").GetValue(g);
            if(manager==null)return;
            object gate=manager.GetType().GetField("taskListLock").GetValue(manager);
            if(gate==null)return;
            if(!Monitor.TryEnter(gate))return;
            try{
              if(!Object.ReferenceEquals(g,game)||!Object.ReferenceEquals(manager,attachedManager)||puente==null){
                if(puente!=null)puente.Deactivate();
                puente=new Puente(folder,g,t);
                callback=new Func<bool>(puente.Step);
                game=g;attachedManager=manager;
              }
              // GameMain.DoReset/unload ejecutan TaskManager.Clear incluso cuando la instancia sigue igual.
              var has=manager.GetType().GetMethod("HasTask",new[]{typeof(Func<bool>)});
              if(has==null||has.ReturnType!=typeof(bool))throw new MissingMethodException("HasTask");
              if(!puente.Faulted&&!(bool)has.Invoke(manager,new object[]{callback})){
                t.GetMethod("pushTask",new[]{typeof(string),typeof(Func<bool>)}).Invoke(g,new object[]{"IA.Traductora.Literales",callback});
                File.WriteAllText(Path.Combine(folder,"bridge-attach"),(++attachments).ToString(System.Globalization.CultureInfo.InvariantCulture));
                File.WriteAllText(Path.Combine(folder,"bridge-boot"),"CLR_TAREA");
              }
            }finally{Monitor.Exit(gate);}
        }catch(Exception e){ try{File.WriteAllText(Path.Combine(folder,"bridge-error"),"ADJUNTAR_"+e.GetType().Name);}catch{} }
        finally{Interlocked.Exchange(ref inTimer,0);}
    }
 }
 sealed class Puente {
    sealed class Campo {
      public object Command, Slot;
      public FieldInfo Direct;
      public int Index, Count, Id;
      public string Kind, Source, Last;
      public bool Visual, High, Answered, Foreground;
    }
    readonly string folder;
    readonly object game;
    readonly Type gameType;
    readonly Dictionary<object,Campo> seen=new Dictionary<object,Campo>();
    readonly HashSet<object> visited=new HashSet<object>();
    readonly HashSet<object> bloqueados=new HashSet<object>();
    readonly Dictionary<int,Campo> fields=new Dictionary<int,Campo>();
    readonly Dictionary<object,Dictionary<FieldInfo,Campo>> directSeen=new Dictionary<object,Dictionary<FieldInfo,Campo>>();
    readonly Dictionary<string,string> layoutTranslations=new Dictionary<string,string>(StringComparer.Ordinal);
    readonly Dictionary<string,string> visualTranslations=new Dictionary<string,string>(StringComparer.Ordinal);
    readonly HashSet<string> visualRequests=new HashSet<string>(StringComparer.Ordinal);
    readonly HashSet<string> visualOutputs=new HashSet<string>(StringComparer.Ordinal);
    readonly HashSet<string> visualTerminal=new HashSet<string>(StringComparer.Ordinal);
    readonly Dictionary<string,string> exactTranslations=new Dictionary<string,string>(StringComparer.Ordinal);
    readonly HashSet<string> exactOutputs=new HashSet<string>(StringComparer.Ordinal);
    readonly Dictionary<string,int> foregroundIds=new Dictionary<string,int>(StringComparer.Ordinal);
    readonly Dictionary<string,string> startupHashes=new Dictionary<string,string>(StringComparer.Ordinal);
    readonly Dictionary<string,string> counterOne=new Dictionary<string,string>(StringComparer.Ordinal);
    readonly Dictionary<string,string> counterMany=new Dictionary<string,string>(StringComparer.Ordinal);
    // Solo traducciones exactas de presentación, compartidas entre hilos de
    // dibujo. La reflexión y las solicitudes permanecen en el hilo del juego.
    sealed class DrawObservation {public int Hits;public readonly long First;public long Last;public DrawObservation(){First=Last=Stopwatch.GetTimestamp();}}
    readonly ConcurrentDictionary<string,string> drawResolved=new ConcurrentDictionary<string,string>(StringComparer.Ordinal);
    readonly ConcurrentDictionary<string,DrawObservation> drawObserved=new ConcurrentDictionary<string,DrawObservation>(StringComparer.Ordinal);
    readonly ConcurrentDictionary<string,byte> drawQueued=new ConcurrentDictionary<string,byte>(StringComparer.Ordinal);
    readonly HashSet<string> entryPreKeys=new HashSet<string>(StringComparer.Ordinal);
    readonly HashSet<string> drawNoFit=new HashSet<string>(StringComparer.Ordinal);
    int drawRequests, drawDynamic, drawCounterParts, drawStatus, shortCacheBlocked, shortAnswersBlocked;
    readonly Dictionary<string,string> startupChoices=new Dictionary<string,string>(StringComparer.Ordinal);
    readonly Dictionary<string,string> startupLabels=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
    readonly HashSet<string> startupOutputs=new HashSet<string>(StringComparer.Ordinal);
    readonly HashSet<string> preUIKeys=new HashSet<string>(StringComparer.Ordinal);
    int ownerThread, preMessages, preChoices, preUI, preMiss, preTimeout, preCache, preRuns;
    int aliases, dynamicRequests, dynamicApplied, namesApplied, drawApplied;
    bool inNative, loadedCache;
    public bool OnOwner {get {return active&&!Faulted&&Thread.CurrentThread.ManagedThreadId==ownerThread;}}
    void LoadStartup(){
      if(loadedCache)return;loadedCache=true;
      try{
        var file=Path.Combine(folder,"presentation-cache");
        if(!File.Exists(file)||new FileInfo(file).Length>24*1024*1024)return;
        foreach(string row in File.ReadLines(file,Encoding.ASCII)){
          string[] a=row.Split('\t');if(a.Length!=3||startupHashes.Count+startupLabels.Count>=100000)continue;
          string dst=Dec(a[2]);if(String.IsNullOrWhiteSpace(dst)||dst.Length>2400||dst.IndexOf('\0')>=0)continue;
          if(a[0]=="K"&&a[1].Length==64)startupHashes[a[1]]=dst;
          else if(a[0]=="D")startupLabels[Dec(a[1])]=dst;
          else if(a[0]=="C")startupChoices[Dec(a[1])]=dst;
          else if(a[0]=="U1"){counterOne[Dec(a[1])]=dst;continue;}
          else if(a[0]=="UN"){counterMany[Dec(a[1])]=dst;continue;}
          else continue;
          startupOutputs.Add(Normal(dst));
        }
      }catch{}
    }
    static bool Japanese(string s){return !String.IsNullOrEmpty(s)&&System.Text.RegularExpressions.Regex.IsMatch(s,@"[ぁ-ヿ一-鿿]");}
    static bool PlainCache(string s){return !String.IsNullOrWhiteSpace(s)&&s.Length<=2400&&s.IndexOfAny(new[]{'\\','[',']','{','}','<','>','%','$','\0'})<0;}
    static bool JaFragment(string role,string text){
      if(role!="dialogue"||String.IsNullOrEmpty(text))return false;
      string q=text.Trim();return Japanese(q)&&(q.Length>=12||(q.Length>=8&&q.Length<=800&&q.IndexOfAny(new[]{'\\','[',']','{','}','<','>','%','$','@','=','|','^','\0','\r','\n','\t'})<0&&
        System.Text.RegularExpressions.Regex.IsMatch(q,@"(?:では|には|とは|へは|から|ので|けれど|けど|ため|より|まで|ながら|が|を|に|へ|と|や|の|も|は|て|し|、)$")));
    }
    static string HashKey(string role,string text){
      using(var sha=System.Security.Cryptography.SHA256.Create()){
        return BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes((JaFragment(role,text)?"n3/opus-4.8-dialogue/":"n3/opus-4.6/")+role+"\0"+text))).Replace("-","").ToLowerInvariant();
      }
    }
    static readonly System.Text.RegularExpressions.Regex CoverageControls=new System.Text.RegularExpressions.Regex(@"\\[A-Za-z]{1,12}\[[^\]\r\n]{0,120}\]|\\[A-Za-z]|<[^<>\r\n]{1,120}>|\{[^{}\r\n]{1,120}\}");
    static readonly System.Text.RegularExpressions.Regex CoverageJA=new System.Text.RegularExpressions.Regex(@"[ぁ-ヿ㐀-鿿豈-﫿ｦ-ﾟ々〆]");
    static readonly System.Text.RegularExpressions.Regex CoverageWords=new System.Text.RegularExpressions.Regex(@"[A-Za-zÀ-ÖØ-öø-ÿ]+");
    internal static bool Truncated(string role,string src,string dst){
      if(role=="name"||!Japanese(src)||String.IsNullOrEmpty(dst)||src==dst)return false;
      string raw=CoverageControls.Replace(src,""),target=CoverageControls.Replace(dst,"");
      int count=CoverageJA.Matches(raw).Count-CoverageJA.Matches(target).Count;
      if(count<12)return false;
      var words=CoverageWords.Matches(target);
      string greeting=String.Join(" ",words.Cast<System.Text.RegularExpressions.Match>().Select(m=>m.Value).ToArray());
      return count>=12&&System.Text.RegularExpressions.Regex.IsMatch(greeting,@"^(?:hola|s[ií]|no|gracias|adi[oó]s|vale|bien|buenos d[ií]as|buenas (?:tardes|noches))$",System.Text.RegularExpressions.RegexOptions.IgnoreCase)||
        count>=18&&words.Count<=2||count>=32&&words.Count<=3||count>=52&&words.Count<=5;
    }
    static readonly System.Text.RegularExpressions.Regex StatPattern=new System.Text.RegularExpressions.Regex(@"^([ぁ-ヿ一-鿿々〆ヶー・][ぁ-ヿ一-鿿々〆ヶー・ ]{1,39})\s*:\s*([+-]?[0-9]+(?:[.,][0-9]+)?%?)$");
    static readonly System.Text.RegularExpressions.Regex NumberPattern=new System.Text.RegularExpressions.Regex(@"^[+-]?[0-9０-９]+$");
    static string StatLabel(string src){
      if(String.IsNullOrWhiteSpace(src)||src.Length>80)return null;
      var m=StatPattern.Match(src.Trim().Normalize(NormalizationForm.FormKC));return m.Success?m.Groups[1].Value.Trim():null;
    }
    static bool ProgressLabel(string src){return !String.IsNullOrEmpty(src)&&src.Trim().EndsWith("進行度",StringComparison.Ordinal)&&src.Trim().Length>3;}
    static bool ProgressWrong(string src,string dst){
      return ProgressLabel(src)&&!Japanese(dst)&&!System.Text.RegularExpressions.Regex.IsMatch(dst??"",@"progres|avance|grado|nivel",System.Text.RegularExpressions.RegexOptions.IgnoreCase);
    }
    static string CompactProgress(string src,string dst){
      if(!ProgressLabel(src)||String.IsNullOrEmpty(dst))return dst;
      return System.Text.RegularExpressions.Regex.Replace(dst.Trim(),@"^(?:el |la )?(?:progreso|avance) (?:de la |del |de los |de las |de )","Avance de ",System.Text.RegularExpressions.RegexOptions.IgnoreCase).TrimEnd('.');
    }
    string ComposeStat(string src,string dst){
      if(String.IsNullOrEmpty(dst)||Japanese(dst)||!PlainCache(dst))return src;
      var m=StatPattern.Match(src.Trim().Normalize(NormalizationForm.FormKC));
      if(!m.Success||ProgressWrong(m.Groups[1].Value,dst))return src;
      return src.Replace(src.Trim(),CompactProgress(m.Groups[1].Value,dst).Trim().TrimEnd(':')+": "+m.Groups[2].Value);
    }
    // Una unidad separada de un número es texto de interfaz, no un kanji aislado
    // de diálogo. Solo usar la pareja adyacente y preservar el número.
    public string CounterPart(string previous,string src,bool compact){
      if(String.IsNullOrWhiteSpace(previous)||String.IsNullOrWhiteSpace(src)||!NumberPattern.IsMatch(previous.Trim()))return src;
      long n;string unit=src.Trim().Normalize(NormalizationForm.FormKC),dst;
      if(!Int64.TryParse(previous.Trim().Normalize(NormalizationForm.FormKC),out n)||
        !((n==1||n==-1)?counterOne:counterMany).TryGetValue(unit,out dst))return src;
      if(compact){if(unit=="人")dst="pers.";else if(unit=="回")dst="v.";}
      return src.Replace(src.Trim()," "+dst);
    }
    [ThreadStatic] static string lastDrawNumber;
    [ThreadStatic] static long lastDrawNumberTime;
    public string FixedNumeric(string src){
      if(String.IsNullOrWhiteSpace(src)||src.Length>80||!PlainCache(src))return src;
      string label=src.Trim(),norm=label.Normalize(NormalizationForm.FormKC),dst;
      var m=System.Text.RegularExpressions.Regex.Match(norm,@"^([+-]?[0-9]+)\s*([ぁ-ヿ一-鿿]+)$");
      long n;
      if(m.Success&&Int64.TryParse(m.Groups[1].Value,out n)&&
         ((n==1||n==-1)?counterOne:counterMany).TryGetValue(m.Groups[2].Value,out dst))
        return src.Replace(label,m.Groups[1].Value+" "+dst);
      string key=StatLabel(src);
      if(key!=null&&(startupLabels.TryGetValue(key,out dst)||drawResolved.TryGetValue(key,out dst)))
        return ComposeStat(src,dst);
      m=System.Text.RegularExpressions.Regex.Match(norm,@"^([^:]+):\s*([+-]?[0-9]+(?:[.,][0-9]+)?%?)$");
      if(m.Success&&startupLabels.TryGetValue(m.Groups[1].Value.Trim(),out dst)&&!Japanese(dst))
        return src.Replace(label,dst+": "+m.Groups[2].Value);
      return src;
    }
    // Una etiqueta observada al dibujar tiene que permanecer estable; no
    // solicitar cada prefijo de mecanografía ni sustituir trozos de palabras.
    static bool DrawCandidate(string src){
      if(String.IsNullOrWhiteSpace(src)||src.Length<2||src.Length>28||!PlainCache(src)||!Japanese(src))return false;
      if(!System.Text.RegularExpressions.Regex.IsMatch(src,@"^[ぁ-ヿ一-鿿々〆ヶー・ 　0-9０-９:：()（）+＋\-]+$"))return false;
      return !System.Text.RegularExpressions.Regex.IsMatch(src.Trim(),@"(?:です|ます|でした|ました|だろう|ください|なの|かな|でしょう|している|してる|だよ|だね)$");
    }
    void ObserveDraw(string src){
      if(!DrawCandidate(src)||drawQueued.Count>=1200||drawQueued.ContainsKey(src))return;
      DrawObservation obs;
      if(!drawObserved.TryGetValue(src,out obs)){
        if(drawObserved.Count>=384)return;
        obs=drawObserved.GetOrAdd(src,k=>new DrawObservation());
      }
      Interlocked.Increment(ref obs.Hits);Interlocked.Exchange(ref obs.Last,Stopwatch.GetTimestamp());
    }
    void DrainDraw(StringBuilder b){
      int count=0,pruned=0;long now=Stopwatch.GetTimestamp();
      foreach(var pair in drawObserved){
        if(count>=12)break;
        long last=Interlocked.Read(ref pair.Value.Last);
        DrawObservation removed;
        if((now-last)*1000/Stopwatch.Frequency>2500&&pruned<32){drawObserved.TryRemove(pair.Key,out removed);pruned++;continue;}
        if(pair.Value.Hits<6||(last-pair.Value.First)*1000/Stopwatch.Frequency<500||(now-last)*1000/Stopwatch.Frequency>500)continue;
        if(!drawObserved.TryRemove(pair.Key,out removed)||!drawQueued.TryAdd(pair.Key,0))continue;
        string dst=VisualText("layout",pair.Key,b);
        ResolveDraw(pair.Key,dst);
        drawRequests++;count++;
      }
    }
    void ResolveDraw(string src,string dst){
      if(String.IsNullOrEmpty(dst)||Japanese(dst)||src==dst||!DrawCandidate(src)||ProgressWrong(src,dst))return;
      dst=CompactProgress(src,dst);
      if(dst.Length>Math.Max(24,src.Length*4)){if(drawNoFit.Count<6000)drawNoFit.Add(src);return;}
      if(drawResolved.Count<6000)drawResolved[src]=dst;
    }
    public string BeforeEntry(string src){
      if(!OnOwner||String.IsNullOrEmpty(src))return src;
      string cached=Cached("dialogue",src);if(cached!=null)return cached;
      // Algunos reproductores construyen directamente MessageEntry, sin
      // pasar por ReadMessage. Una espera corta SOLO en un bloque nuevo.
      if(Japanese(src)&&src.Length>=12&&src.Length<=2400&&(src.Contains("\n")||src.Contains(@"\n"))&&entryPreKeys.Count<12000&&entryPreKeys.Add(src))
        return Before("dialogue",new[]{src},500)[0];
      return DynamicUI("dialogue",src);
    }
    string Cached(string role,string src){
      if(String.IsNullOrWhiteSpace(src)||src.Length>2400)return src;
      string exact=role+"\0"+src,key=PlainCache(src)?VisualKey(role,src):exact,dst;
      if(role!="name"){string numeric=FixedNumeric(src);if(numeric!=src)return numeric;}
      // Un literal de UI verificado tiene prioridad sobre una traducción OPUS antigua.
      if((role=="choice"||role=="layout"||role=="glossary")&&startupChoices.TryGetValue(src.Trim(),out dst))return src.Replace(src.Trim(),dst);
      if(role!="name"&&Japanese(src)&&startupLabels.TryGetValue(src.Trim(),out dst)&&!Japanese(dst))
        return src.Trim()==src?dst:src.Replace(src.Trim(),dst);
      if(exactTranslations.TryGetValue(exact,out dst)&&!Truncated(role,src,dst))return dst;
      if((!Japanese(src)&&exactOutputs.Contains(exact))||visualTerminal.Contains(key))return src;
      if(!PlainCache(src))return null;
      if(visualTranslations.TryGetValue(key,out dst)&&!Truncated(role,src,dst))return dst;
      if((!Japanese(src)&&visualOutputs.Contains(key))||visualTerminal.Contains(key))return src;
      if(!PlainCache(src))return null;
      if((role=="layout"||role=="glossary"||role=="choice"||role=="dialogue")&&startupLabels.TryGetValue(src.Trim(),out dst)){
        if(src==dst)return src;
        RememberVisual(role,src,dst);preCache++;return dst;
      }
      string norm=Normal(src);
      if(!Japanese(src)&&startupOutputs.Contains(norm))return src;
      string[] roles=(role=="name"||JaFragment(role,src))?new[]{role}:Japanese(src)?new[]{role,"layout","glossary","choice","dialogue"}.Distinct().ToArray():role=="layout"||role=="glossary"?new[]{role,role=="layout"?"glossary":"layout"}:new[]{role};
      foreach(string r in roles){
        if(!startupHashes.TryGetValue(HashKey(r,src),out dst)&&
           (norm==src||!startupHashes.TryGetValue(HashKey(r,norm),out dst)))continue;
        if(Truncated(role,src,dst)){shortCacheBlocked++;continue;}
        if(!PlainCache(dst)||ProgressWrong(src,dst)||dst.Length>Math.Max(50,src.Length*(System.Text.RegularExpressions.Regex.IsMatch(src,@"[ぁ-ヿ一-鿿]")?4:2)+16))continue;
        RememberVisual(role,src,dst);preCache++;return dst;
      }
      if(role!="name"&&!JaFragment(role,src)&&(visualTranslations.TryGetValue(VisualKey("layout",src),out dst)||visualTranslations.TryGetValue(VisualKey("glossary",src),out dst)||
         (Japanese(src)&&(visualTranslations.TryGetValue(VisualKey("name",src),out dst)||visualTranslations.TryGetValue(VisualKey("choice",src),out dst)||visualTranslations.TryGetValue(VisualKey("dialogue",src),out dst))))&&!Truncated(role,src,dst))return dst;
      return null;
    }
    // Entrada en la ruta de presentación ANTES del parser del motor.
    // En memoria no hay espera. Una falta nueva tiene una sola espera acotada por lote.
    public string[] Before(string role,string[] src,int budget){
      if(!OnOwner||inNative||src==null||src.Length==0||src.Length>64)return src;
      inNative=true;try{
        var result=(string[])src.Clone();var pending=new List<int>();var b=new StringBuilder();var ack=new StringBuilder();
        Apply(ack,true);Send(ack);
        for(int i=0;i<src.Length;i++){
          string raw=src[i],dst=Cached(role,raw);
          if(dst!=null){result[i]=dst;continue;}
          if(String.IsNullOrWhiteSpace(raw)||raw.Length>2400||raw=="CANCEL_BRANCH")continue;
          string key=VisualKey(role,raw);int id;
          if(!PlainCache(raw))key=role+"\0"+raw;
          if(foregroundIds.TryGetValue(key,out id)){}
          else if(visualRequests.Count<60000&&fields.Count<160000){
            id=Interlocked.Increment(ref sequence);foregroundIds[key]=id;visualRequests.Add(key);
            fields.Add(id,new Campo{Id=id,Kind=role,Source=raw,Visual=true,Foreground=true});
            b.Append("F\t").Append(id).Append('\t').Append(role).Append('\t').Append(Enc(raw)).Append('\n');
          }else continue;
          pending.Add(i);
        }
        SendFront(b);
        if(pending.Count>0){
          var timer=Stopwatch.StartNew();
          do{
            ack.Length=0;Apply(ack,true);Send(ack);
            for(int i=pending.Count-1;i>=0;i--){
              int at=pending[i];string v=Cached(role,src[at]);
              if(v!=null){result[at]=v;pending.RemoveAt(i);}
            }
            if(pending.Count==0||timer.ElapsedMilliseconds>=budget)break;
            Thread.Sleep(12);
          }while(File.Exists(Path.Combine(folder,"ia-session-v3")));
          if(pending.Count>0){preMiss+=pending.Count;preTimeout++;}
        }
        for(int i=0;i<src.Length;i++)if(result[i]!=src[i]){
          if(role=="choice")preChoices++;else if(role=="dialogue")preMessages++;else if(preUIKeys.Add(VisualKey(role,src[i])))preUI++;
        }
        return result;
      }catch{return src;}finally{inNative=false;}
    }
    static readonly HashSet<string> configValues=new HashSet<string>(("通常 速い 遅い 瞬時 普通 最速 最遅 一瞬 記憶する 記憶しない 記憶 無効にする 有効にする 無効 有効 反転 逆 逆転 標準 オン オフ する しない").Split(' '),StringComparer.Ordinal);
    public string FixedConfig(string src){
      if(!OnOwner||String.IsNullOrWhiteSpace(src))return src;
      string label=src.Trim(),dst;
      if(configValues.Contains(label)&&startupLabels.TryGetValue(label,out dst)&&!Japanese(dst)){
        if(preUIKeys.Add("config:"+label))dynamicApplied++;
        return src.Replace(label,dst);
      }
      return src;
    }
    string FixedFragments(string role,string src){
      if(role=="name"||!PlainCache(src)||!Japanese(src)||!System.Text.RegularExpressions.Regex.IsMatch(src,@"[A-Za-zÀ-ÿ]"))return src;
      // No reemplazar subcadenas dentro de palabras japonesas: solo tramos completos
      // del texto compuesto que ya llegó a presentación.
      string value=System.Text.RegularExpressions.Regex.Replace(src,@"[ぁ-ヿ一-鿿々〆ヶー]+",m=>{
        string dst;return startupLabels.TryGetValue(m.Value,out dst)&&!Japanese(dst)?dst:m.Value;
      });
      if(value!=src&&src.Contains("主人公"))value=System.Text.RegularExpressions.Regex.Replace(value,@"(?<=Protagonista)(?=[¿¡A-Za-zÀ-ÿ])",", ");
      return value;
    }
    // Última ruta nativa de dibujo. Sin esperas, sin cambios de geometría ni de objetos de juego.
    // El diccionario de arranque se publica antes de instalar los hooks y nunca se modifica.
    public string DrawLiteral(string src){
      if(!active||Faulted||String.IsNullOrWhiteSpace(src)||src.Length>160)return src;
      try{
        string label=src.Trim(),dst;
        if(NumberPattern.IsMatch(label)){
          lastDrawNumber=label;lastDrawNumberTime=Stopwatch.GetTimestamp();return src;
        }
        string prior=lastDrawNumber;long priorTime=lastDrawNumberTime;lastDrawNumber=null;
        if(!Japanese(src))return src;
        if(prior!=null&&(Stopwatch.GetTimestamp()-priorTime)*1000/Stopwatch.Frequency<=120){
          string part=CounterPart(prior,src,true);
          if(part!=src){Interlocked.Increment(ref drawCounterParts);Interlocked.Increment(ref drawApplied);return part;}
        }
        string numeric=FixedNumeric(src);
        if(numeric!=src){if(StatLabel(src)!=null)Interlocked.Increment(ref drawStatus);Interlocked.Increment(ref drawApplied);return numeric;}
        string stat=StatLabel(src);
        if(stat!=null){ObserveDraw(stat);return src;}
        if(drawResolved.TryGetValue(src,out dst)&&!Japanese(dst)&&!Truncated("layout",src,dst)){
          Interlocked.Increment(ref drawApplied);Interlocked.Increment(ref drawDynamic);return dst;
        }
        if(startupLabels.TryGetValue(label,out dst)&&!Japanese(dst)){
          if(src!=dst)Interlocked.Increment(ref drawApplied);
          return src.Replace(label,dst);
        }
        // Indicadores compuestos ya formateados: solo fragmentos conocidos, no comandos,
        // texto parcial de mecanografía, identificadores ni secuencias desconocidas.
        if(!PlainCache(src)||!System.Text.RegularExpressions.Regex.IsMatch(src,@"\b(?:Lv|HP|MP)\s*\d+",System.Text.RegularExpressions.RegexOptions.IgnoreCase)){ObserveDraw(src);return src;}
        string v=System.Text.RegularExpressions.Regex.Replace(src,@"[ぁ-ヿ一-鿿々〆ヶー]+",m=>{
          string tr;return startupLabels.TryGetValue(m.Value,out tr)&&!Japanese(tr)?tr:m.Value;
        });
        if(v!=src){Interlocked.Increment(ref drawApplied);return v;}
      }catch{}
      return src;
    }
    public string KnownUI(string src){
      if(!OnOwner||!PlainCache(src))return src;
      try{string dst=Cached("layout",src);if(dst!=null&&dst!=src){if(preUIKeys.Add(VisualKey("layout",src)))preUI++;return dst;}}catch{}
      return src;
    }
    // No esperar a OPUS en cada fotograma: los campos de inventario/combate se
    // solicitan una vez, con prioridad visual, y se aplican cuando la respuesta llega.
    public string DynamicUI(string role,string src){
      if(!OnOwner||String.IsNullOrWhiteSpace(src)||src.Length>2400)return src;
      try{
        string fixedValue=role=="layout"?FixedConfig(src):src;
        if(fixedValue!=src)return fixedValue;
        string fragment=FixedFragments(role,src);
        if(fragment!=src&&!Japanese(fragment)){if(preUIKeys.Add("mixed:"+src))dynamicApplied++;return fragment;}
        string dst=Cached(role,src);
        if(dst==null&&role=="layout"){
          string stat=StatLabel(src);
          if(stat!=null){
            var report=new StringBuilder();string tr=VisualText(role,stat,report);
            if(report.Length>0){Send(report);dynamicRequests++;}
            if(tr!=null){string composed=ComposeStat(src,tr);if(composed!=src)return composed;}
            return src;
          }
        }
        if(dst==null&&Japanese(src)){
          var b=new StringBuilder();dst=VisualText(role,src,b);
          if(b.Length>0){Send(b);dynamicRequests++;}
        }
        if(dst!=null&&dst!=src){
          if(preUIKeys.Add(VisualKey("dyn:"+role,src))){dynamicApplied++;if(role=="name")namesApplied++;}
          return dst;
        }
      }catch{}
      return src;
    }
    void Alias(string role,string src,StringBuilder b){
      if(!Japanese(src)||!PlainCache(src)||src.Length>160)return;
      string dst=Cached(role,src);if(dst!=null)return;
      string key=VisualKey(role,src);if(visualRequests.Count>=60000||fields.Count>=160000||!visualRequests.Add(key))return;
      int id=Interlocked.Increment(ref sequence);fields.Add(id,new Campo{Id=id,Kind=role,Source=src,Visual=true});
      b.Append("P\t").Append(id).Append('\t').Append(role).Append('\t').Append(Enc(src)).Append('\n');aliases++;
    }
    public void Modal(){
      if(!OnOwner||liveView==null||inNative)return;
      try{var b=new StringBuilder();Apply(b,true);liveView.Update((role,src)=>VisualText(role,src,b),layoutTranslations,true);Send(b);}catch{}
    }
    public void RunnerStart(object runner){
      if(!OnOwner||runner==null)return;
      try{var b=new StringBuilder();PrefetchRunner(runner,b,true);SendFront(b);preRuns++;}catch{}
    }
    void PresentStats(StringBuilder b){
      b.Append("DRAW\t").Append(drawApplied).Append('\t').Append(drawRequests).Append('\t').Append(drawDynamic).Append('\t').Append(drawNoFit.Count).Append('\n');
      b.Append("QUALITY\t").Append(shortCacheBlocked).Append('\t').Append(shortAnswersBlocked).Append('\t').Append(drawCounterParts).Append('\t').Append(drawStatus).Append('\n');
      b.Append("DYNAMIC\t").Append(aliases).Append('\t').Append(dynamicRequests).Append('\t').Append(dynamicApplied).Append('\t').Append(namesApplied).Append('\n');
      b.Append("PRE\t").Append(preMessages).Append('\t').Append(preChoices).Append('\t').Append(preUI).Append('\t').Append(preMiss).Append('\t').Append(preTimeout).Append('\t').Append(preCache).Append('\t').Append(preRuns).Append('\n');
    }
    BakinVisible liveView;
    static string Normal(string text){return System.Text.RegularExpressions.Regex.Replace(text.Replace('“','"').Replace('”','"').Replace('’','\''),@"\s+"," ").Trim();}
    static string VisualKey(string role,string text){return role+"\0"+Normal(text);}
    void RememberVisual(string role,string src,string dst){
      if(visualTranslations.Count>60000||Truncated(role,src,dst))return;
      exactTranslations[role+"\0"+src]=dst;exactOutputs.Add(role+"\0"+dst);
      visualTranslations[VisualKey(role,src)]=dst;
      if(!Japanese(dst)){
        visualOutputs.Add(VisualKey(role,dst));
        if(role!="dialogue")ResolveDraw(src,dst);
      }
      if((role=="glossary"||role=="layout")&&src.IndexOfAny(new[]{'\\','[',']','{','}'})<0&&dst.IndexOfAny(new[]{'\\','[',']','{','}'})<0)layoutTranslations[src]=dst;
    }
    string VisualText(string role,string src,StringBuilder b){
      if(String.IsNullOrWhiteSpace(src)||src.Length>2400)return null;
      string key=VisualKey(role,src),dst;
      dst=Cached(role,src);if(dst!=null)return dst==src?null:dst;
      if(!JaFragment(role,src)&&(role=="layout"||role=="choice"||role=="dialogue")&&(layoutTranslations.TryGetValue(src,out dst)||visualTranslations.TryGetValue(VisualKey("layout",src),out dst)||visualTranslations.TryGetValue(VisualKey("glossary",src),out dst))&&!Truncated(role,src,dst))return dst;
      if((!Japanese(src)&&visualOutputs.Contains(key))||visualRequests.Count>=60000||!visualRequests.Add(key))return null;
      int id=Interlocked.Increment(ref sequence);
      fields.Add(id,new Campo{Id=id,Kind=role,Source=src,Visual=true});
      b.Append("V\t").Append(id).Append('\t').Append(role).Append('\t').Append(Enc(src)).Append('\n');
      return null;
    }
    Type layoutType, menuType, glossaryType;
    MethodInfo layoutsList;
    int layoutFields, glossaryFields, layoutApplied, glossaryApplied, renderApplied, descriptions, descriptionApplied;
    static readonly string[] glossaryNames=("innOK innCancel notEnoughMoney buy sell shopCancel tradeComplete sellComplete noItem expendableItem valuableItem weapon attackPower armor defense shield evasion head accessory legs holdNum item skill equipment status save exit use throwaway level ailments normal poison dead skillUser noSkill noCast equipTarget removeItem nothing noSaveData showStatus power vitarity magic speed exp levelGrowthRate nextLevel gameover close decide moveCursor changeCharacter changeSetting saved notFoundCast notFoundItem notFoundSkill askOverwrite askExitGame yes no message_moment message_fast message_normal message_slow config_memory config_not_memory battle_result bgm se message_speed cursor_position restore_defaults config elementAttackPower money playTime saveData autoSave inventoryFull inventoryWitchItemThrowAway inventoryAllOfStackThrowAway inventoryAbandonItem inventoryFullRemoveEquip whoUseItOn shopDecide shopBack member dictionary map member_party member_other hp mp dexterity skillCostStr shopElement shopCategory itemRange0 skillTotal battle_attacktarget battle_target battle_wait battle_sleep battle_paralysis battle_critical battle_guard battle_charge battle_attack battle_skill battle_item battle_start battle_start_single battle_win battle_lose battle_escape battle_get_money battle_get_item battle_get_exp battle_levelup battle_player_first_attack battle_monster_first_attack battle_use_capture_item battle_capture_success battle_capture_failed battle_escape_command battle_cancel battle_miss battle_back battle_result_continue battle_change_battle battle_nochange_battle battle_change_battle_continue battle_change_enemy_trainer battle_enter_target battle_change_stray_enemy battle_enemy_escape battle_poison battle_confusion battle_fascination battle_recover_sleep battle_recover_paralysis battle_recover_poison battle_recover_fascination battle_recover_confusion battle_recover_dead battle_escape_failed battle_lv battle_exp battle_condition7 battle_condition8 battle_recover_condition7 battle_recover_condition8 terrain_cond_0 terrain_cond_1 terrain_cond_2 terrain_cond_3 terrain_cond_4 terrain_cond_5 terrain_cond_6 terrain_cond_7 terrain_cond_8 battle_skill_failed change_member_party_to_reserve change_member_reserve_to_party battle_positiontarget").Split(' ');
    readonly Queue<object> scripts=new Queue<object>();
    readonly Dictionary<object,Tuple<object,int>> runnerWindows=new Dictionary<object,Tuple<object,int>>();
    readonly Queue<Tuple<Campo,string>> deferred=new Queue<Tuple<Campo,string>>();
    MethodInfo genericList;
    int aheadRequests, aheadHits;
    readonly HashSet<object> queued=new HashSet<object>();
    readonly UTF8Encoding utf=new UTF8Encoding(false,true);
    object cat, scanScript;
    IList scanCommands;
    FieldInfo commands, attrList, commandType, value, intValue, loading;
    MethodInfo listScripts;
    string phase="catalogo";
    Type stringType,intType;
    long pos;
    int scanIndex, tick, inspected;
    public bool Faulted {get; private set;}
    bool ready, active=true, scanned=false, needDisplay=true;
    static int sequence;
    public Puente(string path,object g,Type gt){folder=path;game=g;gameType=gt;}
    public void Deactivate(){active=false;}
    void SendFront(StringBuilder b){if(b.Length==0)return;using(var f=new FileStream(Path.Combine(folder,"foreground-requests"),FileMode.Append,FileAccess.Write,FileShare.ReadWrite)){var a=utf.GetBytes(b.ToString());f.Write(a,0,a.Length);}}
    void Send(StringBuilder b){if(b.Length==0)return;using(var f=new FileStream(Path.Combine(folder,"requests"),FileMode.Append,FileAccess.Write,FileShare.ReadWrite)){var a=utf.GetBytes(b.ToString());f.Write(a,0,a.Length);}}
    static string Enc(string s){return Convert.ToBase64String(Encoding.UTF8.GetBytes(s));}
    string Dec(string s){return utf.GetString(Convert.FromBase64String(s));}
    bool Setup(){
        cat=gameType.GetField("catalog").GetValue(game);
        if(cat==null)return false;
        // El catálogo localizado vive en el reproductor; Script está definido en la biblioteca de su clase base.
        phase="base";
        Type catalog=cat.GetType();
        while(catalog!=null && catalog.FullName!="Yukar.Common.Catalog")catalog=catalog.BaseType;
        if(catalog==null)throw new TypeLoadException("Catalog");
        loading=catalog.GetField("isLoading",BindingFlags.Public|BindingFlags.Static|BindingFlags.Instance);
        if(IsLoading())return false;
        phase="tipos";
        Type sc=catalog.Assembly.GetType("Yukar.Common.Rom.Script",true);
        Type cmd=sc.GetNestedType("Command",BindingFlags.Public),str=sc.GetNestedType("StringAttr",BindingFlags.Public),num=sc.GetNestedType("IntAttr",BindingFlags.Public);
        if(cmd==null||str==null||num==null)throw new TypeLoadException("Script");
        commands=sc.GetField("commands");attrList=cmd.GetField("attrList");commandType=cmd.GetField("type");
        value=str.GetField("value");intValue=num.GetField("value");stringType=str;intType=num;
        if(commands==null||attrList==null||commandType==null||value==null||intValue==null||value.FieldType!=typeof(string)||intValue.FieldType!=typeof(int))throw new MissingFieldException("Script");
        phase="lista";
        var m=catalog.GetMethods(BindingFlags.Public|BindingFlags.Instance).Single(x=>x.Name=="getFilteredItemList"&&x.IsGenericMethodDefinition&&x.GetGenericArguments().Length==1&&x.GetParameters().Length==0);
        genericList=m;listScripts=m.MakeGenericMethod(sc);
        layoutType=catalog.Assembly.GetType("Yukar.Common.Rom.LayoutProperties",false);
        Type ms=catalog.Assembly.GetType("Yukar.Common.Rom.MenuSettings",false);
        menuType=ms==null?null:ms.GetNestedType("MenuItem",BindingFlags.Public|BindingFlags.NonPublic);
        Type gs=catalog.Assembly.GetType("Yukar.Common.Rom.GameSettings",false);
        glossaryType=gs==null?null:gs.GetNestedType("Glossary",BindingFlags.Public|BindingFlags.NonPublic);
        layoutsList=layoutType==null?null:m.MakeGenericMethod(layoutType);
        Refresh();
        File.WriteAllText(Path.Combine(folder,"bridge-contract"),"BASE_CATALOGO:"+catalog.Assembly.GetName().Name+";SCRIPT:"+sc.Assembly.GetName().Name);
        if(liveView==null)liveView=new BakinVisible(game,gameType);needDisplay=true;ready=true;
        LoadStartup();BakinPresentation.Install(this,gameType.Assembly,folder);var msg=new StringBuilder("READY\n");msg.Append("CAT\t").Append(queued.Count).Append('\n');Send(msg);
        return true;
    }
    bool IsLoading(){return loading!=null && loading.FieldType==typeof(bool) && (bool)loading.GetValue(loading.IsStatic?null:cat);}
    void Refresh(){
        if(cat==null||listScripts==null)return;
        foreach(var s in (IEnumerable)listScripts.Invoke(cat,null))
            if(s!=null&&commands.DeclaringType.IsInstanceOfType(s)&&queued.Count<100000&&queued.Add(s)){scripts.Enqueue(s);scanned=false;}
    }
    static object ReadField(object o,string n){
      if(o==null)return null;var f=o.GetType().GetField(n,BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic);
      return f==null?null:f.GetValue(o);
    }
    // Ventana móvil de comandos del corredor real. No se ejecutan ni se cambian
    // saltos, índices o estados. También se anticipan corredores activos paralelos.
    void LookAhead(StringBuilder b){
      try{
        object map=ReadField(game,"mapScene");if(map==null)return;
        var runners=new List<object>();var seenRunners=new HashSet<object>();
        foreach(string name in new[]{"exclusiveRunner","currentScriptRunner","dialoguePushedRunner"}){
          object r=ReadField(map,name);if(r!=null&&seenRunners.Add(r))runners.Add(r);
        }
        object dic=ReadField(map,"runnerDic");
        if(dic!=null){
          var get=dic.GetType().GetMethod("getList",Type.EmptyTypes);
          var list=get==null?null:get.Invoke(dic,null) as IEnumerable;
          if(list!=null)foreach(object r in list){
            if(runners.Count>=16)break;
            object state=ReadField(r,"state");
            if(state!=null&&state.ToString()=="Running"&&seenRunners.Add(r))runners.Add(r);
          }
        }
        foreach(object r in runners)PrefetchRunner(r,b,false);
        // Retiene únicamente corredores actuales; cambios de mapa y reinicios no crecen indefinidamente.
        foreach(object r in runnerWindows.Keys.Where(r=>!seenRunners.Contains(r)).ToArray())runnerWindows.Remove(r);
      }catch{}
    }
    void PrefetchRunner(object r,StringBuilder b,bool force){
          object script=ReadField(r,"script");
          if(script==null||!commands.DeclaringType.IsInstanceOfType(script))return;
          var a=commands.GetValue(script) as IList;if(a==null)return;
          object cur=ReadField(r,"cur");int at=cur is int?Math.Max(0,(int)cur):0;Tuple<object,int> prior;
          if(force)at=0;
          if(!force&&runnerWindows.TryGetValue(r,out prior)&&Object.ReferenceEquals(prior.Item1,script)&&Math.Abs(at-prior.Item2)<8)return;
          if(runnerWindows.Count>1024)runnerWindows.Clear();
          runnerWindows[r]=Tuple.Create(script,at);
          int last=Math.Min(a.Count,at+768),lines=0;
          for(int j=at;j<last&&lines<48;j++){
            object cmd=a[j];if(cmd==null)continue;
            string type=commandType.GetValue(cmd).ToString();
            if(type!="MESSAGE"&&type!="DIALOGUE"&&type!="TELOP"&&type!="SPTEXT"&&type!="CHOICES")continue;
            Register(cmd,true,b);lines++;
          }
          if(queued.Count<100000&&queued.Add(script)){scripts.Enqueue(script);scanned=false;}
    }
    int ChoiceCount(IList a,string type){
        if(type!="CHOICES"||a.Count<2||a[0]==null||a[0].GetType()!=intType)return 0;
        int n=(int)intValue.GetValue(a[0]);return n>0&&n<=32&&n<a.Count?n:0;
    }
    string Role(string type,int i,int count){
        if((type=="MESSAGE"||type=="DIALOGUE"||type=="TELOP")&&i==0)return "dialogue";
        if(type=="SPTEXT"&&i==1)return "dialogue";
        if(type=="CHOICES"&&i>0&&i<=count)return "choice";
        return null;
    }
    void Register(object cmd,bool high,StringBuilder b){
        if(cmd==null)return;
        var a=attrList.GetValue(cmd) as IList;if(a==null||a.Count==0||a.Count>4096)return;
        string type=commandType.GetValue(cmd).ToString();int n=ChoiceCount(a,type);
        for(int i=0;i<a.Count;i++){
            var slot=a[i];if(slot==null||slot.GetType()!=stringType)continue;
            var role=Role(type,i,n);
            if(role==null){bloqueados.Add(slot);Campo prior;if(seen.TryGetValue(slot,out prior)&&prior.Last!=null&&(string)value.GetValue(slot)==prior.Last)value.SetValue(slot,prior.Source);continue;}
            if(bloqueados.Contains(slot))continue;
            Campo old;
            if(seen.TryGetValue(slot,out old)){
                if(high&&!old.High&&!old.Answered&&old.Last==null){old.High=true;aheadRequests++;b.Append("H\t").Append(old.Id).Append('\n');}
                continue;
            }
            string s=(string)value.GetValue(slot);
            if(String.IsNullOrWhiteSpace(s)||s.Length>1200||s=="CANCEL_BRANCH"||fields.Count>=160000)continue;
            // Exclusión del nombre especial real de cancelación.
            var cancel=commands.DeclaringType.GetField("CANCEL_BRANCH_NAME");
            if(cancel!=null&&s==(string)cancel.GetValue(null))continue;
            int id=Interlocked.Increment(ref sequence);
            var c=new Campo{Command=cmd,Slot=slot,Index=i,Count=n,Id=id,Kind=role,Source=s,High=high};
            if(high)aheadRequests++;
            seen.Add(slot,c);fields.Add(id,c);
            b.Append(high?"P\t":"Q\t").Append(id).Append('\t').Append(role).Append('\t').Append(Enc(s)).Append('\n');
        }
    }
    // Campo visual exacto. Nunca se enumeran genéricamente las cadenas de un objeto:
    // nombre, GUID, eventos, variableName, actionTargetVariable y otros metadatos quedan intactos.
    void RegisterDirect(object owner,FieldInfo f,string kind,StringBuilder b){
        if(owner==null||f==null||f.FieldType!=typeof(string)||f.IsStatic||f.IsInitOnly||fields.Count>=160000)return;
        string s=(string)f.GetValue(owner);
        if(String.IsNullOrWhiteSpace(s)||s.Length>2400||s=="CANCEL_BRANCH")return;
        Dictionary<FieldInfo,Campo> fs;
        if(!directSeen.TryGetValue(owner,out fs)){fs=new Dictionary<FieldInfo,Campo>();directSeen.Add(owner,fs);}
        Campo previous;
        if(fs.TryGetValue(f,out previous)&&(s==previous.Source||s==previous.Last))return;
        int id=Interlocked.Increment(ref sequence);
        var item=new Campo{Slot=owner,Direct=f,Id=id,Kind=kind,Source=s};
        fs[f]=item;fields.Add(id,item);
        if(kind=="layout")layoutFields++;else if(kind=="glossary")glossaryFields++;else descriptions++;
        b.Append(kind=="glossary"?"P\t":"Q\t").Append(id).Append('\t').Append(kind=="description"?"dialogue":kind).Append('\t').Append(Enc(s)).Append('\n');
    }
    void ReadMenuItems(IEnumerable roots,StringBuilder b){
        if(roots==null||menuType==null)return;
        var q=new Queue<object>();var walked=new HashSet<object>();
        foreach(object x in roots)if(x!=null&&q.Count<24000)q.Enqueue(x);
        var text=menuType.GetField("text",BindingFlags.Instance|BindingFlags.Public);
        var children=menuType.GetField("subItems",BindingFlags.Instance|BindingFlags.Public);
        while(q.Count>0&&walked.Count<24000){
            object item=q.Dequeue();
            if(item==null||item.GetType()!=menuType||!walked.Add(item))continue;
            RegisterDirect(item,text,"layout",b);
            var list=children==null?null:children.GetValue(item) as IEnumerable;
            if(list!=null)foreach(object x in list)if(x!=null&&q.Count<24000)q.Enqueue(x);
        }
    }
    void ReadDisplay(StringBuilder b){
      try{
        if(layoutsList!=null&&menuType!=null){
          foreach(object layout in (IEnumerable)layoutsList.Invoke(cat,null)){
            if(layout==null||layout.GetType()!=layoutType)continue;
            var nodes=layoutType.GetProperty("AllLayoutNodes");var list=nodes==null?null:nodes.GetValue(layout,null) as IEnumerable;
            if(list==null)continue;
            foreach(object node in list){
              if(node==null||node.GetType().DeclaringType!=layoutType||node.GetType().Name!="LayoutNode")continue;
              var prop=node.GetType().GetProperty("MenuSettings");object settings=prop==null?null:prop.GetValue(node,null);
              if(settings==null||settings.GetType()!=menuType.DeclaringType)continue;
              var items=settings.GetType().GetField("items");ReadMenuItems(items==null?null:items.GetValue(settings) as IEnumerable,b);
            }
          }
        }
        // Descripciones de catálogo y alias de visualización: nunca escribir RomItem.name,
        // ni GUID, ni las referencias/colecciones de objetos o actores.
        // Los aliados/NPC reciben romaji; enemigos, equipo y comandos reciben español.
        if(genericList!=null){
          foreach(string typeName in new[]{"Cast","Item","Skill","BattleCommand","Monster","Attribute","Map","Job","Condition"}){
            Type t=genericList.DeclaringType.Assembly.GetType("Yukar.Common.Rom."+typeName,false);
            if(t==null)continue;
            var field=t.GetField("description",BindingFlags.Public|BindingFlags.Instance);
            var displayName=t.GetField("name",BindingFlags.Public|BindingFlags.Instance);
            var castKind=t.GetField("casttype",BindingFlags.Public|BindingFlags.Instance);
            foreach(object rom in (IEnumerable)genericList.MakeGenericMethod(t).Invoke(cat,null)){
              if(rom==null||rom.GetType()!=t)continue;
              if(field!=null&&field.FieldType==typeof(string)&&(typeName=="Cast"||typeName=="Item"||typeName=="Skill"))RegisterDirect(rom,field,"description",b);
              if(displayName!=null&&displayName.FieldType==typeof(string)){
                bool person=typeName=="Cast"&&(castKind==null||!String.Equals(Convert.ToString(castKind.GetValue(rom)),"ENEMY",StringComparison.Ordinal));
                Alias(person?"name":"layout",displayName.GetValue(rom) as string,b);
              }
            }
          }
        }
        if(glossaryType!=null){
          // getGameSettings(false) lee solamente, sin crear datos por defecto.
          var get=cat.GetType().GetMethod("getGameSettings",new[]{typeof(bool)});
          object settings=get==null?null:get.Invoke(cat,new object[]{false});
          var prop=settings==null?null:settings.GetType().GetField("glossary");
          object glossary=prop==null?null:prop.GetValue(settings);
          if(glossary!=null&&glossary.GetType()==glossaryType)
             foreach(string n in glossaryNames)RegisterDirect(glossary,glossaryType.GetField(n,BindingFlags.Instance|BindingFlags.Public),"glossary",b);
        }
      }catch(Exception e){try{File.WriteAllText(Path.Combine(folder,"bridge-display-error"),"PRESENTACION_"+(e.InnerException??e).GetType().Name);}catch{}}
    }
    // Los TextPanel ya abiertos guardan una copia del texto estático. Actualizar
    // exclusivamente ese renderizador con su método nativo, no el botón ni el estado.
    void RefreshVisible(){
      if(layoutTranslations.Count==0)return;
      try{
        var f=gameType.GetField("freeLayouts");var layouts=f==null?null:f.GetValue(game) as IEnumerable;
        if(layouts==null)return;
        var q=new Queue<object>();var managers=new HashSet<object>();
        foreach(object x in layouts)if(x!=null&&q.Count<256)q.Enqueue(x);
        while(q.Count>0&&managers.Count<256){
          object lm=q.Dequeue();if(lm==null||lm.GetType().FullName!="Yukar.Engine.LayoutManager"||!managers.Add(lm))continue;
          var next=lm.GetType().GetProperty("NextlayoutManager");if(next!=null){object n=next.GetValue(lm,null);if(n!=null)q.Enqueue(n);}
          var dp=lm.GetType().GetProperty("LayoutDrawer");object drawer=dp==null?null:dp.GetValue(lm,null);
          if(drawer==null||drawer.GetType().FullName!="Yukar.Engine.LayoutDrawer")continue;
          var get=drawer.GetType().GetMethod("GetRenderObjects",Type.EmptyTypes);if(get==null)continue;
          int nitems=0;
          foreach(object item in (IEnumerable)get.Invoke(drawer,null)){
            if(++nitems>4000)break;
            if(item==null||item.GetType().FullName!="Yukar.Engine.TextPanel")continue;
            var renderer=item.GetType().GetField("textRenderer",BindingFlags.NonPublic|BindingFlags.Instance);
            object r=renderer==null?null:renderer.GetValue(item);
            if(r==null||r.GetType().FullName!="Yukar.Engine.TextRenderer")continue;
            var rf=r.GetType().GetField("text",BindingFlags.NonPublic|BindingFlags.Instance);
            string src=rf==null?null:rf.GetValue(r) as string,dst;
            if(src==null||!layoutTranslations.TryGetValue(src,out dst)||src==dst)continue;
            var set=item.GetType().GetMethod("SetText",new[]{typeof(string)});
            if(set==null)continue;
            set.Invoke(item,new object[]{dst});renderApplied++;
          }
        }
      }catch(Exception e){try{File.WriteAllText(Path.Combine(folder,"bridge-display-error"),"RENDER_"+(e.InnerException??e).GetType().Name);}catch{}}
    }
    void Inspect(StringBuilder b){
        if(tick==1||tick%4==0)LookAhead(b);
        var budget=Stopwatch.StartNew();
        for(int i=0;i<320&&budget.ElapsedMilliseconds<5;i++){
          if(scanCommands==null||scanIndex>=scanCommands.Count){
            scanCommands=null;
            if(scripts.Count==0)break;
            scanScript=scripts.Dequeue();scanIndex=0;
            if(!visited.Add(scanScript))continue;
            scanCommands=commands.GetValue(scanScript) as IList;
            if(scanCommands==null||scanCommands.Count==0)continue;
          }
          Register(scanCommands[scanIndex++],false,b);inspected++;
        }
        if(!scanned&&scripts.Count==0&&(scanCommands==null||scanIndex>=scanCommands.Count)){
            scanned=true;b.Append("SCAN\t").Append(visited.Count).Append('\n');
        }
    }
    bool Valid(Campo f,string dst){
        if(bloqueados.Contains(f.Slot)||Truncated(f.Kind,f.Source,dst)||String.IsNullOrWhiteSpace(dst)||dst.Length>4800||dst.IndexOf('\0')>=0||dst==f.Source||dst=="CANCEL_BRANCH")return false;
        if(f.Direct!=null){
          Dictionary<FieldInfo,Campo> ds;Campo current;
          return directSeen.TryGetValue(f.Slot,out ds)&&ds.TryGetValue(f.Direct,out current)&&Object.ReferenceEquals(current,f)&&(f.Kind=="layout"||f.Kind=="glossary"||f.Kind=="description")&&f.Direct.FieldType==typeof(string)&&(string)f.Direct.GetValue(f.Slot)==f.Source;
        }
        var a=attrList.GetValue(f.Command) as IList;if(a==null||a.Count<=f.Index||!Object.ReferenceEquals(a[f.Index],f.Slot))return false;
        string type=commandType.GetValue(f.Command).ToString();
        return ChoiceCount(a,type)==f.Count && Role(type,f.Index,f.Count)==f.Kind && (string)value.GetValue(f.Slot)==f.Source;
    }
    void ApplyField(Campo c,string dst,StringBuilder b){
      if(!Valid(c,dst)){b.Append("SKIP\t").Append(c.Id).Append('\n');return;}
      FieldInfo vf=c.Direct??value;
      vf.SetValue(c.Slot,dst);
      if((string)vf.GetValue(c.Slot)==dst){
        c.Last=dst;b.Append("A\t").Append(c.Id).Append('\n');
        if(c.High)aheadHits++;
        if(c.Kind=="layout")layoutApplied++;
        else if(c.Kind=="glossary")glossaryApplied++;
        else if(c.Kind=="description")descriptionApplied++;
      }
    }
    void Apply(StringBuilder b,bool foreground=false){
        // Durante el escaneo guardamos las respuestas inmediatamente en la vista;
        // solo se difiere escribir atributos de comandos hasta validar sus referencias compartidas.
        if(scanned&&!foreground)for(int i=0;i<160&&deferred.Count>0;i++){
          var d=deferred.Dequeue();
          try{ApplyField(d.Item1,d.Item2,b);}catch(ArgumentException){}
        }
        var p=Path.Combine(folder,"answers");if(!File.Exists(p))return;
        using(var f=new FileStream(p,FileMode.Open,FileAccess.Read,FileShare.ReadWrite)){
            if(f.Length<=pos)return;
            f.Position=pos;byte[] buf=new byte[Math.Min(131072,(int)Math.Min(f.Length-pos,131072))];int len=f.Read(buf,0,buf.Length);
            int start=0,n=0;
            for(int i=0;i<len&&n<192;i++)if(buf[i]==10){
                int z=i-start;string line=Encoding.ASCII.GetString(buf,start,z);pos+=z+1;start=i+1;n++;
                string[] a=line.Split('\t');int id;Campo c;
                if(a.Length!=3||!Int32.TryParse(a[0],out id)||!fields.TryGetValue(id,out c)||c.Answered)continue;
                try{
                  string src=Dec(a[1]),dst=Dec(a[2]);
                  if(src!=c.Source||String.IsNullOrWhiteSpace(dst)||dst.Length>4800||dst.IndexOf('\0')>=0)continue;
                  c.Answered=true;
                  if(Truncated(c.Kind,src,dst)){shortAnswersBlocked++;if(!c.Visual)b.Append("SKIP\t").Append(id).Append('\n');continue;}
                  if(dst==src){if(c.Visual){visualTerminal.Add(PlainCache(src)?VisualKey(c.Kind,src):c.Kind+"\0"+src);b.Append("VA\t").Append(id).Append('\n');}continue;}
                  RememberVisual(c.Kind=="description"?"layout":c.Kind,src,dst);
                  if(c.Visual){c.Last=dst;b.Append("VA\t").Append(id).Append('\n');continue;}
                  if(foreground||c.Direct==null&&!scanned){deferred.Enqueue(Tuple.Create(c,dst));continue;}
                  ApplyField(c,dst,b);
                }catch(ArgumentException){}
            }
        }
    }
    public bool Step(){
        if(!active||!File.Exists(Path.Combine(folder,"ia-session-v3")))return false;
        ownerThread=Thread.CurrentThread.ManagedThreadId;
        try{
            if(!ready&&!Setup())return true;
            if(!Object.ReferenceEquals(gameType.GetField("catalog").GetValue(game),cat)){ready=false;visited.Clear();queued.Clear();scripts.Clear();seen.Clear();fields.Clear();bloqueados.Clear();directSeen.Clear();visualRequests.Clear();foregroundIds.Clear();runnerWindows.Clear();deferred.Clear();scanCommands=null;scanned=false;return true;}
            if(IsLoading())return true;
            phase="eventos";
            var b=new StringBuilder();
            ++tick;
            if(tick%150==0)Refresh();
            Inspect(b);Apply(b);
            if(tick%12==0)DrainDraw(b);
            if(needDisplay||tick%600==0){ReadDisplay(b);needDisplay=false;}
            if(tick%12==0)RefreshVisible();
            if(tick%3==0){
              liveView.Update((role,src)=>VisualText(role,src,b),layoutTranslations);
            }
            if(tick%30==0)b.Append("VISIBLE\t").Append(liveView.Dialogues).Append('\t').Append(liveView.Choices).Append('\t').Append(liveView.Labels).Append('\t').Append(liveView.Fit).Append('\t').Append(liveView.Observed).Append('\n');
            if(tick==1||tick%30==0)PresentStats(b);
            if(tick==1||tick%30==0)b.Append("AHEAD\t").Append(aheadRequests).Append('\t').Append(aheadHits).Append('\t').Append(deferred.Count).Append('\t').Append(descriptions).Append('\t').Append(descriptionApplied).Append('\t').Append(liveView.Early).Append('\n');
            if(tick==1||tick%30==0)b.Append("DISPLAY\t").Append(layoutFields).Append('\t').Append(glossaryFields).Append('\t').Append(layoutApplied).Append('\t').Append(glossaryApplied).Append('\t').Append(renderApplied).Append('\n');
            if(tick==1||tick%30==0)b.Append("PROG\t").Append(tick).Append('\t').Append(visited.Count).Append('\t').Append(inspected).Append('\t').Append(scripts.Count).Append('\n');
            Send(b);
            return true;
        }catch(Exception e){Faulted=true;try{File.WriteAllText(Path.Combine(folder,"bridge-error"),"CATALOGO_"+phase+"_"+(e.InnerException??e).GetType().Name);}catch{}return false;}
    }
 }
 // Parches de presentación específicos de la edición reconocida, instalados solo
 // dentro del reproductor. No se cambian archivos, resultados, índices ni condiciones.
 static class BakinPresentation {
    static Puente current;
    static bool attempted;
    const BindingFlags All=BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic;
    static object Read(object o,string n){
      if(o==null)return null;var f=o.GetType().GetField(n,All);return f==null?null:f.GetValue(o);
    }
    static object Prop(object o,string n){
      if(o==null)return null;var p=o.GetType().GetProperty(n,All);return p==null?null:p.GetValue(o,null);
    }
    static bool Flag(object o,string n){object v=Read(o,n);return v is bool&&(bool)v;}
    static void Message(ref string __0){
      try{var p=current;if(p!=null&&p.OnOwner)__0=p.Before("dialogue",new[]{__0},1800)[0];}catch{}
    }
    static void Choices(ref string[] __0){
      try{var p=current;if(p!=null&&p.OnOwner)__0=p.Before("choice",__0,2200);}catch{}
    }
    static void Runner(object __instance){
      try{var p=current;if(p!=null&&p.OnOwner)p.RunnerStart(__instance);}catch{}
    }
    static void Draw0(ref string __0){try{var p=current;if(p!=null)__0=p.DrawLiteral(__0);}catch{}}
    static void Draw1(ref string __1){try{var p=current;if(p!=null)__1=p.DrawLiteral(__1);}catch{}}
    static void Modal(){
      try{var p=current;if(p!=null&&p.OnOwner)p.Modal();}catch{}
    }
    static void Label(object __instance,ref string __0){
      try{
        var p=current;if(p==null||!p.OnOwner)return;
        // Solo una etiqueta del MenuItem, no entrada de jugador ni una placa de nombre.
        object menu=Prop(__instance,"MenuItem");
        if(menu!=null&&String.Equals(Read(menu,"text") as string,__0,StringComparison.Ordinal))
          __0=p.DynamicUI("layout",__0);
        else __0=p.FixedConfig(__0);
      }catch{}
    }
    static void ConfigText(object __instance){
      try{
        var p=current;if(p==null||!p.OnOwner)return;
        var f=__instance.GetType().GetField("text",All);
        if(f==null||f.FieldType!=typeof(string)||f.IsInitOnly)return;
        string src=f.GetValue(__instance) as string,dst=p.FixedConfig(src);
        if(dst!=null&&dst!=src)f.SetValue(__instance,dst);
      }catch{}
    }
    // Tras sustituir variables y construir partes del diálogo, traducir tramos
    // residuales. No tocar comandos, iconos, rubíes ni la duración de la línea.
    static void RenderedParts(object entry,Puente p){
      try{
        var parts=Read(entry,"parts") as IList;if(parts==null||parts.Count>128)return;
        string previous=null;
        foreach(object part in parts){
          if(Flag(part,"isIcon")||Flag(part,"wait")||!String.IsNullOrEmpty(Read(part,"command") as string)||!String.IsNullOrEmpty(Read(part,"ruby") as string)){previous=null;continue;}
          var f=part.GetType().GetField("text",All);if(f==null||f.FieldType!=typeof(string)||f.IsInitOnly){previous=null;continue;}
          string src=f.GetValue(part) as string,prior=previous;previous=src;
          if(String.IsNullOrWhiteSpace(src)||src.Length>2400||src.IndexOfAny(new[]{'\\','[',']','{','}','<','>','\0','\n','\r'})>=0||!System.Text.RegularExpressions.Regex.IsMatch(src,@"[ぁ-ヿ一-鿿]"))continue;
          // Para evitar aplicar texto tarde o romper ajuste, aquí solo fragmentos
          // bilingües ya generados y términos exactos genéricos.
          string dst=p.CounterPart(prior,src,false);
          if(dst==src)dst=p.FixedNumeric(src);
          if(dst==src){
            if(!System.Text.RegularExpressions.Regex.IsMatch(src,@"[A-Za-zÀ-ÿ]")&&src!="主人公")continue;
            dst=p.DynamicUI("dialogue",src);
          }
          if(dst==src||String.IsNullOrWhiteSpace(dst)||dst.IndexOfAny(new[]{'\r','\n'})>=0||dst.Length>Math.Max(50,src.Length*4))continue;
          var speed=part.GetType().GetField("speed",All);
          if(speed!=null&&!speed.IsInitOnly&&speed.FieldType==typeof(float)){
            float old=(float)speed.GetValue(part);if(old>0&&!Single.IsNaN(old)&&!Single.IsInfinity(old))speed.SetValue(part,old*src.Length/dst.Length);
          }
          f.SetValue(part,dst);
        }
      }catch{}
    }
    static void NamePlates(object entry,Puente p){
      try{
        var parts=Read(entry,"parts") as IList;if(parts==null||parts.Count>128)return;
        foreach(object part in parts){
          if(!Flag(part,"useNamePlate"))continue;
          var f=part.GetType().GetField("namePlateString",All);if(f==null||f.FieldType!=typeof(string)||f.IsInitOnly)continue;
          string src=f.GetValue(part) as string,dst=p.DynamicUI("name",src);
          if(dst!=null&&dst!=src)f.SetValue(part,dst);
        }
      }catch{}
    }
    static void EntryBefore(object __instance){
      try{
        var p=current;if(p==null||!p.OnOwner)return;
        var field=__instance.GetType().GetField("text",All);if(field==null||field.FieldType!=typeof(string)||field.IsInitOnly)return;
        string src=field.GetValue(__instance) as string;
        if(!String.IsNullOrEmpty(src)&&System.Text.RegularExpressions.Regex.IsMatch(src,@"[ぁ-ヿ一-鿿]")){
          // Objeto de presentación, no el atributo del comando ni el nombre de ROM.
          string dst=p.BeforeEntry(src);if(dst!=src)field.SetValue(__instance,dst);
        }
      }catch{}
    }
    static void EntryAfter(object __instance){try{var p=current;if(p!=null&&p.OnOwner){NamePlates(__instance,p);RenderedParts(__instance,p);}}catch{}}
    static void Special(object __instance){
      try{
        var p=current;if(p==null||!p.OnOwner)return;
        object c=Read(__instance,"renderContent");
        if(c==null||c.GetType().FullName!="Yukar.Engine.GameContentCreator+RenderContent"||
           Read(c,"inputStringRenderer")!=null||Read(c,"outputStringRenderer")!=null)return;
        object entry=Read(c,"MessageEntry");if(entry!=null){NamePlates(entry,p);RenderedParts(entry,p);return;}
        var draw=c.GetType().GetField("DrawText",All);var colors=c.GetType().GetField("DrawTextParams",All);
        if(draw==null||colors==null||draw.FieldType!=typeof(string)||draw.IsInitOnly)return;
        string src=draw.GetValue(c) as string;if(String.IsNullOrWhiteSpace(src)||src.Length>2400)return;
        string role=Flag(c,"HasNamePlate")?"name":"layout";
        var rows=colors.GetValue(c) as IList;object replacement=null;string dst;
        if(rows!=null&&rows.Count>0){
          if(rows.Count>64||rows.IsReadOnly)return;
          var original=new StringBuilder();var translated=new StringBuilder();string previous=null;
          var list=Activator.CreateInstance(rows.GetType()) as IList;if(list==null||list.IsReadOnly)return;
          foreach(object row in rows){
            string part=Prop(row,"Item1") as string;if(part==null)return;
            original.Append(part);string tr=role=="layout"?p.CounterPart(previous,part,false):part;
            if(tr==part)tr=p.DynamicUI(role,part);translated.Append(tr);previous=part;
            list.Add(tr==part?row:Activator.CreateInstance(row.GetType(),tr,Prop(row,"Item2")));
          }
          if(original.ToString()!=src){
            // Algunas versiones conservan marcadores en DrawText y filas ya
            // evaluadas. Solo tocar valores de configuración exactos.
            string config=p.FixedConfig(src);
            if(config==src){
              if(role!="layout"||!Flag(c,"HasVariable"))return;
              list.Clear();previous=null;bool changed=false;
              foreach(object row in rows){
                string part=Prop(row,"Item1") as string,tr=p.CounterPart(previous,part,false);previous=part;
                if(tr==part)tr=p.FixedNumeric(part);
                if(tr!=part)changed=true;
                list.Add(tr==part?row:Activator.CreateInstance(row.GetType(),tr,Prop(row,"Item2")));
              }
              if(changed)colors.SetValue(c,list);
              return;
            }
            list.Clear();
            foreach(object row in rows){
              string part=Prop(row,"Item1") as string,tr=p.FixedConfig(part);
              list.Add(tr==part?row:Activator.CreateInstance(row.GetType(),tr,Prop(row,"Item2")));
            }
            dst=config;
          }else dst=translated.ToString();if(dst==src)return;replacement=list;
        }else dst=p.DynamicUI(role,src);
        if(dst==src||String.IsNullOrWhiteSpace(dst)||dst.Length>4800)return;
        if(replacement!=null)colors.SetValue(c,replacement);
        draw.SetValue(c,dst);
      }catch{}
    }
    static MethodInfo Find(Assembly a,string type,string name,int count,Type first){
      Type t=a.GetType("Yukar.Engine."+type,false);if(t==null)return null;
      var matches=t.GetMethods(All).Where(m=>m.Name==name&&!m.IsStatic&&m.GetParameters().Length==count&&
            (first==null||m.GetParameters()[0].ParameterType==first)).ToArray();
      if(matches.Length==1)return matches[0];
      if(matches.Length==0&&first!=null){
        var compatible=t.GetMethods(All).Where(m=>m.Name==name&&!m.IsStatic&&m.GetParameters().Length>0&&m.GetParameters().Length<=12&&m.GetParameters()[0].ParameterType==first).ToArray();
        if(compatible.Length==1)return compatible[0];
      }
      return null;
    }
    public static void Install(Puente p,Assembly engine,string folder){
      current=p;if(attempted)return;attempted=true;
      var ok=new List<string>();var failed=new List<string>();
      try{
        string lib=Path.Combine(folder,"IA.Bakin.Harmony.dll");
        if(!File.Exists(lib)||new FileInfo(lib).Length>8*1024*1024)throw new FileNotFoundException();
        Assembly a=Assembly.LoadFrom(lib);
        if(a.GetName().Name!="0Harmony"||a.GetName().Version.Major!=2)throw new InvalidDataException("Harmony");
        Type h=a.GetType("HarmonyLib.Harmony",true),hm=a.GetType("HarmonyLib.HarmonyMethod",true);
        object instance=Activator.CreateInstance(h,"IA.Traductora.Bakin.Presentacion.42");
        var patch=h.GetMethods().Single(m=>m.Name=="Patch"&&m.GetParameters().Length>=3&&m.GetParameters()[0].ParameterType==typeof(MethodBase));
        Action<string,MethodInfo,string,bool> add=(tag,target,method,post)=>{
          try{
            if(target==null)throw new MissingMethodException(tag);
            var cb=typeof(BakinPresentation).GetMethod(method,BindingFlags.Static|BindingFlags.NonPublic);
            var hook=Activator.CreateInstance(hm,cb);
            var args=new object[patch.GetParameters().Length];args[0]=target;args[post?2:1]=hook;
            patch.Invoke(instance,args);ok.Add(tag);
          }catch(Exception e){failed.Add(tag+"_"+(e.InnerException??e).GetType().Name);}
        };
        add("MENSAJE",Find(engine,"MessageReader","ReadMessage",7,typeof(string)),"Message",false);
        add("OPCIONES",Find(engine,"LayoutMenuController","ShowChoices",5,typeof(string[])),"Choices",false);
        add("EVENTO",Find(engine,"ScriptRunner","Run",0,null),"Runner",false);
        add("ETIQUETA",Find(engine,"TextPanel","SetText",1,typeof(string)),"Label",false);
        add("ESPECIAL",Find(engine,"SpecialTextRenderer","InitializeText",0,null),"Special",false);
        add("CONFIG",Find(engine,"TextRenderer","InitializeText",0,null),"ConfigText",false);
        add("ENTRADA",Find(engine,"MessageReader+MessageEntry","separateByCommands",2,null),"EntryBefore",false);
        add("PLACA",Find(engine,"MessageReader+MessageEntry","separateByCommands",2,null),"EntryAfter",true);
        add("SALIDA",Find(engine,"AskExitView","Show",0,null),"Modal",true);
        add("MODAL",Find(engine,"AskExitView","Update",0,null),"Modal",false);
        Type drawer=engine.GetType("Yukar.Engine.TextDrawer",false);
        int drawCount=0;
        if(drawer!=null){
          foreach(var method in drawer.GetMethods(All|BindingFlags.Static)){
            if(method.Name!="DrawString"&&method.Name!="DrawStringSoloColor")continue;
            var pars=method.GetParameters();
            if(method.IsAbstract||method.ContainsGenericParameters||method.GetMethodBody()==null)continue;
            int index=Array.FindIndex(pars,x=>x.ParameterType==typeof(string)&&x.Name=="text");
            if(index<0||index>1)continue;
            add("DRAW"+drawCount++,method,index==0?"Draw0":"Draw1",false);
          }
        }
        if(drawCount==0)failed.Add("DRAW_CONTRATO");
      }catch(Exception e){failed.Add((e.InnerException??e).GetType().Name);}
      try{File.WriteAllText(Path.Combine(folder,"bridge-hooks"),"OK:"+String.Join(",",ok.ToArray())+";FALLO:"+String.Join(",",failed.ToArray()));}catch{}
    }
 }
 // Lee exclusivamente objetos de presentación ya creados. No cambia los resultados de
 // elecciones, filas seleccionadas, IDs de mensajes, cola, comandos, voz ni estado de evento.
 sealed class BakinVisible {
    readonly object game;
    readonly Type engine;
    readonly HashSet<string> observed=new HashSet<string>(StringComparer.Ordinal);
    readonly HashSet<string> noFit=new HashSet<string>(StringComparer.Ordinal);
    public int Dialogues, Choices, Labels, Fit, Observed, Early;
    static readonly BindingFlags Flags=BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic;
    public BakinVisible(object g,Type gt){game=g;engine=gt;}
    static bool Is(object v,string n){return v!=null&&v.GetType().FullName==n;}
    static object Field(object v,string n){if(v==null)return null;var f=v.GetType().GetField(n,Flags);return f==null?null:f.GetValue(v);}
    static object Prop(object v,string n){if(v==null)return null;var p=v.GetType().GetProperty(n,Flags);return p==null?null:p.GetValue(v,null);}
    static object Call(object v,string n,params object[] a){
      if(v==null)return null;
      var m=v.GetType().GetMethods(Flags).Where(x=>x.Name==n&&x.GetParameters().Length==a.Length).ToArray();
      return m.Length==1?m[0].Invoke(v,a):null;
    }
    static bool Set(object v,string n,object value){
      var f=v.GetType().GetField(n,Flags);if(f==null||f.IsInitOnly)return false;
      f.SetValue(v,value);return true;
    }
    static bool True(object v){return v is bool&&(bool)v;}
    static bool False(object v){return v is bool&&!(bool)v;}
    static string Plain(string s){return String.IsNullOrWhiteSpace(s)||s.Length>2400||s.IndexOfAny(new[]{'\\','[',']','{','}','<','>','\0'})>=0?null:s;}
    static string Norm(string s){return System.Text.RegularExpressions.Regex.Replace(s??"",@"\s+"," ").Trim();}
    void Seen(string role,string s){if(observed.Count<60000&&observed.Add(role+"\0"+s))Observed++;}
    void Failed(string role,string s){if(noFit.Count<60000&&noFit.Add(role+"\0"+s))Fit++;}
    static void Add(IEnumerable seq,Queue<object> q){if(seq!=null)foreach(object o in seq){if(q.Count>=512)break;if(o!=null)q.Enqueue(o);}}
    static object PanelFor(object lm,object state,string role){
      try{
        object drawer=Prop(lm,"LayoutDrawer"),idx=Field(state,"renderObjectIndex");if(drawer==null||!(idx is int))return null;
        var m=drawer.GetType().GetMethods(Flags).FirstOrDefault(x=>x.Name=="GetTextDrawerObject"&&x.GetParameters().Length==3);
        if(m==null)return null;
        var t=m.GetParameters()[1].ParameterType;
        int usage=role=="choice"?6:0;
        return m.Invoke(drawer,new[]{idx,t.IsEnum?Enum.ToObject(t,usage):(object)usage,null});
      }catch{return null;}
    }
    static bool SameStyle(object a,object b){
      foreach(string n in new[]{"size","color","useChangedColor","bold","italic","underline","font","fontRes","speed","namePlateString","namePlatePosition","useNamePlate"})
        if(!Object.Equals(Field(a,n),Field(b,n)))return false;
      return true;
    }
    List<string> Wrap(object panel,object entry,string dst,int capacity){
      if(panel==null||capacity<1||capacity>32)return null;
      object drawer=Call(panel,"GetTextDrawer"),menu=Prop(panel,"MenuItem"),size=Field(menu,"size"),scale=Call(panel,"GetTextScale");
      object x=Field(size,"X"),sf=Prop(scale,"Item2");
      if(drawer==null||x==null||sf==null)return null;
      int width=(int)Convert.ToSingle(x);float factor=Convert.ToSingle(sf);
      if(width<=0||width>12000||factor<=0||factor>10)return null;
      Type reader=engine.Assembly.GetType("Yukar.Engine.MessageReader",false);
      var m=reader==null?null:reader.GetMethods(BindingFlags.Static|BindingFlags.Public).FirstOrDefault(t=>t.Name=="SplitStringInnerWidth"&&t.GetParameters().Length==5);
      if(m==null)return null;
      object font=Field(entry,"defaultFont");
      if(font==null)return null;
      var rows=m.Invoke(null,new[]{(object)dst,(object)width,drawer,(object)factor,font}) as IEnumerable;
      if(rows==null)return null;
      var result=new List<string>();foreach(object row in rows){string z=row as string;if(z==null||result.Count>=capacity)return null;result.Add(z);}
      return result.Count>0?result:null;
    }
    void Entry(object e,object panel,object lm,object state,string role,Func<string,string,string> lookup,HashSet<object> checkedEntries){
      if(!Is(e,"Yukar.Engine.MessageReader+MessageEntry")||checkedEntries.Contains(e))return;
      if(panel!=null)checkedEntries.Add(e);
      try{
        var parts=Field(e,"parts") as IList;
        object clock=Field(e,"time");
        if(parts==null||parts.Count==0||parts.Count>128||!(clock is float))return;
        float time=(float)clock; var textParts=new List<object>();var lines=new List<string>();
        int previous=-1;float lastTime=0,startTime=0;bool allRevealed=true;
        foreach(object p in parts){
          if(!Is(p,"Yukar.Engine.MessageReader+MessageEntry+MessageParts"))return;
          object end=Field(p,"endTime"),line=Field(p,"line");
          if(!(end is float)||!(line is int))return;
          string plate=Field(p,"namePlateString") as string;
          if(True(Field(p,"useNamePlate"))&&!String.IsNullOrEmpty(plate)&&System.Text.RegularExpressions.Regex.IsMatch(plate,@"[ぁ-ヿ一-鿿]")){
            string name=lookup("name",plate);if(!String.IsNullOrWhiteSpace(name)&&name!=plate)Set(p,"namePlateString",name);
          }
          string t=Field(p,"text") as string,command=Field(p,"command") as string;
          if(String.IsNullOrEmpty(t)){if(!String.IsNullOrEmpty(command)&&command!="NP")return;continue;}
          if(time<(float)end)allRevealed=false;
          lastTime=Math.Max(lastTime,(float)end);
          if(Plain(t)==null||!String.IsNullOrEmpty(command)||True(Field(p,"isIcon"))||True(Field(p,"wait"))||!String.IsNullOrEmpty(Field(p,"ruby") as string))return;
          int n=(int)line;
          // No mover texto entre tramos con formato distinto. Los comandos NP y metadatos se dejan intactos.
          if(n<0||n<previous||textParts.Count>0&&!SameStyle(textParts[0],p))return;
          if(textParts.Count==0){object speed=Field(p,"speed");if(speed is float)startTime=(float)end-(float)speed*t.Length;}
          if(n==previous&&lines.Count>0)lines[lines.Count-1]+=t;else lines.Add(t);
          previous=n;textParts.Add(p);
        }
        if(textParts.Count==0)return;
        string shown=String.Join(" ",lines.Select(t=>t.Trim()).ToArray()),raw=Field(e,"text") as string;
        bool whole=Plain(raw)!=null&&Norm(raw)==Norm(shown);
        string src=whole?raw:shown;
        if(Plain(src)==null)return;
        Seen(role,src);
        string dst=lookup(role,src);
        if(Plain(dst)==null||Norm(dst)==Norm(src)||Puente.Truncated(role,src,dst))return;
        int capacity=lines.Count;
        bool simple=parts.Count==textParts.Count;
        if(role=="dialogue"&&simple){
          var d=Prop(lm,"LayoutDrawer");var f=Field(d,"maxLineNum") as Delegate;
          var idx=Field(state,"renderObjectIndex");
          if(f!=null&&idx is int){var v=f.Method.GetParameters().Length==0?f.DynamicInvoke():f.DynamicInvoke(idx);if(v is int)capacity=Math.Max(capacity,Math.Min(12,(int)v));}
        }
        var result=Wrap(panel,e,dst,capacity);
        // Sin medida nativa únicamente cambiar un renglón conservando su longitud.
        if(result==null&&lines.Count==1&&dst.Length<=src.Length&&(panel==null||role=="choice"&&dst.Length<=src.Length*0.85))result=new List<string>{dst};
        if(result==null||result.Count>textParts.Count&&!simple){Failed(role,src);return;}
        if(simple&&(whole||result.Count<=lines.Count)&&!parts.IsReadOnly&&!parts.IsFixedSize){
          // Texto homogéneo sin órdenes: reflujo nativo y redistribución de la
          // duración original. Conserva el reloj, la duración total y la velocidad relativa.
          float duration=lastTime-startTime;
          if(float.IsNaN(duration)||float.IsInfinity(duration)||duration<0){Failed(role,src);return;}
          int chars=result.Sum(x=>x.Length);if(chars==0)return;
          float speed=duration/chars;
          var copy=typeof(object).GetMethod("MemberwiseClone",BindingFlags.Instance|BindingFlags.NonPublic);
          var newParts=new List<object>();float elapsed=startTime;
          for(int i=0;i<result.Count;i++){
            object p=copy.Invoke(textParts[0],null);elapsed+=speed*result[i].Length;
            Set(p,"text",result[i]);Set(p,"line",i);Set(p,"speed",speed);Set(p,"endTime",i==result.Count-1?lastTime:elapsed);
            newParts.Add(p);
          }
          parts.Clear();foreach(object p in newParts)parts.Add(p);
        }else{
          // Si hay marcadores de control o un fragmento de página, no alteramos
          // el reloj ni la estructura. Solo actualizar texto ya revelado.
          if(!allRevealed||result.Count>textParts.Count||textParts.Count!=lines.Count){if(!allRevealed)return;Failed(role,src);return;}
          for(int i=0;i<textParts.Count;i++)Set(textParts[i],"text",i<result.Count?result[i]:"");
        }
        if(!allRevealed)Early++;
        if(whole)Set(e,"text",dst);
        checkedEntries.Add(e);
        if(role=="choice")Choices++;else Dialogues++;
      }catch{Failed(role,"CONTRATO_RENDER");}
    }
    void VisitPanel(object panel,object lm,object state,string role,Func<string,string,string> lookup,Dictionary<string,string> known,HashSet<object> entries){
      try{
        if(!Is(panel,"Yukar.Engine.TextPanel"))return;
        if(False(Prop(panel,"IsVisible"))||False(Prop(panel,"IsVisibleBySwitchWithParents")))return;
        object special=Field(panel,"specialTextRenderer"),renderer=Field(panel,"textRenderer");
        if(Is(special,"Yukar.Engine.SpecialTextRenderer")){
          object content=Field(special,"renderContent");
          if(Is(content,"Yukar.Engine.GameContentCreator+RenderContent")){
            Entry(Field(content,"MessageEntry"),panel,lm,state,role,lookup,entries);
            // Etiquetas generadas por contenido especial (p. ej. el glosario del menú).
            // Solo coincidencia exacta de un literal ya clasificado; sin variables ni formato compuesto.
            string display=Field(content,"DrawText") as string,tr;
            var rich=Field(content,"DrawTextParams") as IList;
            bool single=rich!=null&&rich.Count==1&&String.Equals(Prop(rich[0],"Item1") as string,display,StringComparison.Ordinal);
            bool paragraph=Plain(display)!=null&&display.Length>=72&&
              (True(Field(special,"useMultiLine"))||True(Field(content,"NeedWordWrap"))||True(Field(content,"IsMessageEntryDesc")));
            if(Plain(display)!=null&&!True(Field(content,"HasNamePlate"))&&
               Field(content,"inputStringRenderer")==null&&Field(content,"outputStringRenderer")==null&&
               (rich==null||rich.Count==0||single)&&!Is(state,"Yukar.Engine.LayoutStateTelop")&&Field(content,"MessageEntry")==null){
              bool found=known.TryGetValue(display,out tr);
              if(!found&&paragraph){Seen("layout",display);tr=lookup("layout",display);}
              if(Plain(tr)!=null&&display!=tr&&(!True(Field(content,"HasVariable"))||paragraph)){
                var init=special.GetType().GetMethod("InitializeText",Type.EmptyTypes);
                object old=null,replacement=null;
                if(single){
                  old=rich[0];object color=Prop(old,"Item2");
                  try{replacement=Activator.CreateInstance(old.GetType(),tr,color);}catch{return;}
                  if(rich.IsReadOnly||replacement==null)return;
                }
                if(init!=null&&Set(content,"DrawText",tr)){
                  try{if(single)rich[0]=replacement;init.Invoke(special,null);Labels++;}
                  catch{Set(content,"DrawText",display);if(single)rich[0]=old;init.Invoke(special,null);}
                }
              }
            }
          }
        }
        if(!Is(renderer,"Yukar.Engine.TextRenderer"))return;
        string src=Field(renderer,"text") as string,dst;
        if(Plain(src)==null)return;
        // Un TextPanel normal puede ser un botón con su etiqueta copiada antes de traducir.
        // No se traducen entradas de usuario ni valores de un renderizador especial.
        if(!known.TryGetValue(src,out dst)){
          if(special!=null)return;
          object menu=Prop(panel,"MenuItem");
          if(menu==null||!String.Equals(src,Field(menu,"text") as string,StringComparison.Ordinal))return;
          Seen("layout",src);dst=lookup("layout",src);
        }
        if(Plain(dst)==null||dst==src)return;
        var set=panel.GetType().GetMethod("SetText",new[]{typeof(string)});
        if(set!=null){set.Invoke(panel,new object[]{dst});Labels++;}
      }catch{Failed("layout","CONTRATO_PANEL");}
    }
    public void Update(Func<string,string,string> lookup,Dictionary<string,string> known,bool modalOnly=false){
      try{
        var q=new Queue<object>();var visited=new HashSet<object>();
        if(!modalOnly)Add(Field(game,"freeLayouts") as IEnumerable,q);
        object map=Field(game,"mapScene"),controller=Call(map,"GetMenuController");
        if(!modalOnly&&Is(controller,"Yukar.Engine.LayoutMenuController")){
          Add(Field(controller,"layouts") as IEnumerable,q);
          foreach(string name in new[]{"message","dialogue","choices","title","mainMenu","item","save","shop","inn","itemTrash","toast","telop","eventLayout"}){
            object lm=Field(controller,name);if(lm!=null)q.Enqueue(lm);
          }
        }
        object exit=Field(game,"askExitView"),exitLayout=Field(exit,"layoutManager");if(exitLayout!=null)q.Enqueue(exitLayout);
        var entries=new HashSet<object>();int panels=0;
        while(q.Count>0&&visited.Count<128){
          object lm=q.Dequeue();if(!Is(lm,"Yukar.Engine.LayoutManager")||!visited.Add(lm))continue;
          object next=Prop(lm,"NextlayoutManager");if(next!=null)q.Enqueue(next);
          if(!Object.ReferenceEquals(lm,exitLayout)&&False(Call(lm,"IsVisibleLayout")))continue;
          object state=Prop(lm,"LayoutState"),content=Prop(lm,"GameContent");
          string role=Is(state,"Yukar.Engine.LayoutStateChoices")?"choice":"dialogue";
          if(Is(content,"Yukar.Engine.AbstractRenderObject+GameContent")){
            object panel=PanelFor(lm,state,"dialogue");
            Entry(Prop(content,"MessageEntry"),panel,lm,state,"dialogue",lookup,entries);
            var choices=Prop(content,"ChoicesString") as IEnumerable;
            if(choices!=null){object choicePanel=PanelFor(lm,state,"choice");int count=0;foreach(object e in choices){if(++count>64)break;Entry(e,choicePanel,lm,state,"choice",lookup,entries);}}
          }
          object drawer=Prop(lm,"LayoutDrawer");
          if(!Is(drawer,"Yukar.Engine.LayoutDrawer"))continue;
          var objects=new Queue<object>();Add(Call(drawer,"GetRenderObjects") as IEnumerable,objects);
          var seen=new HashSet<object>();
          while(objects.Count>0&&panels<1500){
            object panel=objects.Dequeue();if(panel==null||!seen.Add(panel))continue;
            panels++;VisitPanel(panel,lm,state,role,lookup,known,entries);
            Add(Prop(panel,"Children") as IEnumerable,objects);
          }
        }
      }catch{Failed("layout","CONTRATO_VISUAL");}
    }
 }
}
