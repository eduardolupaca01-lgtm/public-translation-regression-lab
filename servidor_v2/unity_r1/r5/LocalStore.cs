// Unity-owned polling client. Owner invokes Pump every frame and Dispose on exit.
// A verified host supplies the private loopback session; never logs credentials.
#if IA_UNITY_R5_NATIVE
using System;
using System.Collections.Generic;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;
namespace Servidor.UnityR5 {
    public sealed class LocalStore : ITranslationStore, IDisposable {
        sealed class Entry {
            public Line Line;public Priority Priority;public int Sent=3,Failures;
            public string Job,Answer;public double Next;public bool Rejected;
            public UnityWebRequest Active;public bool IsRequest;
        }
        [Serializable] sealed class Submit {public string context,line_id,language,source;public int priority;}
        [Serializable] sealed class Poll {public string id;}
        [Serializable] sealed class Response {public string id,state,translated;}
        [Serializable] public sealed class PreparationStatus {
            public string schema,game_sha256,plan_sha256,model,phase,gate_reason;
            public int files_scanned,total,done,ready,rejected,pending;
            public int initial_total,initial_done,initial_ready,initial_rejected,remaining_seconds;
            public bool inventory_complete,gate_active;
        }
        [Serializable] sealed class PreparationEnvelope {
            public string schema;
            public PreparationStatus preparation;
        }
        readonly Dictionary<string,Entry> entries=new Dictionary<string,Entry>(StringComparer.Ordinal);
        readonly ResidentWindow<string> resident=new ResidentWindow<string>(4096);
        readonly string endpoint,token;bool closed;
        UnityWebRequest statusRequest,skipRequest;
        PreparationStatus preparationStatus;
        double nextStatusPoll;
        public PreparationStatus Preparation {get{return preparationStatus;}}
        public LocalStore(int port,string sessionToken){
            if(port<1024||port>65535||String.IsNullOrEmpty(sessionToken)||sessionToken.Length!=64)throw new ArgumentException("session");
            foreach(char c in sessionToken)if(!Uri.IsHexDigit(c))throw new ArgumentException("session");
            endpoint="http://127.0.0.1:"+port;token=sessionToken;
        }
        static string Key(Line l){return l.Context.Length+":"+l.Context+l.Id.Length+":"+l.Id+l.Language+":"+l.Text;}
        public void Request(Line line,Priority priority){
            if(closed||line==null)return;
            if(line.Text.Length>100000||line.Context.Length>512||line.Id.Length>512)return;
            string key=Key(line);Entry e;
            string evicted;
            bool admitted=resident.Admit(key,delegate(string old){
                Entry previous=entries[old];
                return previous.Active==null&&(previous.Answer!=null||previous.Rejected||
                    (priority==Priority.Current&&previous.Priority!=Priority.Current));
            },out evicted);
            if(!admitted)return; // temporary backpressure, not an inventory ceiling
            if(evicted!=null)entries.Remove(evicted);
            if(!entries.TryGetValue(key,out e)){
                e=new Entry{Line=line,Priority=priority};entries.Add(key,e);
            } else if((int)priority<(int)e.Priority){e.Priority=priority;e.Next=0;}
        }
        public string Lookup(Line line){
            if(closed||line==null)return null;
            if(InvariantLabels.IsKnown(line))return line.Text;
            // A frame can recover a previously evicted entry from durable memory.
            Request(line,Priority.Current);
            Entry e;return entries.TryGetValue(Key(line),out e)?e.Answer:null;
        }
        public int Ready {get{int n=0;foreach(Entry e in entries.Values)if(e.Answer!=null)n++;return n;}}
        public int Rejected {get{int n=0;foreach(Entry e in entries.Values)if(e.Rejected)n++;return n;}}
        public void Pump(double now){
            if(closed||Double.IsNaN(now)||Double.IsInfinity(now))return;
            PollPreparation(now);
            int active=0;
            foreach(Entry e in entries.Values){
                if(e.Active==null)continue;
                if(!e.Active.isDone){active++;continue;}
                Complete(e,now);
            }
            if(active>=4)return;
            var list=new List<Entry>();
            foreach(Entry e in entries.Values)if(e.Active==null&&e.Answer==null&&!e.Rejected&&e.Next<=now)list.Add(e);
            list.Sort(delegate(Entry a,Entry b){return ((int)a.Priority).CompareTo((int)b.Priority);});
            foreach(Entry e in list){
                if(active>=4)break;
                bool submit=e.Job==null||e.Sent>(int)e.Priority;
                string json=submit?JsonUtility.ToJson(new Submit{context=e.Line.Context,line_id=e.Line.Id,language=e.Line.Language,source=e.Line.Text,priority=(int)e.Priority}):
                    JsonUtility.ToJson(new Poll{id=e.Job});
                byte[] bytes=Encoding.UTF8.GetBytes(json);
                if(bytes.Length>1024*1024){e.Rejected=true;continue;}
                e.IsRequest=submit;
                var request=new UnityWebRequest(endpoint+(submit?"/v1/request":"/v1/result"),"POST");
                request.uploadHandler=new UploadHandlerRaw(bytes);request.downloadHandler=new DownloadHandlerBuffer();
                request.SetRequestHeader("Content-Type","application/json");request.SetRequestHeader("X-IA-Token",token);
                request.redirectLimit=0;request.timeout=5;
                try{request.SendWebRequest();e.Active=request;if(submit)e.Sent=(int)e.Priority;active++;}
                catch(Exception){request.Dispose();Retry(e,now);}
            }
        }
        public static PreparationStatus ParsePreparationEnvelope(string json){
            if(String.IsNullOrEmpty(json)||json.Length>65536)return null;
            try{
                PreparationEnvelope envelope=JsonUtility.FromJson<PreparationEnvelope>(json);
                if(envelope==null||envelope.schema!="ia-unity-mailbox-v1"||envelope.preparation==null||
                    envelope.preparation.schema!="ia-unity-r52-progress-v1")return null;
                return envelope.preparation;
            }catch(ArgumentException){return null;}
        }
        public static PreparationStatus ParsePreparationSkip(string json){
            if(String.IsNullOrEmpty(json)||json.Length>65536)return null;
            try{
                PreparationStatus status=JsonUtility.FromJson<PreparationStatus>(json);
                return status!=null&&status.schema=="ia-unity-r52-progress-v1"?status:null;
            }catch(ArgumentException){return null;}
        }
        bool RequestSucceeded(UnityWebRequest request){
#if UNITY_2020_2_OR_NEWER
            return request.result==UnityWebRequest.Result.Success;
#else
            return !request.isNetworkError&&!request.isHttpError;
#endif
        }
        void PollPreparation(double now){
            if(skipRequest!=null&&skipRequest.isDone){
                UnityWebRequest request=skipRequest;skipRequest=null;
                try{
                    if(RequestSucceeded(request)&&request.downloadedBytes<=65536)
                        preparationStatus=ParsePreparationSkip(request.downloadHandler.text);
                }finally{request.Dispose();}
                if(statusRequest!=null){statusRequest.Abort();statusRequest.Dispose();statusRequest=null;}
                nextStatusPoll=now+.35;
            }
            if(statusRequest!=null&&statusRequest.isDone){
                UnityWebRequest request=statusRequest;statusRequest=null;
                try{
                    if(RequestSucceeded(request)&&request.downloadedBytes<=65536)
                        preparationStatus=ParsePreparationEnvelope(request.downloadHandler.text);
                }finally{request.Dispose();}
                nextStatusPoll=now+.35;
            }
            if(statusRequest==null&&skipRequest==null&&now>=nextStatusPoll){
                var request=UnityWebRequest.Get(endpoint+"/v1/status");
                request.redirectLimit=0;request.timeout=5;
                request.SetRequestHeader("X-IA-Token",token);
                try{request.SendWebRequest();statusRequest=request;}
                catch(Exception){request.Dispose();nextStatusPoll=now+.5;}
            }
        }
        public void SkipPreparation(){
            if(closed||skipRequest!=null)return;
            if(statusRequest!=null){statusRequest.Abort();statusRequest.Dispose();statusRequest=null;}
            byte[] bytes=Encoding.UTF8.GetBytes("{}");
            var request=new UnityWebRequest(endpoint+"/v1/preparation/skip","POST");
            request.uploadHandler=new UploadHandlerRaw(bytes);
            request.downloadHandler=new DownloadHandlerBuffer();
            request.SetRequestHeader("Content-Type","application/json");
            request.SetRequestHeader("X-IA-Token",token);
            request.redirectLimit=0;request.timeout=5;
            try{request.SendWebRequest();skipRequest=request;}
            catch(Exception){request.Dispose();}
        }
        static bool ValidId(string id){if(id==null||id.Length!=64)return false;foreach(char c in id)if(!Uri.IsHexDigit(c))return false;return true;}
        void Retry(Entry e,double now){e.Failures++;e.Sent=3;e.Next=now+Math.Min(5,e.Failures*.5);if(e.Failures>=5)e.Rejected=true;}
        void Complete(Entry e,double now){
            UnityWebRequest request=e.Active;e.Active=null;
            try {
#if UNITY_2020_2_OR_NEWER
                bool ok=request.result==UnityWebRequest.Result.Success;
#else
                bool ok=!request.isNetworkError&&!request.isHttpError;
#endif
                if(!ok){if(request.responseCode==400||request.responseCode==403||request.responseCode==404)e.Rejected=true;else Retry(e,now);return;}
                if(request.downloadedBytes>1024*1024){e.Rejected=true;return;}
                Response reply;
                try{reply=JsonUtility.FromJson<Response>(request.downloadHandler.text);}catch(ArgumentException){e.Rejected=true;return;}
                if(reply==null||!ValidId(reply.id)||(e.Job!=null&&e.Job!=reply.id)){e.Rejected=true;return;}
                e.Job=reply.id;e.Failures=0;
                if(reply.state=="done"&&!String.IsNullOrEmpty(reply.translated)){e.Answer=reply.translated;return;}
                if(reply.state=="pending"||reply.state=="running"){e.Next=now+.15;return;}
                e.Rejected=true;
            } finally{request.Dispose();}
        }
        public void Dispose(){
            if(closed)return;closed=true;
            if(statusRequest!=null){statusRequest.Abort();statusRequest.Dispose();statusRequest=null;}
            if(skipRequest!=null){skipRequest.Abort();skipRequest.Dispose();skipRequest=null;}
            foreach(Entry e in entries.Values)if(e.Active!=null){e.Active.Abort();e.Active.Dispose();e.Active=null;}
            entries.Clear();resident.Clear();
        }
    }
}
#endif
