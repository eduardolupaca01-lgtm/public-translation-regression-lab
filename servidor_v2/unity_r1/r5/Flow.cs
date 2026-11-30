// R5 shared presentation coordinator, C# 3-compatible syntax.
// Explicit game-owned hooks; never changes story state, input or selection actions.
using System;
using System.Collections.Generic;
namespace Servidor.UnityR5 {
    public enum Priority { Current=0, Next=1, Inventory=2 }
    public enum DisplayState { Waiting, Original, Translated, LayoutRejected, Closed }
    public sealed class Line {
        public readonly string Id,Context,Language,Text;
        public Line(string id,string context,string language,string text) {
            if(String.IsNullOrEmpty(id)||String.IsNullOrEmpty(context)||String.IsNullOrEmpty(text)||
                (language!="en"&&language!="ja"))throw new ArgumentException("line");
            Id=id;Context=context;Language=language;Text=text;
        }
        public Line WithText(string text){return new Line(Id,Context,Language,text);}
    }
    // Owner must present the entire list atomically, retaining original choice IDs,
    // ordering, enabled states, focus, callbacks and animation state.
    public interface IFrameView {
        bool IsCurrent(long revision);
        bool TryPresent(long revision,Line[] lines);
    }
    public interface ITranslationStore {
        void Request(Line line,Priority priority);
        // Null means not ready, rejected or unknown.
        string Lookup(Line line);
    }
    public static class InvariantLabels {
        // English "No" is already exactly the Spanish negative choice.
        // Never treat arbitrary unchanged model outputs as approved.
        public static bool IsKnown(Line line) {
            return line!=null&&line.Language=="en"&&(line.Text=="No"||line.Text=="no"||line.Text=="NO");
        }
        public static string Ready(Line line,ITranslationStore store,Func<string,string,bool> validate){
            if(IsKnown(line))return line.Text;
            string text=store.Lookup(line);
            return !String.IsNullOrEmpty(text)&&validate(line.Text,text)?text:null;
        }
    }
    public sealed class Flow {
        readonly IFrameView view;
        readonly ITranslationStore store;
        readonly Func<string,string,bool> validate;
        readonly Func<double> clock;
        long revision;
        Line[] source;
        double deadline;
        bool displayed,translated,lateAllowed,skip;
        DisplayState state=DisplayState.Closed;
        public Flow(IFrameView v,ITranslationStore s,Func<string,string,bool> quality,Func<double> monotonic) {
            if(v==null||s==null||quality==null||monotonic==null)throw new ArgumentNullException();
            view=v;store=s;validate=quality;clock=monotonic;
        }
        public DisplayState State {get{return state;}}
        public long Begin(Line[] frame,double waitSeconds,bool allowLateReplacement) {
            if(frame==null||frame.Length==0||frame.Length>128||Double.IsNaN(waitSeconds)||Double.IsInfinity(waitSeconds)||waitSeconds<0||waitSeconds>25)
                throw new ArgumentException("frame");
            Dictionary<string,bool> ids=new Dictionary<string,bool>(StringComparer.Ordinal);
            foreach(Line line in frame){if(line==null||ids.ContainsKey(line.Id))throw new ArgumentException("duplicate line");ids.Add(line.Id,true);}
            Close();
            source=(Line[])frame.Clone();
            deadline=clock()+waitSeconds;lateAllowed=allowLateReplacement;
            state=DisplayState.Waiting;
            foreach(Line line in source)if(!InvariantLabels.IsKnown(line))store.Request(line,Priority.Current);
            return revision;
        }
        public void Prefetch(IEnumerable<Line> upcoming,int limit) {
            if(upcoming==null||limit<1||limit>128)throw new ArgumentException("prefetch");
            int n=0;
            foreach(Line line in upcoming){if(n++>=limit)break;if(line!=null&&!InvariantLabels.IsKnown(line))store.Request(line,Priority.Next);}
        }
        public void Skip(){skip=true;}
        public void Close() {
            checked{revision++;}
            source=null;displayed=false;translated=false;lateAllowed=false;skip=false;state=DisplayState.Closed;
        }
        public DisplayState Tick() {
            if(source==null)return state;
            if(!view.IsCurrent(revision)){Close();return state;}
            if(translated||displayed&&!lateAllowed)return state;
            Line[] target=new Line[source.Length];
            bool ready=true;
            for(int i=0;i<source.Length;i++){
                string result=InvariantLabels.Ready(source[i],store,validate);
                if(String.IsNullOrEmpty(result)){ready=false;break;}
                target[i]=source[i].WithText(result);
            }
            if(ready){
                if(view.TryPresent(revision,target)){
                    displayed=true;translated=true;state=DisplayState.Translated;return state;
                }
                // An oversized or unsupported layout is not a successful translation.
                // Keep the original. Don't retry every frame or show a duplicate layer.
                if(!displayed){
                    if(!view.TryPresent(revision,(Line[])source.Clone())){Close();return state;}
                    displayed=true;
                }
                lateAllowed=false;state=DisplayState.LayoutRejected;return state;
            }
            if(!displayed&&(skip||clock()>=deadline)){
                if(!view.TryPresent(revision,(Line[])source.Clone())){Close();return state;}
                displayed=true;state=DisplayState.Original;
            }
            return state;
        }
    }
    public sealed class Preparation {
        readonly ITranslationStore store;
        readonly Func<double> clock;
        readonly Func<string,string,bool> validate;
        Line[] first;
        double deadline;
        bool active;
        public Preparation(ITranslationStore s,Func<double> monotonic,Func<string,string,bool> quality) {
            if(s==null||monotonic==null||quality==null)throw new ArgumentNullException();
            store=s;clock=monotonic;validate=quality;
        }
        public void Start(Line[] initial,double seconds) {
            if(initial==null||initial.Length>48||Double.IsNaN(seconds)||Double.IsInfinity(seconds)||seconds<0||seconds>25)throw new ArgumentException("preparation");
            foreach(Line line in initial)if(line==null)throw new ArgumentException("line");
            first=(Line[])initial.Clone();deadline=clock()+seconds;active=first.Length!=0;
            foreach(Line line in first)if(!InvariantLabels.IsKnown(line))store.Request(line,Priority.Current);
        }
        public int Total {get{return first==null?0:first.Length;}}
        public int Ready {
            get{
                int count=0;if(first!=null)foreach(Line line in first){string t=InvariantLabels.Ready(line,store,validate);if(!String.IsNullOrEmpty(t))count++;}
                return count;
            }
        }
        public int RemainingSeconds {get{return !active?0:Math.Max(0,(int)Math.Ceiling(deadline-clock()));}}
        public bool Waiting {
            get{if(active&&(clock()>=deadline||Ready==Total))active=false;return active;}
        }
        public void PlayNow(){active=false;} // does not cancel queue or worker
    }
}
