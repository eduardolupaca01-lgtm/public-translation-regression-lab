// Actual frozen worker and genuine OPUS; controlled .NET slots, NOT Unity rendering.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Net;
using System.Text;
using System.Text.Json;
using System.Threading;
using Servidor.UnityR5;
using Servidor.UnityR8;
using Servidor.UnityR30;
using Servidor.UnityR33;
class LiveProbe {
    static void Check(bool ok,string code){if(!ok)throw new InvalidOperationException(code);}
    sealed class Store:ITranslationStore {
        sealed class Entry {public string Id,State,Answer;public Line Line;}
        readonly int port;readonly string token;readonly bool reopened;
        readonly Dictionary<string,Entry> entries=new Dictionary<string,Entry>();
        public int Requests{get;private set;}
        public int InitialHits{get;private set;}
        public Store(int p,string t,bool r){port=p;token=t;reopened=r;}
        string Key(Line l){return l.Context+"|"+l.Id+"|"+l.Language+"|"+l.Text;}
        JsonDocument Post(string route,object body){
            byte[] raw=Encoding.UTF8.GetBytes(JsonSerializer.Serialize(body));
            var request=(HttpWebRequest)WebRequest.Create("http://127.0.0.1:"+port+route);
            request.Proxy=null;request.AllowAutoRedirect=false;request.Timeout=5000;request.ReadWriteTimeout=5000;
            request.Method="POST";request.ContentType="application/json";
            request.Headers["X-IA-Token"]=token;request.ContentLength=raw.Length;
            using(var stream=request.GetRequestStream())stream.Write(raw,0,raw.Length);
            using(var response=request.GetResponse())using(var stream=response.GetResponseStream())return JsonDocument.Parse(stream);
        }
        void Read(Entry e,JsonDocument doc){
            var root=doc.RootElement;
            string id=root.GetProperty("id").GetString(),state=root.GetProperty("state").GetString();
            Check(!String.IsNullOrEmpty(id)&&id.Length==64&&(e.Id==null||e.Id==id),"R33_JOB_ID");
            Check(state=="pending"||state=="running"||state=="done","R33_JOB_STATE");
            e.Id=id;e.State=state;
            if(state=="done"){
                e.Answer=root.GetProperty("translated").GetString();
                Check(Corpus.Valid(e.Line,e.Answer),"R33_NEURAL_QUALITY");
            }
        }
        public void Request(Line l,Priority p){
            if(entries.ContainsKey(Key(l)))return;
            Check(l.Id!="choice","R33_INVARIANT_REQUEST");
            var e=new Entry{Line=l};
            using(var doc=Post("/v1/request",new {context=l.Context,line_id=l.Id,language=l.Language,source=l.Text,priority=(int)p}))Read(e,doc);
            Requests++;
            if(e.State=="done")InitialHits++;
            Check(!reopened||e.State=="done","R33_CACHE_REOPEN_NOT_READY");
            entries.Add(Key(l),e);
        }
        public string Lookup(Line l){
            Entry e;if(!entries.TryGetValue(Key(l),out e))return null;
            if(e.State!="done")using(var doc=Post("/v1/result",new {id=e.Id}))Read(e,doc);
            return e.Answer;
        }
    }
    sealed class Slot:IRenderSlot {
        readonly string id;public string Value;public int Writes;
        public Slot(string key,string text){id=key;Value=text;}
        public string Id{get{return id;}}public string Current{get{return Value;}}
        public bool Alive{get{return true;}}public bool Editable{get{return false;}}
        public object Capture(){return Value;}
        public bool TrySet(string full){Value=full;Writes++;return true;}
        public void Restore(object before){Value=(string)before;}
    }
    static void Run(string[] args,bool reopen){
        using(var worker=new OwnedRuntime()){
            try{
                worker.Start(args[0],args[1],args[2]);
                int port=0;string token=null;
                var clock=Stopwatch.StartNew();
                while(!worker.TrySession(out port,out token)){
                    Check(!worker.Failed&&clock.Elapsed.TotalSeconds<180,"R33_WORKER_READY");
                    Thread.Sleep(100);
                }
                var store=new Store(port,token,reopen);
                bool visible=true;int hidden=0,reveals=0;
                var first=new FirstAppearance(store,delegate{return clock.Elapsed.TotalSeconds;},
                    delegate{return true;},delegate(bool show){visible=show;if(show)reveals++;else hidden++;});
                var d=new Slot("dialogue",Corpus.Dialogue);
                var n=new Slot("notification",Corpus.Notification);
                var c=new Slot("choice","No");
                var t=new Slot("counter",Corpus.T.FormatOriginal(Corpus.Values("1")));
                first.Begin(new[]{new PresentationUnit(Corpus.D,d),new PresentationUnit(Corpus.N,n),
                    new PresentationUnit(Corpus.C,c),new PresentationUnit(Corpus.T,Corpus.Values("1"),t)},25);
                while(first.State==DisplayState.Waiting){
                    Check(!visible&&d.Writes==0&&n.Writes==0&&t.Writes==0,"R33_PARTIAL_DISPLAY");
                    Thread.Sleep(75);first.Tick();
                }
                Check(first.State==DisplayState.Translated&&visible&&hidden==1&&reveals==1,"R33_FIRST_READY");
                Check(Corpus.Valid(Corpus.D,d.Value)&&Corpus.Valid(Corpus.N,n.Value)&&
                    c.Value=="No"&&t.Value==Corpus.T.FormatTranslated(store.Lookup(Corpus.T.Source),Corpus.Values("1")),"R33_COMPLETE_FRAME");
                first.Close(true);
                Check(d.Value==Corpus.Dialogue&&n.Value==Corpus.Notification&&c.Value=="No"&&t.Value==Corpus.T.FormatOriginal(Corpus.Values("1")),"R33_RESTORE");
                foreach(string count in new[]{"25","1000000"}){
                    t.Value=Corpus.T.FormatOriginal(Corpus.Values(count));
                    Check(first.Begin(new[]{new PresentationUnit(Corpus.T,Corpus.Values(count),t)},0)==DisplayState.Translated,"R33_DYNAMIC_READY");
                    Check(t.Value==Corpus.T.FormatTranslated(store.Lookup(Corpus.T.Source),Corpus.Values(count)),"R33_DYNAMIC_VALUE");
                    first.Close(true);
                    Check(t.Value==Corpus.T.FormatOriginal(Corpus.Values(count)),"R33_DYNAMIC_RESTORE");
                }
                Check(store.Requests==3&&(!reopen||store.InitialHits==3),"R33_TEMPLATE_MEMORY");
                Console.WriteLine(reopen?"UNITY_R33_REAL_OPUS_CONTROLLED_REOPEN_PASS":"UNITY_R33_REAL_OPUS_CONTROLLED_FIRST_PASS");
            }finally{Check(worker.Close(120000),"R33_WORKER_EXIT");}
        }
    }
    static int Main(string[] args){
        if(args.Length!=4||(args[3]!="first"&&args[3]!="reopen"))return 2;
        try{Run(args,args[3]=="reopen");return 0;}
        catch(Exception e){Console.Error.WriteLine(e is InvalidOperationException&&e.Message.StartsWith("R33_")?e.Message:"R33_CONTROLLED_HOST_HELD");return 2;}
    }
}
