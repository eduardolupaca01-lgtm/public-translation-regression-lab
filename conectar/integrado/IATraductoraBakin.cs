// Adaptador para la API de eventos de Bakin. No toca archivos del proyecto.
using System;
using System.IO;
using System.Collections.Generic;
using System.Text;
using Yukar.Engine;
using Script = Yukar.Common.Rom.Script;
namespace Bakin {
 public sealed class IATraductoraBakin : BakinObject {
    sealed class Field {
        public Script.StringAttr Slot;
        public string Source, Last;
        public bool Choice;
    }
    readonly Dictionary<int,Field> fields = new Dictionary<int,Field>();
    readonly HashSet<Script.StringAttr> seen = new HashSet<Script.StringAttr>();
    readonly Queue<Script.Command> queue = new Queue<Script.Command>();
    static readonly Encoding Utf8 = new UTF8Encoding(false,true);
    string folder;
    int tick, revision, read, sent;
    static string Encode(string s){return Convert.ToBase64String(Utf8.GetBytes(s));}
    static string Decode(string s){return Utf8.GetString(Convert.FromBase64String(s));}
    void Send(string line){
        using(var f=new FileStream(Path.Combine(folder,"requests"),FileMode.Append,FileAccess.Write,FileShare.ReadWrite)){
            var b=Utf8.GetBytes(line+"\n");f.Write(b,0,b.Length);
        }
    }
    void Catalog(){
        foreach(Script s in catalog.getFilteredItemList<Script>())
            if(s!=null && s.commands!=null)
                foreach(var c in s.commands)if(c!=null && queue.Count<300000 &&
                    (c.type==Script.Command.FuncType.MESSAGE || c.type==Script.Command.FuncType.DIALOGUE ||
                     c.type==Script.Command.FuncType.CHOICES))queue.Enqueue(c);
    }
    public override void Start(){
        try{
            folder=Environment.GetEnvironmentVariable("IA_BAKIN_SESSION");
            if(String.IsNullOrEmpty(folder)||!Directory.Exists(folder)||!File.Exists(Path.Combine(folder,"ia-session-v3"))){folder=null;return;}
            Send("READY");Catalog();
        }catch{folder=null;}
    }
    void Request(Script.Command cmd,int i,bool choice,StringBuilder batch){
        var a=cmd.attrList[i] as Script.StringAttr;
        if(a==null||a.GetType()!=typeof(Script.StringAttr)||String.IsNullOrWhiteSpace(a.value)||
           a.value.Length>1200||a.value==Script.CANCEL_BRANCH_NAME||!seen.Add(a))return;
        int id=++sent;
        fields.Add(id,new Field{Slot=a,Source=a.value,Choice=choice});
        batch.Append("Q\t").Append(id).Append(choice?"\tchoice\t":"\tdialogue\t").Append(Encode(a.value)).Append('\n');
    }
    void Process(){
        var batch=new StringBuilder();
        for(int n=0;n<96 && queue.Count>0 && sent<150000;n++){
            var cmd=queue.Dequeue();
            var a=cmd.attrList;
            if(a==null||a.Count==0)continue;
            if(cmd.type==Script.Command.FuncType.MESSAGE || cmd.type==Script.Command.FuncType.DIALOGUE){
                Request(cmd,0,false,batch); // El resto puede incluir hablantes, expresiones, posición o retrato.
            }else if(cmd.type==Script.Command.FuncType.CHOICES && a[0] is Script.IntAttr){
                int count=a[0].GetInt();
                if(count<=0||count>32||a.Count<=count)continue;
                for(int i=1;i<=count;i++)Request(cmd,i,true,batch);
            }
        }
        if(batch.Length>0)Send(batch.ToString().TrimEnd('\n'));
    }
    void Apply(){
        string name=Path.Combine(folder,"answers");
        if(!File.Exists(name))return;
        var batch=new StringBuilder();
        using(var f=new FileStream(name,FileMode.Open,FileAccess.Read,FileShare.ReadWrite)){
            if(f.Length<=read)return;
            f.Position=read;
            using(var rd=new StreamReader(f,Utf8,false)){
                for(int k=0;k<96;k++){
                    string s=rd.ReadLine();
                    if(s==null||s.Length>20000||read+s.Length+1>f.Length)break;
                    read+=s.Length+1;
                    string[] a=s.Split('\t');int id;Field target;
                    if(a.Length!=3||!Int32.TryParse(a[0],out id)||!fields.TryGetValue(id,out target))continue;
                    string src=Decode(a[1]), dst=Decode(a[2]);
                    if(src!=target.Source||target.Slot.value!=src||src==dst||dst.Length>2400||String.IsNullOrWhiteSpace(dst)||
                        dst==Script.CANCEL_BRANCH_NAME||dst.IndexOf('\0')>=0)continue;
                    target.Last=dst;target.Slot.value=dst;
                    if(target.Slot.value==dst)batch.Append("A\t").Append(id).Append('\n');
                }
            }
        }
        if(batch.Length>0)Send(batch.ToString().TrimEnd('\n'));
    }
    public override void BeforeUpdate(){
        if(folder==null)return;
        try{
            if(++tick%4==0)Apply();
            if(queue.Count!=0)Process();
            else if(tick%600==0 && revision++<120)Catalog();
        }catch{folder=null;}
    }
    public override void Destroy(){
        foreach(var f in fields.Values)if(f.Last!=null && f.Slot.value==f.Last)f.Slot.value=f.Source;
        fields.Clear();seen.Clear();queue.Clear();folder=null;
    }
 }
}
