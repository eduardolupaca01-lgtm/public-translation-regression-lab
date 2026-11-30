// Test-only real process caller. This host is .NET 8, not a Unity native player.
using System;
using System.IO;
using System.Net;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Threading;
using Servidor.UnityR8;

class OwnerLiveProbe {
    static JsonDocument Post(int port,string token,string route,object body){
        byte[] bytes=Encoding.UTF8.GetBytes(JsonSerializer.Serialize(body));
        var req=(HttpWebRequest)WebRequest.Create("http://127.0.0.1:"+port+route);
        req.Proxy=null;req.AllowAutoRedirect=false;req.Timeout=10000;req.ReadWriteTimeout=10000;
        req.Method="POST";req.ContentType="application/json";req.Headers["X-IA-Token"]=token;req.ContentLength=bytes.Length;
        using(var stream=req.GetRequestStream())stream.Write(bytes,0,bytes.Length);
        using(var res=req.GetResponse())using(var stream=res.GetResponseStream())return JsonDocument.Parse(stream);
    }
    static string Text(JsonDocument doc,string key){return doc.RootElement.GetProperty(key).GetString();}
    static void Check(bool yes,string message){if(!yes)throw new Exception(message);}
    static void Run(string exe,string approval,string manifest,bool reopened){
        var session=new OwnedRuntime();
        try{
            session.Start(exe,approval,manifest);
            int port=0;string token=null;var clock=System.Diagnostics.Stopwatch.StartNew();
            while(!session.TrySession(out port,out token)){
                Check(!session.Failed&&clock.Elapsed.TotalSeconds<180,"UNITY_R8_READY_TIMEOUT_OR_FAILURE");Thread.Sleep(100);
            }
            var sources=new string[]{"<color=#f00>Thank you for your help.</color>","<b>おはようございます。</b> [Enter]"};
            var languages=new string[]{"en","ja"};
            var patterns=new string[]{"gracias|agradezco|agradecemos|ayuda|asistencia","buenos|buen|días|día|hola"};
            for(int i=0;i<sources.Length;i++){
                string id,state,answer=null;
                using(var doc=Post(port,token,"/v1/request",new {context="owned-intro",line_id="line-"+i,language=languages[i],source=sources[i],priority=0})){
                    id=Text(doc,"id");state=Text(doc,"state");
                    if(state=="done")answer=Text(doc,"translated");
                }
                Check(!reopened||state=="done","UNITY_R8_PERSISTENT_REOPEN_NOT_READY");
                clock.Restart();
                while(state=="pending"||state=="running"){
                    Check(clock.Elapsed.TotalSeconds<150,"UNITY_R8_INFERENCE_TIMEOUT");Thread.Sleep(100);
                    using(var doc=Post(port,token,"/v1/result",new {id=id})){
                        Check(Text(doc,"id")==id,"UNITY_R8_JOB_ID");state=Text(doc,"state");
                        if(state=="done")answer=Text(doc,"translated");
                    }
                }
                Check(state=="done"&&answer!=null&&answer!=sources[i]&&Regex.IsMatch(answer,patterns[i],RegexOptions.IgnoreCase),"UNITY_R8_NEURAL_OUTPUT");
                Check(i==0?answer.StartsWith("<color=#f00>")&&answer.EndsWith("</color>"):answer.StartsWith("<b>")&&answer.EndsWith("</b> [Enter]"),"UNITY_R8_CONTROL_BYTES");
            }
            Console.WriteLine(reopened?"UNITY_R8_CSHARP_REOPEN_READY":"UNITY_R8_CSHARP_FROZEN_REAL_OPUS_EN_JA");
        }finally{Check(session.Close(120000),"UNITY_R8_CHILD_DID_NOT_EXIT");}
    }
    static int Main(string[] args){
        if(args.Length!=3)return 2;
        Run(args[0],args[1],args[2],false);Run(args[0],args[1],args[2],true);
        Console.WriteLine("UNITY_R8_CSHARP_OWNED_PROCESS_CLOSED");return 0;
    }
}
