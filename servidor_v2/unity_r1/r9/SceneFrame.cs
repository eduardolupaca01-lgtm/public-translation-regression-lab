// Owner-bound scene presentation. Unity's existing controls remain the only views.
// C# 3-compatible core. No automatic injection, no arbitrary game logic callbacks.
using System;
using System.Collections.Generic;
using Servidor.UnityR5;

namespace Servidor.UnityR9 {
    public sealed class DeferredStore : ITranslationStore {
        readonly Dictionary<string,Line> queued=new Dictionary<string,Line>(StringComparer.Ordinal);
        readonly Dictionary<string,Priority> priorities=new Dictionary<string,Priority>(StringComparer.Ordinal);
        readonly Queue<string> order=new Queue<string>();
        readonly int limit;
        ITranslationStore live;
        public DeferredStore(int capacity){if(capacity<128)throw new ArgumentException("capacity");limit=capacity;}
        static string Key(Line l){return l.Context.Length+":"+l.Context+l.Id.Length+":"+l.Id+l.Language+":"+l.Text;}
        public void Attach(ITranslationStore store){
            if(store==null)throw new ArgumentNullException("store");
            live=store;
            foreach(string key in order)live.Request(queued[key],priorities[key]);
            queued.Clear();priorities.Clear();order.Clear();
        }
        public void Detach(){live=null;}
        public void Request(Line line,Priority priority){
            if(line==null||InvariantLabels.IsKnown(line))return;
            if(live!=null){live.Request(line,priority);return;}
            string key=Key(line);
            if(queued.ContainsKey(key)){if((int)priority<(int)priorities[key])priorities[key]=priority;return;}
            if(queued.Count>=limit){
                // Foreground may displace old speculative work. Never drop
                // already-submitted durable jobs; this is pre-session RAM only.
                if(priority!=Priority.Current)return;
                string victim=null;int n=order.Count;
                while(n-->0){string k=order.Dequeue();
                    if(victim==null&&priorities[k]!=Priority.Current){victim=k;queued.Remove(k);priorities.Remove(k);}
                    else order.Enqueue(k);}
                if(victim==null){string k=order.Dequeue();queued.Remove(k);priorities.Remove(k);}
            }
            queued.Add(key,line);priorities.Add(key,priority);order.Enqueue(key);
        }
        public string Lookup(Line line){
            if(line==null)return null;
            if(InvariantLabels.IsKnown(line))return line.Text;
            if(live==null){Request(line,Priority.Current);return null;}
            live.Request(line,Priority.Current);return live.Lookup(line);
        }
    }

    public sealed class SceneFrame {
        readonly Func<bool> owns;
        readonly Action<bool> setVisible;
        readonly AtomicFrameView view;
        readonly Flow flow;
        bool open,held;
        long revision;
        public SceneFrame(ITranslationStore store,Func<string,string,bool> validate,Func<double> clock,
            Func<bool> currentOwner,Action<bool> existingViewVisibility){
            if(currentOwner==null||existingViewVisibility==null)throw new ArgumentNullException();
            owns=currentOwner;setVisible=existingViewVisibility;
            view=new AtomicFrameView(delegate(long r){return open&&owns();});
            flow=new Flow(view,store,validate,clock);
        }
        public DisplayState State {get{return flow.State;}}
        // Call after the owner sets complete source strings but before first paint.
        // Hide only the authorized existing presentation, never the whole game.
        public void Begin(Line[] lines,IRenderSlot[] slots,double wait,bool late){
            Close(false);
            if(!owns()||lines==null||slots==null||lines.Length!=slots.Length||lines.Length==0)throw new ArgumentException("frame");
            for(int i=0;i<lines.Length;i++)if(lines[i]==null||slots[i]==null||slots[i].Id!=lines[i].Id||slots[i].Current!=lines[i].Text)
                throw new ArgumentException("source-owner");
            open=true;
            try{
                held=true;setVisible(false);
                revision=flow.Begin(lines,wait,late);
                view.Bind(revision,slots);
                Tick();
            }catch{Close(false);throw;}
        }
        void Release(){
            if(!held)return;held=false;
            if(owns())setVisible(true);
        }
        public DisplayState Tick(){
            if(!open)return DisplayState.Closed;
            try{
                DisplayState state=flow.Tick();
                if(state!=DisplayState.Waiting)Release();
                if(state==DisplayState.Closed){open=false;view.Invalidate();}
                return state;
            }catch{Close(false);throw;}
        }
        public void Skip(){if(open){flow.Skip();Tick();}}
        public void Prefetch(IEnumerable<Line> next,int max){flow.Prefetch(next,max);}
        public void Close(bool restore){
            try{if(open&&restore&&owns())view.RestoreOriginal(revision);}
            finally{try{Release();}finally{open=false;view.Invalidate();flow.Close();}}
        }
    }
    // Preparation is deliberately separate from the main menu. Owner calls
    // Start only on New Game/Load/scene entry, and owns its native HUD.
    public sealed class SessionPreparation {
        readonly Preparation prep;
        bool diagnostics;
        public SessionPreparation(ITranslationStore store,Func<double> clock,Func<string,string,bool> validate){
            prep=new Preparation(store,clock,validate);
        }
        public void Start(Line[] first){prep.Start(first,25);}
        public bool Waiting{get{return prep.Waiting;}}
        public int Ready{get{return prep.Ready;}}
        public int Total{get{return prep.Total;}}
        public int RemainingSeconds{get{return prep.RemainingSeconds;}}
        public bool Diagnostics{get{return diagnostics;}}
        public void PlayNow(){prep.PlayNow();}
        public void ToggleDiagnostics(){diagnostics=!diagnostics;}
    }
}
