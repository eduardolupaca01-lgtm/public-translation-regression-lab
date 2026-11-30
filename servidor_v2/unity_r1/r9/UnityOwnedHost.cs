// Owner-authorized Unity component; compiled only in an explicitly owned project.
// Worker launch and file verification are off the Unity UI thread. No scene scanning
// or application-wide keyboard interception; the owner binds original controls.
#if IA_UNITY_R9_NATIVE
using System;
using System.Collections.Generic;
using System.Threading;
using UnityEngine;
using Servidor.UnityR5;
using Servidor.UnityR8;
using Servidor.UnityR12;
namespace Servidor.UnityR9 {
    public sealed class UnityOwnedHost : MonoBehaviour {
        readonly DeferredStore deferred=new DeferredStore(512);
        readonly List<SceneFrame> frames=new List<SceneFrame>();
        readonly List<DynamicBinding> dynamicBindings=new List<DynamicBinding>();
        OwnedRuntime runtime;
        LocalStore store;
        Thread startup;
        volatile bool failed,closing;
        SessionPreparation preparation;
        double started;
        public bool WorkerReady {get{return store!=null&&!failed&&!closing;}}
        public bool WorkerFailed {get{return failed;}}
        public SessionPreparation Preparation {get{return preparation;}}
        static double Now(){return Time.realtimeSinceStartup;}
        public void Configure(string gameExe,string approvalSha,string manifestSha){
            if(runtime!=null||closing)throw new InvalidOperationException("session");
            if(Application.platform!=RuntimePlatform.WindowsPlayer)throw new InvalidOperationException("Windows player only");
            runtime=new OwnedRuntime();started=Now();
            preparation=new SessionPreparation(deferred,Now,TextContract.Valid);
            startup=new Thread(delegate(){
                try{runtime.Start(gameExe,approvalSha,manifestSha);}
                catch(Exception){failed=true;}
            });
            startup.IsBackground=true;startup.Start();
        }
        public SceneFrame CreateFrame(Func<bool> owner,Action<bool> existingViewVisibility){
            if(closing)throw new InvalidOperationException("session closed");
            var frame=new SceneFrame(deferred,TextContract.Valid,Now,owner,existingViewVisibility);
            frames.Add(frame);return frame;
        }
        public void RemoveFrame(SceneFrame frame,bool restore){
            if(frame==null)return;
            try{frame.Close(restore);}finally{frames.Remove(frame);}
        }
        public DynamicBinding CreateDynamic(IRenderSlot slot,Func<bool> owner){
            if(closing)throw new InvalidOperationException("session closed");
            var binding=new DynamicBinding(deferred,slot,owner);dynamicBindings.Add(binding);return binding;
        }
        public void RemoveDynamic(DynamicBinding binding,bool restore){
            if(binding==null)return;
            try{if(restore)binding.Restore();else binding.Invalidate();}
            finally{dynamicBindings.Remove(binding);}
        }
        void Update(){
            if(closing)return;
            if(runtime!=null&&!failed){
                int port;string token;
                if(runtime.TrySession(out port,out token)){
                    if(store==null){store=new LocalStore(port,token);deferred.Attach(store);}
                }else if(runtime.Failed||store!=null||Now()-started>180){
                    failed=true;deferred.Detach();if(store!=null){store.Dispose();store=null;}
                    try{runtime.Close(0);}catch(Exception){}
                }
            }
            if(store!=null)store.Pump(Now());
            foreach(DynamicBinding binding in dynamicBindings.ToArray()){
                if(!dynamicBindings.Contains(binding))continue;
                try{binding.Tick();}catch(Exception){binding.Invalidate();dynamicBindings.Remove(binding);}
            }
            // Snapshot allows owner callbacks to remove frames during Tick.
            foreach(SceneFrame frame in frames.ToArray()){
                if(!frames.Contains(frame))continue;
                try{frame.Tick();}catch(Exception){frame.Close(false);frames.Remove(frame);}
            }
        }
        // Connect these from the owner's existing input map (F9/F10 or buttons).
        public void PlayNow(){if(preparation!=null)preparation.PlayNow();foreach(SceneFrame f in frames.ToArray())f.Skip();}
        public void ToggleDiagnostics(){if(preparation!=null)preparation.ToggleDiagnostics();}
        void Shutdown(){
            if(closing)return;closing=true;
            foreach(SceneFrame frame in frames.ToArray()){try{frame.Close(true);}catch(Exception){}}
            frames.Clear();
            foreach(DynamicBinding binding in dynamicBindings.ToArray()){try{binding.Restore();}catch(Exception){}}
            dynamicBindings.Clear();deferred.Detach();if(store!=null){store.Dispose();store=null;}
            // Closing the owned pipe signals EOF without waiting on the render thread.
            if(runtime!=null){try{runtime.Close(0);}catch(Exception){failed=true;}}
        }
        void OnApplicationQuit(){Shutdown();}
        void OnDestroy(){Shutdown();}
    }
}
#endif
