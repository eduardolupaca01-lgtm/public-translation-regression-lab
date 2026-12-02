// Owner-authorized Unity component; compiled only in an explicitly owned project.
// Worker launch and file verification are off the Unity UI thread. No scene scanning
// or application-wide keyboard interception; the owner binds original controls.
#if IA_UNITY_R9_NATIVE
using System;
using System.Collections.Generic;
using System.Threading;
using System.IO;
using System.Text;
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
        string gameRoot,startupError;
        bool playNowRequested,skipWhenReady,skipSent,diagnostics,initialIndexLoaded,initialStatusValidated;
        InitialLinesIndex initialIndex;
        double started;
        [Serializable] sealed class InitialLineRow { public string id,context,language,text; }
        [Serializable] sealed class InitialLinesIndex {
            public string schema,game_sha256,plan_sha256,model;
            public int initial_total;
            public InitialLineRow[] lines;
        }
        public bool WorkerReady {get{return store!=null&&!failed&&!closing;}}
        public bool WorkerFailed {get{return failed;}}
        public SessionPreparation Preparation {get{return preparation;}}
        static double Now(){return Time.realtimeSinceStartup;}
        public void Configure(string gameExe,string approvalSha,string manifestSha){
            if(runtime!=null||closing)throw new InvalidOperationException("session");
            if(Application.platform!=RuntimePlatform.WindowsPlayer)throw new InvalidOperationException("Windows player only");
            gameRoot=Path.GetDirectoryName(Path.GetFullPath(gameExe));
            runtime=new OwnedRuntime();started=Now();
            preparation=new SessionPreparation(deferred,Now,TextContract.Valid);
            startup=new Thread(delegate(){
                try{runtime.StartPrepared(gameExe,approvalSha,manifestSha);}
                catch(Exception){startupError="UNITY_R52_WORKER_START_FAILED";failed=true;}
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
                    if(store==null){
                        store=new LocalStore(port,token);deferred.Attach(store);
                        try{LoadInitialLines();}
                        catch(Exception){FailClosed("UNITY_R52_INITIAL_INDEX_INVALID");}
                    }
                }else if(runtime.Failed||store!=null||Now()-started>180){
                    FailClosed("UNITY_R52_WORKER_FAILED");
                }
            }
            if(store!=null){
                store.Pump(Now());
                if(initialIndexLoaded&&!initialStatusValidated&&store.Preparation!=null){
                    try{ValidatePreparationStatus(store.Preparation);}
                    catch(Exception){FailClosed("UNITY_R52_STATUS_MISMATCH");}
                }
                if(store!=null&&skipWhenReady&&!skipSent){store.SkipPreparation();skipSent=true;}
            }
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
        void FailClosed(string code){
            startupError=code;
            failed=true;
            // A mismatched or unreadable initial index must not leave the
            // mailbox attached to live frames. EOF preserves SQLite progress.
            deferred.Detach();
            if(store!=null){store.Dispose();store=null;}
            if(runtime!=null){try{runtime.Close(0);}catch(Exception){}}
        }
        static bool SafeDirectory(string path){
            try{
                if(!Directory.Exists(path))return false;
                FileAttributes attributes=File.GetAttributes(path);
                return (attributes&FileAttributes.Directory)!=0&&(attributes&FileAttributes.ReparsePoint)==0;
            }catch{return false;}
        }
        void LoadInitialLines(){
            string side=Path.Combine(gameRoot,"IA Traductora");
            string local=Path.Combine(side,".local");
            string unity=Path.Combine(local,"Unity");
            if(!SafeDirectory(gameRoot)||!SafeDirectory(side)||!SafeDirectory(local)||!SafeDirectory(unity))
                throw new IOException("UNITY_R52_SIDECAR_UNSAFE");
            string path=Path.Combine(unity,"initial-lines-v1.json");
            if(!File.Exists(path)||(File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)
                throw new IOException("UNITY_R52_INITIAL_INDEX_MISSING");
            FileInfo info=new FileInfo(path);
            if(info.Length<=0||info.Length>4*1024*1024)throw new IOException("UNITY_R52_INITIAL_INDEX_SIZE");
            InitialLinesIndex index=JsonUtility.FromJson<InitialLinesIndex>(File.ReadAllText(path,Encoding.UTF8));
            if(index==null||index.schema!="ia-unity-r52-initial-lines-v1"||
                String.IsNullOrEmpty(index.game_sha256)||String.IsNullOrEmpty(index.plan_sha256)||
                String.IsNullOrEmpty(index.model)||index.initial_total<0||index.initial_total>48||
                index.lines==null||index.lines.Length!=index.initial_total)
                throw new IOException("UNITY_R52_INITIAL_INDEX_INVALID");
            var lines=new Line[index.lines.Length];
            for(int i=0;i<index.lines.Length;i++){
                InitialLineRow row=index.lines[i];
                if(row==null||String.IsNullOrEmpty(row.id)||String.IsNullOrEmpty(row.context)||
                    row.context.Length>512||String.IsNullOrEmpty(row.text)||row.text.Length>100000||
                    (row.language!="en"&&row.language!="ja"))
                    throw new IOException("UNITY_R52_INITIAL_LINE_INVALID");
                lines[i]=new Line(row.id,row.context,row.language,row.text);
            }
            initialIndex=index;
            initialIndexLoaded=true;
            preparation.Start(lines);
        }
        void ValidatePreparationStatus(LocalStore.PreparationStatus status){
            if(status==null||status.schema!="ia-unity-r52-progress-v1"||
                status.game_sha256!=initialIndex.game_sha256||
                status.plan_sha256!=initialIndex.plan_sha256||
                status.model!=initialIndex.model||
                status.initial_total!=initialIndex.initial_total)
                throw new IOException("UNITY_R52_STATUS_MISMATCH");
            initialStatusValidated=true;
        }
        void DrawPreparationWindow(int id){
            LocalStore.PreparationStatus status=store==null?null:store.Preparation;
            GUILayout.Label("Preparación anticipada de traducciones");
            if(!String.IsNullOrEmpty(startupError)){
                GUILayout.Label("No se pudo completar la preparación.");
                GUILayout.Label("Diagnóstico: "+startupError);
            }else if(store==null){
                GUILayout.Label("Iniciando el trabajador y leyendo los recursos del juego...");
                GUILayout.Label("Puedes esperar o entrar al juego.");
            }else if(status==null){
                GUILayout.Label("Conectando con el trabajador de traducción...");
            }else{
                GUILayout.Label("Archivos examinados: "+status.files_scanned);
                GUILayout.Label("Textos detectados: "+status.total);
                GUILayout.Label("Traducciones iniciales listas: "+status.initial_ready+" / "+status.initial_total);
                GUILayout.Label("Pendientes: "+status.pending);
                GUILayout.Label("Tiempo restante: "+status.remaining_seconds+" s");
                if(status.initial_rejected>0)
                    GUILayout.Label("No preparadas: "+status.initial_rejected+" (consulta Diagnóstico)");
                if(diagnostics){
                    GUILayout.Label("Estado: "+status.phase+" / "+status.gate_reason);
                    GUILayout.Label("Inventario completo: "+status.inventory_complete);
                    GUILayout.Label("Terminadas: "+status.initial_done+"; rechazadas: "+status.initial_rejected);
                }
            }
            GUILayout.BeginHorizontal();
            if(GUILayout.Button("Jugar ahora"))PlayNow();
            if(GUILayout.Button(diagnostics?"Ocultar diagnóstico":"Diagnóstico"))ToggleDiagnostics();
            GUILayout.EndHorizontal();
            GUI.DragWindow();
        }
        void OnGUI(){
            if(closing||playNowRequested)return;
            LocalStore.PreparationStatus status=store==null?null:store.Preparation;
            bool show=!String.IsNullOrEmpty(startupError)||failed||store==null||status==null||
                status.gate_active||status.initial_rejected>0;
            if(!show)return;
            float width=440f,height=245f;
            Rect rect=new Rect((Screen.width-width)*.5f,(Screen.height-height)*.5f,width,height);
            GUI.Window(0x5232,rect,DrawPreparationWindow,"IA Traductora");
        }

        // Connect these from the owner's existing input map (F9/F10 or buttons).
        public void PlayNow(){
            playNowRequested=true;
            if(preparation!=null)preparation.PlayNow();
            if(store!=null)store.SkipPreparation();else skipWhenReady=true;
            foreach(SceneFrame f in frames.ToArray())f.Skip();
        }
        public void ToggleDiagnostics(){diagnostics=!diagnostics;if(preparation!=null)preparation.ToggleDiagnostics();}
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
