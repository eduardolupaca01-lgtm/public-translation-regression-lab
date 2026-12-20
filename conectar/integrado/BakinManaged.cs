// Arranque CLR optativo y reversible. No intercepta funciones ni escribe archivos del juego.
using System;
using System.Collections;
using System.Collections.Generic;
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
    public override void InitializeNewDomain(AppDomainSetup setup){
        try{
          string exe=Process.GetCurrentProcess().ProcessName;
          if(!exe.Equals("bakinplayer",StringComparison.OrdinalIgnoreCase))return;
          string pointer=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,".ia-bakin-session-v4");
          if(!File.Exists(pointer))return;
          folder=File.ReadAllText(pointer,Encoding.UTF8).Trim();
          if(!Path.IsPathRooted(folder)||!File.Exists(Path.Combine(folder,"ia-session-v3")))return;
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
    Type layoutType, menuType, glossaryType;
    MethodInfo layoutsList;
    int layoutFields, glossaryFields, layoutApplied, glossaryApplied, renderApplied;
    static readonly string[] glossaryNames=("innOK innCancel notEnoughMoney buy sell shopCancel tradeComplete sellComplete noItem expendableItem valuableItem weapon attackPower armor defense shield evasion head accessory legs holdNum item skill equipment status save exit use throwaway level ailments normal poison dead skillUser noSkill noCast equipTarget removeItem nothing noSaveData showStatus power vitarity magic speed exp levelGrowthRate nextLevel gameover close decide moveCursor changeCharacter changeSetting saved notFoundCast notFoundItem notFoundSkill askOverwrite askExitGame yes no message_moment message_fast message_normal message_slow config_memory config_not_memory battle_result bgm se message_speed cursor_position restore_defaults config elementAttackPower money playTime saveData autoSave inventoryFull inventoryWitchItemThrowAway inventoryAllOfStackThrowAway inventoryAbandonItem inventoryFullRemoveEquip whoUseItOn shopDecide shopBack member dictionary map member_party member_other").Split(' ');
    readonly Queue<object> scripts=new Queue<object>();
    readonly Queue<object> priority=new Queue<object>();
    readonly HashSet<object> queued=new HashSet<object>();
    readonly UTF8Encoding utf=new UTF8Encoding(false,true);
    object cat, activeScript, scanScript;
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
        listScripts=m.MakeGenericMethod(sc);
        layoutType=catalog.Assembly.GetType("Yukar.Common.Rom.LayoutProperties",false);
        Type ms=catalog.Assembly.GetType("Yukar.Common.Rom.MenuSettings",false);
        menuType=ms==null?null:ms.GetNestedType("MenuItem",BindingFlags.Public|BindingFlags.NonPublic);
        Type gs=catalog.Assembly.GetType("Yukar.Common.Rom.GameSettings",false);
        glossaryType=gs==null?null:gs.GetNestedType("Glossary",BindingFlags.Public|BindingFlags.NonPublic);
        layoutsList=layoutType==null?null:m.MakeGenericMethod(layoutType);
        Refresh();
        File.WriteAllText(Path.Combine(folder,"bridge-contract"),"BASE_CATALOGO:"+catalog.Assembly.GetName().Name+";SCRIPT:"+sc.Assembly.GetName().Name);
        needDisplay=true;ready=true;var msg=new StringBuilder("READY\n");msg.Append("CAT\t").Append(queued.Count).Append('\n');Send(msg);
        return true;
    }
    bool IsLoading(){return loading!=null && loading.FieldType==typeof(bool) && (bool)loading.GetValue(loading.IsStatic?null:cat);}
    void Refresh(){
        if(cat==null||listScripts==null)return;
        foreach(var s in (IEnumerable)listScripts.Invoke(cat,null))
            if(s!=null&&commands.DeclaringType.IsInstanceOfType(s)&&queued.Count<100000&&queued.Add(s)){scripts.Enqueue(s);scanned=false;}
    }
    object Running(){
        try{
            var map=gameType.GetField("mapScene").GetValue(game);
            if(map==null)return null;
            var f=map.GetType().GetField("exclusiveRunner");var r=f==null?null:f.GetValue(map);
            if(r==null){f=map.GetType().GetField("currentScriptRunner",BindingFlags.Instance|BindingFlags.NonPublic);r=f==null?null:f.GetValue(map);}
            if(r==null)return null;
            f=r.GetType().GetField("script",BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic);
            return f==null?null:f.GetValue(r);
        }catch{return null;}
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
                if(high && old.Last==null)b.Append("H\t").Append(old.Id).Append('\n');
                continue;
            }
            string s=(string)value.GetValue(slot);
            if(String.IsNullOrWhiteSpace(s)||s.Length>1200||s=="CANCEL_BRANCH"||fields.Count>=160000)continue;
            // Exclusión del nombre especial real de cancelación.
            var cancel=commands.DeclaringType.GetField("CANCEL_BRANCH_NAME");
            if(cancel!=null&&s==(string)cancel.GetValue(null))continue;
            int id=Interlocked.Increment(ref sequence);
            var c=new Campo{Command=cmd,Slot=slot,Index=i,Count=n,Id=id,Kind=role,Source=s};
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
        if(kind=="layout")layoutFields++;else glossaryFields++;
        b.Append("P\t").Append(id).Append('\t').Append(kind).Append('\t').Append(Enc(s)).Append('\n');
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
        object running=Running();
        if(running!=null&&commands.DeclaringType.IsInstanceOfType(running)&&!Object.ReferenceEquals(running,activeScript)){
            activeScript=running;
            var a=commands.GetValue(running) as IList;
            if(a!=null)for(int j=0;j<a.Count&&j<256&&priority.Count<1024;j++)if(a[j]!=null)priority.Enqueue(a[j]);
            if(commands.DeclaringType.IsInstanceOfType(running)&&queued.Add(running)){scripts.Enqueue(running);scanned=false;}
        }
        var budget=Stopwatch.StartNew();
        for(int i=0;i<320&&budget.ElapsedMilliseconds<5;i++){
          if(priority.Count>0){Register(priority.Dequeue(),true,b);continue;}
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
        if(bloqueados.Contains(f.Slot)||String.IsNullOrWhiteSpace(dst)||dst.Length>4800||dst.IndexOf('\0')>=0||dst==f.Source||dst=="CANCEL_BRANCH")return false;
        if(f.Direct!=null){
          Dictionary<FieldInfo,Campo> ds;Campo current;
          return directSeen.TryGetValue(f.Slot,out ds)&&ds.TryGetValue(f.Direct,out current)&&Object.ReferenceEquals(current,f)&&(f.Kind=="layout"||f.Kind=="glossary")&&f.Direct.FieldType==typeof(string)&&(string)f.Direct.GetValue(f.Slot)==f.Source;
        }
        var a=attrList.GetValue(f.Command) as IList;if(a==null||a.Count<=f.Index||!Object.ReferenceEquals(a[f.Index],f.Slot))return false;
        string type=commandType.GetValue(f.Command).ToString();
        return ChoiceCount(a,type)==f.Count && Role(type,f.Index,f.Count)==f.Kind && (string)value.GetValue(f.Slot)==f.Source;
    }
    void Apply(StringBuilder b){
        var p=Path.Combine(folder,"answers");if(!File.Exists(p))return;
        using(var f=new FileStream(p,FileMode.Open,FileAccess.Read,FileShare.ReadWrite)){
            if(f.Length<=pos)return;
            f.Position=pos;byte[] buf=new byte[Math.Min(131072,(int)Math.Min(f.Length-pos,131072))];int len=f.Read(buf,0,buf.Length);
            int start=0,n=0;
            for(int i=0;i<len&&n<128;i++)if(buf[i]==10){
                int z=i-start;string line=Encoding.ASCII.GetString(buf,start,z);pos+=z+1;start=i+1;n++;
                string[] a=line.Split('\t');int id;Campo c;
                if(a.Length!=3||!Int32.TryParse(a[0],out id)||!fields.TryGetValue(id,out c)||c.Last!=null)continue;
                try{
                  string src=Dec(a[1]),dst=Dec(a[2]);
                  if(src!=c.Source||!Valid(c,dst)){b.Append("SKIP\t").Append(id).Append('\n');continue;}
                  FieldInfo vf=c.Direct??value;
                  vf.SetValue(c.Slot,dst);
                  if((string)vf.GetValue(c.Slot)==dst){
                    c.Last=dst;b.Append("A\t").Append(id).Append('\n');
                    if(c.Kind=="layout"){
                      layoutApplied++;
                      // No refrescar los renderizadores dinámicos: se conserva el parser nativo.
                      if(src.IndexOfAny(new[]{'\\','[',']','{','}'})<0&&dst.IndexOfAny(new[]{'\\','[',']','{','}'})<0)layoutTranslations[src]=dst;
                    }else if(c.Kind=="glossary")glossaryApplied++;
                  }
                }catch(ArgumentException){}
            }
        }
    }
    public bool Step(){
        if(!active||!File.Exists(Path.Combine(folder,"ia-session-v3")))return false;
        try{
            if(!ready&&!Setup())return true;
            if(!Object.ReferenceEquals(gameType.GetField("catalog").GetValue(game),cat)){ready=false;visited.Clear();queued.Clear();scripts.Clear();priority.Clear();seen.Clear();fields.Clear();bloqueados.Clear();directSeen.Clear();layoutTranslations.Clear();activeScript=null;scanCommands=null;scanned=false;return true;}
            if(IsLoading())return true;
            phase="eventos";
            var b=new StringBuilder();
            ++tick;
            if(tick%150==0)Refresh();
            if(needDisplay||tick%600==0){ReadDisplay(b);needDisplay=false;}
            Inspect(b);if(tick%2==0&&scanned)Apply(b);
            if(tick%40==0)RefreshVisible();
            if(tick==1||tick%30==0)b.Append("DISPLAY\t").Append(layoutFields).Append('\t').Append(glossaryFields).Append('\t').Append(layoutApplied).Append('\t').Append(glossaryApplied).Append('\t').Append(renderApplied).Append('\n');
            if(tick==1||tick%30==0)b.Append("PROG\t").Append(tick).Append('\t').Append(visited.Count).Append('\t').Append(inspected).Append('\t').Append(scripts.Count).Append('\n');
            Send(b);
            return true;
        }catch(Exception e){Faulted=true;try{File.WriteAllText(Path.Combine(folder,"bridge-error"),"CATALOGO_"+phase+"_"+(e.InnerException??e).GetType().Name);}catch{}return false;}
    }
 }
}
