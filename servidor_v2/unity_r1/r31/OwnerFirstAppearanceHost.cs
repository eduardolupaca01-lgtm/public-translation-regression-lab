// Explicit owner integration of R30. Compile inside a project controlled by its
// developer. No injection, scene-wide discovery, game launch or global hotkeys.
using System;
using System.Collections.Generic;
using System.Threading;
using UnityEngine;
using Servidor.UnityR5;
using Servidor.UnityR30;

namespace Servidor.UnityR31 {
    public sealed class OwnerFirstAppearanceHost : MonoBehaviour {
        readonly List<FirstAppearance> frames=new List<FirstAppearance>();
        ITranslationStore store;
        int uiThread;
        bool faulted,closing;
        public bool Faulted {get{return faulted;}}
        public int FrameCount {get{return frames.Count;}}
        void Awake(){uiThread=Thread.CurrentThread.ManagedThreadId;}
        void RequireThread(){
            if(uiThread==0||Thread.CurrentThread.ManagedThreadId!=uiThread)
                throw new InvalidOperationException("UNITY_R31_OWNER_MAIN_THREAD");
        }
        // A verified owner may pass the existing Servidor LocalStore. This
        // component does not own, start, or dispose that store.
        public void Configure(ITranslationStore verifiedStore){
            RequireThread();
            if(verifiedStore==null||store!=null||closing||faulted)
                throw new InvalidOperationException("UNITY_R31_OWNER_CONFIGURE");
            store=verifiedStore;
        }
        static double Now(){return Time.realtimeSinceStartup;}
        public FirstAppearance CreateFrame(Func<bool> owner,Action<bool> existingVisibility){
            RequireThread();
            if(store==null||closing||faulted||!isActiveAndEnabled||frames.Count>=128)
                throw new InvalidOperationException("UNITY_R31_OWNER_UNAVAILABLE");
            var frame=new FirstAppearance(store,Now,owner,existingVisibility);
            frames.Add(frame);return frame;
        }
        public void ReleaseFrame(FirstAppearance frame,bool restore){
            RequireThread();
            if(frame==null||!frames.Remove(frame))return;
            try{frame.Close(restore);}
            catch(Exception){faulted=true;throw;}
        }
        void Update(){
            RequireThread();
            if(closing||faulted||store==null)return;
            foreach(FirstAppearance frame in frames.ToArray()){
                if(!frames.Contains(frame))continue;
                try{frame.Tick();}
                catch(Exception){faulted=true;CloseAll(true);break;}
            }
        }
        // F9 or an existing owner button can call this; no global input hook.
        public void PlayNow(){
            RequireThread();
            if(closing||faulted)return;
            foreach(FirstAppearance frame in frames.ToArray()){
                if(!frames.Contains(frame))continue;
                try{frame.Skip();}
                catch(Exception){faulted=true;CloseAll(true);break;}
            }
        }
        void CloseAll(bool restore){
            var pending=frames.ToArray();frames.Clear();
            foreach(FirstAppearance frame in pending){
                try{frame.Close(restore);}
                catch(Exception){faulted=true;Debug.LogError("UNITY_R31_OWNER_RESTORE_HELD");}
            }
        }
        void OnDisable(){if(uiThread!=0)CloseAll(true);}
        void OnDestroy(){closing=true;CloseAll(true);store=null;}
        void OnApplicationQuit(){closing=true;CloseAll(true);store=null;}
    }

    // For owner-authored legacy/custom controls. Snapshot and layout functions
    // are supplied by the owner; they must be native, atomic and reversible.
    // Does not infer identity from a displayed string or discover other controls.
    public sealed class ExplicitOwnerSlot : IRenderSlot {
        readonly string id;
        readonly Func<string> read;
        readonly Func<bool> alive,editable;
        readonly Func<object> capture;
        readonly Func<string,bool> present;
        readonly Action<object> restore;
        public ExplicitOwnerSlot(string key,Func<string> readText,Func<bool> isAlive,
            Func<bool> isEditable,Func<object> snapshot,Func<string,bool> commit,
            Action<object> rollback){
            if(String.IsNullOrEmpty(key)||readText==null||isAlive==null||isEditable==null||
                snapshot==null||commit==null||rollback==null)throw new ArgumentException("owner-slot");
            id=key;read=readText;alive=isAlive;editable=isEditable;
            capture=snapshot;present=commit;restore=rollback;
        }
        public string Id{get{return id;}}
        public string Current{get{return read();}}
        public bool Alive{get{return alive();}}
        public bool Editable{get{return editable();}}
        public object Capture(){
            if(!Alive||Editable)throw new InvalidOperationException("owner-slot-invalid");
            return capture();
        }
        public bool TrySet(string full){
            if(!Alive||Editable||String.IsNullOrEmpty(full))return false;
            if(Current==full)return true;
            object before=Capture();bool committed=false;
            try{
                committed=present(full)&&Alive&&!Editable&&Current==full;
                return committed;
            }finally{
                if(!committed){
                    if(!Alive||Editable)throw new InvalidOperationException("owner-slot-rollback-held");
                    restore(before);
                }
            }
        }
        public void Restore(object value){
            if(!Alive||Editable)throw new InvalidOperationException("owner-slot-restore-held");
            restore(value);
        }
    }
}
