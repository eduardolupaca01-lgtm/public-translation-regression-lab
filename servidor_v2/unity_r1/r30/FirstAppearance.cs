// R30 owner-opt-in coordinator for existing native controls.
// All visibility/layout/input ownership stays with the game's presentation code.
// Dynamic values are never part of the translation store key or neural request.
using System;
using System.Collections.Generic;
using Servidor.UnityR5;
using Servidor.UnityR9;
using Servidor.UnityR12;
namespace Servidor.UnityR30 {
    public sealed class PresentationUnit {
        public readonly Line Source;
        public readonly IRenderSlot Slot;
        public readonly string Original;
        readonly DynamicTemplate template;
        readonly Dictionary<string,string> values;
        public PresentationUnit(Line source,IRenderSlot slot) {
            if(source==null||slot==null||source.Id!=slot.Id)throw new ArgumentException("presentation-slot");
            Source=source;Slot=slot;Original=source.Text;
        }
        public PresentationUnit(DynamicTemplate authored,IDictionary<string,string> runtimeValues,IRenderSlot slot) {
            if(authored==null||runtimeValues==null||slot==null||authored.Source.Id!=slot.Id)
                throw new ArgumentException("dynamic-presentation-slot");
            template=authored;Slot=slot;Source=authored.Source;
            values=new Dictionary<string,string>(runtimeValues,StringComparer.Ordinal);
            Original=template.FormatOriginal(values);
        }
        public string Format(string translation) {
            return template==null?translation:template.FormatTranslated(translation,values);
        }
    }
    public sealed class FirstAppearance {
        readonly ITranslationStore store;
        readonly Func<double> clock;
        readonly Func<bool> owner;
        readonly Action<bool> visibility;
        readonly AtomicFrameView view;
        PresentationUnit[] items;
        long revision;
        bool open,held;
        double deadline;
        DisplayState state=DisplayState.Closed;
        public FirstAppearance(ITranslationStore memory,Func<double> monotonic,Func<bool> currentOwner,Action<bool> existingViewVisibility) {
            if(memory==null||monotonic==null||currentOwner==null||existingViewVisibility==null)throw new ArgumentNullException();
            store=memory;clock=monotonic;owner=currentOwner;visibility=existingViewVisibility;
            view=new AtomicFrameView(delegate(long r){return open&&r==revision&&owner();});
        }
        public DisplayState State {get{return state;}}
        public int Total {get{return items==null?0:items.Length;}}
        public int Ready {
            get {
                int n=0;
                if(items!=null)foreach(PresentationUnit u in items)
                    if(InvariantLabels.Ready(u.Source,store,TextContract.Valid)!=null)n++;
                return n;
            }
        }
        public int RemainingSeconds {
            get {return state==DisplayState.Waiting?Math.Max(0,(int)Math.Ceiling(deadline-clock())):0;}
        }
        void Release() {
            if(!held)return;
            held=false;
            if(owner())visibility(true);
        }
        // Called on the native main thread BEFORE first paint. The owner must
        // keep its controls alive (e.g. CanvasGroup alpha, not SetActive(false)).
        // A new generation requires freshly authored original text and values.
        public DisplayState Begin(PresentationUnit[] units,double seconds) {
            if(units==null||units.Length==0||units.Length>128||Double.IsNaN(seconds)||Double.IsInfinity(seconds)||seconds<0||seconds>25)
                throw new ArgumentException("presentation-frame");
            Close(false);
            if(!owner())throw new InvalidOperationException("presentation-owner");
            var slots=new IRenderSlot[units.Length];
            var seen=new HashSet<string>(StringComparer.Ordinal);
            for(int i=0;i<units.Length;i++){
                PresentationUnit u=units[i];
                if(u==null||!u.Slot.Alive||u.Slot.Editable||u.Slot.Current!=u.Original||!seen.Add(u.Slot.Id))
                    throw new ArgumentException("presentation-source");
                slots[i]=u.Slot;
            }
            checked{revision++;}
            items=(PresentationUnit[])units.Clone();
            open=true;state=DisplayState.Waiting;deadline=clock()+seconds;
            try {
                view.Bind(revision,slots);
                held=true;visibility(false);
                foreach(PresentationUnit u in items)
                    if(!InvariantLabels.IsKnown(u.Source))store.Request(u.Source,Priority.Current);
                return Tick();
            }catch {Close(false);throw;}
        }
        public void Prefetch(IEnumerable<Line> next,int max) {
            if(next==null||max<1||max>128)throw new ArgumentException("prefetch");
            int n=0;
            foreach(Line line in next){
                if(n++>=max)break;
                if(line!=null&&!InvariantLabels.IsKnown(line))store.Request(line,Priority.Next);
            }
        }
        public DisplayState Tick() {
            if(!open)return state;
            if(!view.IsCurrent(revision)){Close(false);return state;}
            if(state!=DisplayState.Waiting)return state;
            try {
                var frame=new Line[items.Length];bool ready=true;
                for(int i=0;i<items.Length;i++){
                    PresentationUnit u=items[i];
                    string answer=InvariantLabels.Ready(u.Source,store,TextContract.Valid);
                    if(String.IsNullOrEmpty(answer)){ready=false;break;}
                    try{frame[i]=u.Source.WithText(u.Format(answer));}
                    catch(ArgumentException){state=DisplayState.LayoutRejected;Release();return state;}
                }
                if(ready){
                    // AtomicFrameView asks the native slots to fit FULL text;
                    // any rejection rolls the entire existing view back.
                    state=view.TryPresent(revision,frame)?DisplayState.Translated:DisplayState.LayoutRejected;
                    Release();return state;
                }
                if(clock()>=deadline){state=DisplayState.Original;Release();}
                return state;
            }catch {Close(false);throw;}
        }
        // F9 / owner "play now": never let a late result rewrite a visible
        // fallback, stale animation, selection, or newly edited field.
        public void Skip() {
            if(!open||state!=DisplayState.Waiting)return;
            if(!view.IsCurrent(revision)){Close(false);return;}
            state=DisplayState.Original;Release();
        }
        public void Close(bool restore) {
            try{if(open&&restore&&owner())view.RestoreOriginal(revision);}
            finally {
                try{Release();}
                finally{open=false;items=null;view.Invalidate();state=DisplayState.Closed;}
            }
        }
    }
}
