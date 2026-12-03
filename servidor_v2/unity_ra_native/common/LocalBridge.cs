using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Runtime.Serialization;
using System.Runtime.Serialization.Json;
using System.Security.Cryptography;
using System.Text;
using System.Threading;

namespace UnityRA.Native
{
    [DataContract] sealed class Owner
    {
        [DataMember(Name="schema")] public string Schema;
        [DataMember(Name="game_sha256")] public string Game;
        [DataMember(Name="plan_sha256")] public string Plan;
        [DataMember(Name="engine_sha256")] public Dictionary<string,string> Engine;
    }
    [DataContract] sealed class PlanRecord
    {
        [DataMember(Name="schema")] public string Schema;
        [DataMember(Name="game_sha256")] public string Game;
        [DataMember(Name="startup_seconds")] public int Startup;
        [DataMember(Name="units")] public PlannedUnit[] Units;
    }
    [DataContract] sealed class Descriptor
    {
        [DataMember(Name="schema")] public string Schema;
        [DataMember(Name="nonce")] public string Nonce;
        [DataMember(Name="parent")] public int Parent;
        [DataMember(Name="port")] public int Port;
        [DataMember(Name="token")] public string Token;
    }
    [DataContract] sealed class Status
    {
        [DataMember(Name="schema")] public string Schema;
        [DataMember(Name="game_sha256")] public string Game;
        [DataMember(Name="plan_sha256")] public string Plan;
        [DataMember(Name="startup_released")] public bool Released;
        [DataMember(Name="state")] public string State;
    }
    public static class Wire
    {
        static DataContractJsonSerializer Serializer(Type t) { return new DataContractJsonSerializer(t,new DataContractJsonSerializerSettings{UseSimpleDictionaryFormat=true,MaxItemsInObjectGraph=1500000}); }
        public static byte[] Encode<T>(T value){using(var m=new MemoryStream()){Serializer(typeof(T)).WriteObject(m,value);return m.ToArray();}}
        public static T Decode<T>(byte[] bytes){using(var m=new MemoryStream(bytes,false))return (T)Serializer(typeof(T)).ReadObject(m);}
    }
    public sealed class LocalBridge : ITranslationBridge
    {
        sealed class Job { public Unit Unit;public Reply Reply;public DateTime Retry;public int Attempts; }
        readonly object sync=new object();
        readonly Dictionary<string,Job> jobs=new Dictionary<string,Job>(StringComparer.Ordinal);
        readonly Queue<string> pending=new Queue<string>();
        readonly string gameExe,backend;
        readonly Action<string> log;
        readonly Thread thread;
        volatile bool stopped,connected,released,finished;
        string revision="";
        PresentationStats latestStats;
        PlanIndex plan=new PlanIndex(null);
        const int MaxJobs=8192;
        public bool Connected { get { return connected; } }
        public bool StartupReleased { get { return released; } }
        public string Revision { get { lock(sync)return revision; } }
        public PlanIndex Plan { get { lock(sync)return plan; } }
        public LocalBridge(string exe,string selectedBackend,Action<string> report)
        {
            gameExe=exe;backend=selectedBackend;log=report??(_=>{});
            thread=new Thread(Run){IsBackground=true,Name="UnityRA-local-bridge"};thread.Start();
        }
        public bool Enqueue(Unit unit)
        {
            lock(sync)
            {
                if(stopped||string.IsNullOrEmpty(revision))return false;
                var key=unit.Key;
                if(jobs.ContainsKey(key))return true;
                if(finished)return false;
                if(jobs.Count>=MaxJobs)return false;
                jobs.Add(key,new Job{Unit=unit,Retry=DateTime.UtcNow});
                pending.Enqueue(key);Monitor.PulseAll(sync);return true;
            }
        }
        public Reply Read(Unit unit)
        {
            lock(sync){Job job;return jobs.TryGetValue(unit.Key,out job)?job.Reply:null;}
        }
        static bool Physical(string path)
        {
            var p=Path.GetFullPath(path);
            if(!File.Exists(p))return false;
            for(var item=p;!string.IsNullOrEmpty(item);item=Path.GetDirectoryName(item))
            {
                if((File.GetAttributes(item)&FileAttributes.ReparsePoint)!=0)return false;
                var parent=Path.GetDirectoryName(item);if(parent==item)break;
            }
            return true;
        }
        static byte[] ReadBounded(string path,int cap)
        {
            if(!Physical(path))throw new IOException("file unsafe");
            using(var f=File.OpenRead(path))
            {
                if(f.Length>cap)throw new IOException("file limit");
                var bytes=new byte[(int)f.Length];
                var at=0;while(at<bytes.Length){var n=f.Read(bytes,at,bytes.Length-at);if(n==0)throw new IOException("file short");at+=n;}
                if(f.ReadByte()!=-1)throw new IOException("file changed");
                return bytes;
            }
        }
        static string HashFile(string path,long max)
        {
            if(!Physical(path))throw new IOException("file unsafe");
            using(var f=File.OpenRead(path))
            using(var sha=SHA256.Create())
            {
                if(f.Length<=0||f.Length>max)throw new IOException("file limit");
                return Identity.Hex(sha.ComputeHash(f));
            }
        }
        static string Digest(byte[] b){using(var s=SHA256.Create())return Identity.Hex(s.ComputeHash(b));}
        static string Nonce(){var b=new byte[16];using(var rng=RandomNumberGenerator.Create())rng.GetBytes(b);return Identity.Hex(b);}
        static string Quote(string s)
        {
            // A Windows filename cannot contain double quotes. The selected
            // path ends in .exe, so no trailing separator ambiguity.
            if(s.IndexOf('"')>=0||s.IndexOf('\0')>=0)throw new IOException("argument invalid");
            return "\""+s+"\"";
        }
        public void Report(PresentationStats stats){lock(sync){latestStats=stats;}}
        static byte[] Response(HttpClient client,Descriptor d,string route,byte[] body)
        {
            using(var request=new HttpRequestMessage(body==null?HttpMethod.Get:HttpMethod.Post,"http://127.0.0.1:"+d.Port+route))
            {
                request.Headers.Add("X-IA-Token",d.Token);
                if(body!=null)
                {
                    if(body.Length>32768)throw new IOException("request limit");
                    request.Content=new ByteArrayContent(body);
                    request.Content.Headers.ContentType=new System.Net.Http.Headers.MediaTypeHeaderValue("application/json");
                }
                using(var response=client.SendAsync(request).GetAwaiter().GetResult())
                {
                    if(response.StatusCode!=HttpStatusCode.OK)throw new IOException("local response");
                    var raw=response.Content.ReadAsByteArrayAsync().GetAwaiter().GetResult();
                    if(raw.Length>32768)throw new IOException("response limit");
                    return raw;
                }
            }
        }
        void Run()
        {
            var budget=new RecoveryBudget();
            try
            {
                while(!stopped)
                {
                    if(!RunAttempt())break;
                    int delay=budget.NextDelay(true);
                    if(delay==0)break;
                    log("RA06_WORKER_RESTART");
                    lock(sync)
                    {
                        pending.Clear();
                        foreach(var pair in jobs)
                        {
                            var job=pair.Value;
                            if(job.Reply!=null)continue; // validated ready or terminal
                            job.Attempts=0;job.Retry=DateTime.UtcNow;
                            pending.Enqueue(pair.Key);
                        }
                    }
                    var wait=Stopwatch.StartNew();
                    while(!stopped&&wait.ElapsedMilliseconds<delay)Thread.Sleep(50);
                }
            }
            finally{connected=false;finished=true;}
        }
        bool RunAttempt()
        {
            Process worker=null;
            try
            {
                var exe=Path.GetFullPath(gameExe);
                var side=Path.Combine(Path.GetDirectoryName(exe),"UnityRA");
                var engine=Path.Combine(side,"engine","IATraductora.exe");
                var owner=Wire.Decode<Owner>(ReadBounded(Path.Combine(side,"translation-owner-v1.json"),65536));
                var gameHash=HashFile(exe,2L<<30);
                string workerSha;
                if(owner.Schema!="unity-ra-translation-owner-v1"||owner.Game!=gameHash||!Identity.IsSha(owner.Plan)||owner.Engine==null||!owner.Engine.TryGetValue("IATraductora.exe",out workerSha)||!Identity.IsSha(workerSha)||HashFile(engine,900L<<20)!=workerSha)
                    throw new IOException("owner invalid");
                var raw=ReadBounded(Path.Combine(side,"preparation-v1.json"),16<<20);
                if(Digest(raw)!=owner.Plan)throw new IOException("plan hash");
                var p=Wire.Decode<PlanRecord>(raw);
                if(p.Schema!="unity-ra-preparation-v1"||p.Game!=gameHash||p.Startup!=25||p.Units==null||p.Units.Length>100000)throw new IOException("plan invalid");
                // Runtime revision is deliberately separate from static assets.
                // Use current player/managed/IL2CPP markers as additional
                // evidence; this is not a full hash of every game resource.
                var markers=new List<string>{gameHash,owner.Plan,backend,workerSha};
                var root=Path.GetDirectoryName(exe);var data=Path.Combine(root,Path.GetFileNameWithoutExtension(exe)+"_Data");
                foreach(var marker in new[]{Path.Combine(root,"UnityPlayer.dll"),Path.Combine(root,"GameAssembly.dll"),Path.Combine(data,"Managed","Assembly-CSharp.dll"),Path.Combine(data,"globalgamemanagers"),Path.Combine(data,"il2cpp_data","Metadata","global-metadata.dat")})
                    if(File.Exists(marker))markers.Add(HashFile(marker,2L<<30));
                if(stopped)return false;
                var checkedRevision=Identity.Hash(markers.ToArray());
                lock(sync)
                {
                    if(revision!=""&&revision!=checkedRevision)return false;
                    plan=new PlanIndex(p.Units);revision=checkedRevision;
                }
                var nonce=Nonce();
                int pid;using(var self=Process.GetCurrentProcess())pid=self.Id;
                var info=new ProcessStartInfo(engine,"--unity-ra-exe "+Quote(exe)+" --unity-ra-session "+nonce+" --parent-pid "+pid)
                {UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=root};
                worker=Process.Start(info);
                if(worker==null)throw new IOException("worker start");
                var descriptorPath=Path.Combine(side,"session-"+nonce+".json");
                var watch=Stopwatch.StartNew();
                Descriptor d=null;
                while(!stopped&&!worker.HasExited&&watch.Elapsed.TotalSeconds<120)
                {
                    if(File.Exists(descriptorPath))
                    {
                        d=Wire.Decode<Descriptor>(ReadBounded(descriptorPath,8192));
                        if(d.Schema!="unity-ra-session-v1"||d.Nonce!=nonce||d.Parent!=pid||d.Port<1024||d.Port>65535||!Identity.IsSha(d.Token))throw new IOException("descriptor invalid");
                        break;
                    }
                    Thread.Sleep(100);
                }
                if(stopped){worker.Dispose();return false;}
                if(d==null)throw new IOException("worker not ready");
                using(var http=new HttpClient(new HttpClientHandler{UseProxy=false,AllowAutoRedirect=false,UseCookies=false}))
                {
                    http.Timeout=TimeSpan.FromSeconds(2);
                    http.MaxResponseContentBufferSize=32768;
                    var nextStatus=DateTime.MinValue;
                    var nextPresentation=DateTime.MinValue;
                    int failures=0;
                    while(!stopped&&!worker.HasExited)
                    {
                        try
                        {
                            if(DateTime.UtcNow>=nextStatus)
                            {
                                var status=Wire.Decode<Status>(Response(http,d,"/status",null));
                                if(status.Schema!="unity-ra-status-v1"||status.Game!=gameHash||status.Plan!=owner.Plan)throw new IOException("status identity");
                                connected=true;released=released||status.Released;nextStatus=DateTime.UtcNow.AddMilliseconds(500);
                                if(status.State=="failed"||status.State=="stopped")break;
                            }
                            if(DateTime.UtcNow>=nextPresentation)
                            {
                                PresentationStats stats;lock(sync)stats=latestStats;
                                if(stats!=null)
                                {
                                    // Old or incompatible worker telemetry must not disable translation.
                                    try{Response(http,d,"/presentation",Wire.Encode(stats));}catch(Exception){}
                                }
                                nextPresentation=DateTime.UtcNow.AddSeconds(5);
                            }
                            Job job=null;string key=null;
                            lock(sync)
                            {
                                // FIFO rotation avoids starving visible requests.
                                var count=pending.Count;
                                while(count-->0)
                                {
                                    var k=pending.Dequeue();var j=jobs[k];
                                    if(j.Retry<=DateTime.UtcNow){job=j;key=k;break;}
                                    pending.Enqueue(k);
                                }
                                if(job==null)Monitor.Wait(sync,50);
                            }
                            if(job!=null)
                            {
                                Reply answer;
                                try{answer=Wire.Decode<Reply>(Response(http,d,"/request",Wire.Encode(job.Unit)));}
                                catch{lock(sync){job.Retry=DateTime.UtcNow.AddMilliseconds(500);pending.Enqueue(key);}throw;}
                                lock(sync)
                                {
                                    if(answer.State=="pending"||answer.State=="not-prepared")
                                    {
                                        if(++job.Attempts<300){job.Retry=DateTime.UtcNow.AddMilliseconds(350);pending.Enqueue(key);}
                                        else job.Reply=new Reply{State="rejected",Text=job.Unit.Text};
                                    }
                                    else if(answer.State=="ready"||answer.State=="rejected"||answer.State=="failed")job.Reply=answer;
                                    else job.Reply=new Reply{State="rejected",Text=job.Unit.Text};
                                }
                            }
                            failures=0;
                        }
                        catch(Exception)
                        {
                            connected=false;
                            if(++failures>=8)break;
                            Thread.Sleep(250);
                        }
                    }
                }
            }
            catch(Exception){log("RA06_LOCAL_BRIDGE_UNAVAILABLE");}
            finally{connected=false;}
            // Never start a second worker while the original is alive.
            // Failed validation before Process.Start is not retryable.
            bool exited=false;
            if(worker!=null)
            {
                try{exited=worker.HasExited;}catch(Exception){}
                finally{worker.Dispose();}
            }
            return !stopped&&exited;
        }
        public void Dispose()
        {
            stopped=true;lock(sync)Monitor.PulseAll(sync);
            // Never wait on inference, kill a game or block the render thread.
            // Worker follows the actual game HANDLE and exits when it closes.
        }
    }
}
