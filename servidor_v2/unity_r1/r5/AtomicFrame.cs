// Native owner transaction, C# 3 syntax. No re-entrant game commands.
using System;
using System.Collections.Generic;
namespace Servidor.UnityR5 {
    public interface IRenderSlot {
        string Id {get;}
        string Current {get;}
        bool Alive {get;}
        bool Editable {get;}
        object Capture();
        bool TrySet(string fullText);
        void Restore(object snapshot);
    }
    public sealed class AtomicFrameView : IFrameView {
        readonly Func<long,bool> owner;
        long revision;
        IRenderSlot[] slots;
        string[] expected;
        object[] originals;
        bool enabled;
        public AtomicFrameView(Func<long,bool> isCurrent) {
            if(isCurrent==null)throw new ArgumentNullException();owner=isCurrent;
        }
        public void Bind(long generation,IRenderSlot[] controls) {
            if(controls==null||controls.Length==0||controls.Length>128)throw new ArgumentException("slots");
            enabled=false;
            var seen=new Dictionary<string,bool>(StringComparer.Ordinal);
            var snapshots=new object[controls.Length];var texts=new string[controls.Length];
            for(int i=0;i<controls.Length;i++){
                var slot=controls[i];
                if(slot==null||!slot.Alive||slot.Editable||String.IsNullOrEmpty(slot.Id)||seen.ContainsKey(slot.Id))throw new ArgumentException("slot");
                seen.Add(slot.Id,true);snapshots[i]=slot.Capture();texts[i]=slot.Current;
            }
            slots=(IRenderSlot[])controls.Clone();expected=texts;originals=snapshots;revision=generation;enabled=true;
        }
        public bool IsCurrent(long generation) {
            if(!enabled||generation!=revision||!owner(generation))return false;
            for(int i=0;i<slots.Length;i++)if(!slots[i].Alive||slots[i].Editable||slots[i].Current!=expected[i])return false;
            return true;
        }
        void Rollback(object[] snapshots) {
            Exception first=null;
            for(int i=slots.Length-1;i>=0;i--){
                try{if(!slots[i].Alive)throw new InvalidOperationException("destroyed slot");slots[i].Restore(snapshots[i]);}
                catch(Exception e){if(first==null)first=e;}
            }
            if(first!=null){enabled=false;throw new InvalidOperationException("UNITY_NATIVE_ROLLBACK_FAILED",first);}
        }
        public bool TryPresent(long generation,Line[] lines) {
            if(!IsCurrent(generation)||lines==null||lines.Length!=slots.Length)return false;
            for(int i=0;i<slots.Length;i++)if(lines[i]==null||lines[i].Id!=slots[i].Id)return false;
            var snapshots=new object[slots.Length];
            for(int i=0;i<slots.Length;i++)snapshots[i]=slots[i].Capture();
            bool complete=false;
            try{
                for(int i=0;i<slots.Length;i++){
                    if(!slots[i].TrySet(lines[i].Text)||slots[i].Current!=lines[i].Text)return false;
                }
                complete=true;
                for(int i=0;i<slots.Length;i++)expected[i]=lines[i].Text;
                return true;
            } finally {
                if(!complete)Rollback(snapshots);
            }
        }
        public bool RestoreOriginal(long generation) {
            if(!IsCurrent(generation)){enabled=false;return false;}
            try{Rollback(originals);return true;}
            finally{enabled=false;}
        }
        public void Invalidate(){enabled=false;}
    }
}
