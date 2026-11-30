// Engine-independent presentation state. C# 3 syntax for older compiler probes.
// All calls must be on the native UI thread. Source and answer are full strings.
using System;
namespace Servidor.UnityR2 {
    public interface ISurface {
        string Current { get; }
        bool Alive { get; }
        bool Editable { get; }
        // Atomic contract: if false, keep the previous text and layout intact.
        bool TryDisplay(string fullText);
        // Adapter uses its native glyph/grapheme count, never source string length.
        void Reveal(double fraction);
    }
    public sealed class Ticket {
        public readonly long Revision;
        public readonly string Source;
        internal Ticket(long revision,string source) { Revision=revision;Source=source; }
    }
    public sealed class Projection {
        readonly ISurface surface;
        readonly Func<string,string,bool> validate;
        long revision;
        string source,shown;
        double fraction=1;
        public Projection(ISurface s,Func<string,string,bool> v) {
            if(s==null || v==null) throw new ArgumentNullException();
            surface=s;validate=v;
        }
        public Ticket Begin(string fullSource,double initialReveal) {
            Invalidate();
            if(!surface.Alive || surface.Editable || String.IsNullOrEmpty(fullSource)) return null;
            source=fullSource;
            // The original may already be drawn. Do not double-draw it.
            if(surface.Current!=source && !surface.TryDisplay(source)) { Invalidate();return null; }
            shown=source;
            SetReveal(initialReveal);
            return new Ticket(revision,source);
        }
        public bool Accept(Ticket ticket,string answer) {
            if(ticket==null || source==null || ticket.Revision!=revision || ticket.Source!=source ||
               !surface.Alive || surface.Editable || surface.Current!=shown ||
               String.IsNullOrEmpty(answer) || !validate(source,answer))return false;
            if(!surface.TryDisplay(answer))return false;
            shown=answer;
            surface.Reveal(fraction);
            return true;
        }
        public void SetReveal(double value) {
            if(Double.IsNaN(value) || Double.IsInfinity(value))return;
            fraction=Math.Max(0,Math.Min(1,value));
            if(source!=null && surface.Alive && !surface.Editable && surface.Current==shown)surface.Reveal(fraction);
        }
        public void Invalidate() { ++revision; source=null;shown=null;fraction=1; }
        public bool Restore() {
            if(source==null || !surface.Alive || surface.Editable || surface.Current!=shown) { Invalidate();return false; }
            bool ok=surface.TryDisplay(source);if(ok)surface.Reveal(1);
            Invalidate();return ok;
        }
    }
    public delegate bool Fits(string fullText,int fontSize);
    public static class Layout {
        public static int LargestReadable(string fullText,int originalSize,int minimumSize,Fits measure) {
            if(String.IsNullOrEmpty(fullText) || minimumSize<=0 || originalSize<minimumSize || originalSize>512 || measure==null)
                throw new ArgumentException("layout");
            for(int size=originalSize;size>=minimumSize;size--)
                if(measure(fullText,size))return size;
            return 0; // Native reflow required; never truncate or append ellipsis.
        }
        public static int RevealedCount(int nativeCharacters,double fraction) {
            if(nativeCharacters<0 || Double.IsNaN(fraction)||Double.IsInfinity(fraction))throw new ArgumentException();
            if(fraction>=1)return nativeCharacters;
            return (int)Math.Floor(nativeCharacters*Math.Max(0,fraction));
        }
    }
}
