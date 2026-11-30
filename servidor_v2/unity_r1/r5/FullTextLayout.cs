// All-or-nothing native layout policy. No substring of a translation is ever displayed.
// Owner supplies real native geometry/glyph measurements and atomic commit/rollback.
using System;
namespace Servidor.UnityR5 {
    public enum FitMode { OriginalSize, SmallerFont, NativeReflow, Unsupported }
    public sealed class FitDecision {
        public readonly FitMode Mode;public readonly int FontSize;
        internal FitDecision(FitMode mode,int font){Mode=mode;FontSize=font;}
    }
    public delegate bool Measure(string fullText,int fontSize);
    public static class FullTextLayout {
        public static FitDecision Choose(string text,int authoredSize,int minimum,Measure fits,Measure reflowFits) {
            if(String.IsNullOrEmpty(text)||authoredSize<1||authoredSize>512||minimum<1||minimum>authoredSize||fits==null)
                throw new ArgumentException("layout");
            for(int n=authoredSize;n>=minimum;n--)
                if(fits(text,n))return new FitDecision(n==authoredSize?FitMode.OriginalSize:FitMode.SmallerFont,n);
            if(reflowFits!=null&&reflowFits(text,minimum))return new FitDecision(FitMode.NativeReflow,minimum);
            return new FitDecision(FitMode.Unsupported,0);
        }
        // Reveal uses native rendered character counts, not source UTF-16 length.
        public static int Reveal(int targetCharacters,double fraction) {
            if(targetCharacters<0||Double.IsNaN(fraction)||Double.IsInfinity(fraction))throw new ArgumentException("reveal");
            if(fraction>=1)return targetCharacters;
            return (int)Math.Floor(Math.Max(0,fraction)*targetCharacters);
        }
    }
}
