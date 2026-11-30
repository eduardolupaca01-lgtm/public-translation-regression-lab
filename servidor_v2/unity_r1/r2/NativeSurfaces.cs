// Native surface implementations, opt-in by project owner.
// Define only features supported by the actual Unity SDK/packages.
// No reflection injection, no canvas/subtitle overlay, no replacement of game logic.
using System;
#if IA_UNITY_TEXTMESH || IA_UNITY_GUITEXT || IA_UNITY_IMGUI || IA_UNITY_UGUI || IA_UNITY_TMP || IA_UNITY_UITOOLKIT
using UnityEngine;
#endif
#if IA_UNITY_UGUI
using UnityEngine.UI;
#endif
#if IA_UNITY_TMP
using TMPro;
#endif
#if IA_UNITY_UITOOLKIT
using UnityEngine.UIElements;
#endif

namespace Servidor.UnityR2 {
    // Legacy and custom native view: the owner must supply an atomic native
    // layout commit and reveal callback, or decline translation for that surface.
    public sealed class OwnedSurface : ISurface {
        readonly Func<string> read;
        readonly Func<bool> alive,editable;
        readonly Func<string,bool> apply;
        readonly Action<double> reveal;
        public OwnedSurface(Func<string> r,Func<bool> a,Func<bool> e,Func<string,bool> p,Action<double> v) {
            if(r==null||a==null||e==null||p==null||v==null)throw new ArgumentNullException();
            read=r;alive=a;editable=e;apply=p;reveal=v;
        }
        public string Current {get{return read();}}
        public bool Alive {get{return alive();}}
        public bool Editable {get{return editable();}}
        public bool TryDisplay(string text){return Alive&&!Editable&&apply(text);}
        public void Reveal(double fraction){if(Alive&&!Editable)reveal(fraction);}
    }
#if IA_UNITY_TEXTMESH
    public static class TextMeshViews {
        public static ISurface Bind(TextMesh target,Func<string,bool> nativeFits,Action<double> nativeReveal) {
            if(target==null||nativeFits==null||nativeReveal==null)throw new ArgumentException("TextMesh");
            return new OwnedSurface(delegate{return target.text;},delegate{return target!=null;},
                delegate{return false;},delegate(string s){if(!nativeFits(s))return false;target.text=s;return true;},nativeReveal);
        }
    }
#endif
#if IA_UNITY_GUITEXT
    // GUIText was removed from newer Unity APIs; compile this only on SDKs that expose it.
    public static class GUITextViews {
        public static ISurface Bind(GUIText target,Func<string,bool> nativeFits,Action<double> nativeReveal) {
            if(target==null||nativeFits==null||nativeReveal==null)throw new ArgumentException("GUIText");
            return new OwnedSurface(delegate{return target.text;},delegate{return target!=null&&target.enabled;},
                delegate{return false;},delegate(string s){if(!nativeFits(s))return false;target.text=s;return true;},nativeReveal);
        }
    }
#endif
#if IA_UNITY_IMGUI
    // Use in the game's own OnGUI, not a second OnGUI layer.
    // The copy preserves icons, tooltip, style and the button's existing action.
    public static class ImguiViews {
        public static bool TryLayout(GUIContent original,GUIStyle style,Rect bounds,string fullText,int minimum,
            out GUIContent content,out GUIStyle fitted) {
            content=null;fitted=null;
            if(original==null||style==null||bounds.width<=0||bounds.height<=0||minimum<1)return false;
            GUIContent candidate=new GUIContent(original);candidate.text=fullText;
            GUIStyle next=new GUIStyle(style);next.wordWrap=true;
            int start=style.fontSize;
            if(start<=0) { if(style.font==null)return false;start=style.font.fontSize; }
            if(start<=0)return false;
            int floor=Math.Min(start,minimum);
            int size=Layout.LargestReadable(fullText,start,floor,delegate(string s,int n){
                next.fontSize=n;
                return next.CalcHeight(candidate,bounds.width)<=bounds.height;
            });
            if(size==0)return false;
            next.fontSize=size;content=candidate;fitted=next;return true;
        }
    }
#endif
#if IA_UNITY_UGUI
    public sealed class UguiSurface : ISurface {
        readonly Text target;
        readonly int floor;
        readonly Action<double,string> nativeReveal;
        readonly Func<string,bool> authorizedReflow;
        public UguiSurface(Text t,int min,Action<double,string> reveal,Func<string,bool> reflow) {
            if(t==null||min<1)throw new ArgumentException("uGUI");
            target=t;floor=min;nativeReveal=reveal;authorizedReflow=reflow;
        }
        public string Current {get{return target.text;}}
        public bool Alive {get{return target!=null&&target.isActiveAndEnabled;}}
        public bool Editable {get{return target!=null&&target.GetComponentInParent<InputField>()!=null;}}
        public void Reveal(double fraction){if(nativeReveal!=null&&Alive&&!Editable)nativeReveal(fraction,target.text);}
        public bool TryDisplay(string full) {
            if(!Alive||Editable||String.IsNullOrEmpty(full)||target.font==null)return false;
            string previous=target.text;int oldSize=target.fontSize;
            bool oldBest=target.resizeTextForBestFit;
            HorizontalWrapMode oldHorizontal=target.horizontalOverflow;
            VerticalWrapMode oldVertical=target.verticalOverflow;
            Rect rect=target.rectTransform.rect;
            if(rect.width<=0||rect.height<=0)return false;
            bool committed=false;
            try {
                target.resizeTextForBestFit=false;
                target.horizontalOverflow=HorizontalWrapMode.Wrap;
                target.verticalOverflow=VerticalWrapMode.Overflow;
                TextGenerator generator=new TextGenerator();
                int size=Layout.LargestReadable(full,oldSize,Math.Min(floor,oldSize),delegate(string text,int n){
                    TextGenerationSettings settings=target.GetGenerationSettings(rect.size);
                    settings.fontSize=n;
                    return generator.GetPreferredHeight(text,settings)/target.pixelsPerUnit<=rect.height+0.01f &&
                        generator.GetPreferredWidth(text,settings)/target.pixelsPerUnit<=rect.width+0.01f;
                });
                if(size!=0) {
                    target.fontSize=size;target.text=full;
                    // Keep original vertical mode only if the measured full string fits.
                    target.verticalOverflow=oldVertical;
                    committed=true;return true;
                }
            } finally {
                if(!committed&&target!=null){target.text=previous;target.fontSize=oldSize;target.resizeTextForBestFit=oldBest;target.horizontalOverflow=oldHorizontal;target.verticalOverflow=oldVertical;}
            }
            // Optional native owner reflow/pagination; must be atomic on failure.
            return authorizedReflow!=null&&authorizedReflow(full)&&target.text==full;
        }
    }
#endif
#if IA_UNITY_TMP
    public sealed class TmpSurface : ISurface {
        readonly TMP_Text target;
        readonly int floor;
        readonly Func<string,bool> authorizedReflow;
        public TmpSurface(TMP_Text t,int min,Func<string,bool> reflow) {
            if(t==null||min<1)throw new ArgumentException("TMP");
            target=t;floor=min;authorizedReflow=reflow;
        }
        public string Current {get{return target.text;}}
        public bool Alive {get{return target!=null&&target.isActiveAndEnabled;}}
        public bool Editable {get{return target!=null&&target.GetComponentInParent<TMP_InputField>()!=null;}}
        public void Reveal(double fraction) {
            if(!Alive||Editable)return;
            target.ForceMeshUpdate();
            target.maxVisibleCharacters=Layout.RevealedCount(target.textInfo.characterCount,fraction);
        }
        public bool TryDisplay(string full) {
            if(!Alive||Editable||String.IsNullOrEmpty(full)||target.font==null)return false;
            string previous=target.text;float oldSize=target.fontSize;
            bool oldAuto=target.enableAutoSizing;
            int oldVisible=target.maxVisibleCharacters;
            TextOverflowModes oldOverflow=target.overflowMode;
            Rect rect=target.rectTransform.rect;Vector4 margin=target.margin;
            float w=rect.width-margin.x-margin.z,h=rect.height-margin.y-margin.w;
            if(w<=0||h<=0||oldSize<1)return false;
            bool committed=false;
            try {
                target.enableAutoSizing=false;target.maxVisibleCharacters=int.MaxValue;
                // Disable ellipsis/truncation only during the measured native commit.
                target.overflowMode=TextOverflowModes.Overflow;
                int start=(int)Math.Floor(oldSize);
                int size=Layout.LargestReadable(full,start,Math.Min(floor,start),delegate(string text,int n) {
                    target.fontSize=n;
                    Vector2 measured=target.GetPreferredValues(text,w,float.PositiveInfinity);
                    return measured.x<=w+0.01f&&measured.y<=h+0.01f;
                });
                if(size!=0){
                    target.fontSize=size;target.text=full;target.ForceMeshUpdate();
                    if(!target.isTextOverflowing&&target.text==full){
                        target.overflowMode=oldOverflow;target.ForceMeshUpdate();
                        if(!target.isTextOverflowing){committed=true;return true;}
                    }
                }
            } finally {
                if(!committed&&target!=null){target.text=previous;target.fontSize=oldSize;target.enableAutoSizing=oldAuto;target.maxVisibleCharacters=oldVisible;target.overflowMode=oldOverflow;target.ForceMeshUpdate();}
            }
            return authorizedReflow!=null&&authorizedReflow(full)&&target.text==full;
        }
    }
#endif
#if IA_UNITY_UITOOLKIT
    public sealed class ToolkitSurface : ISurface {
        readonly TextElement target;
        readonly Func<string,bool> authorizedReflow;
        public ToolkitSurface(TextElement t,Func<string,bool> reflow){
            if(t==null)throw new ArgumentNullException("target");target=t;authorizedReflow=reflow;
        }
        public string Current {get{return target.text;}}
        public bool Alive {get{return target.panel!=null;}}
        public bool Editable {
            get{
                for(VisualElement node=target;node!=null;node=node.parent)if(node is TextField)return true;
                return !(target is Label || target is Button);
            }
        }
        public void Reveal(double fraction) { /* owner-controlled native animation, no substring */ }
        public bool TryDisplay(string full){
            if(!Alive||Editable||String.IsNullOrEmpty(full))return false;
            Rect rect=target.contentRect;
            if(rect.width<=0||rect.height<=0)return false;
            bool wrap=target.resolvedStyle.whiteSpace!=WhiteSpace.NoWrap;
            Vector2 size=target.MeasureTextSize(full,wrap?rect.width:0,
                wrap?VisualElement.MeasureMode.AtMost:VisualElement.MeasureMode.Undefined,0,VisualElement.MeasureMode.Undefined);
            if(size.x<=rect.width+0.01f&&size.y<=rect.height+0.01f){target.text=full;return true;}
            return authorizedReflow!=null&&authorizedReflow(full)&&target.text==full;
        }
    }
#endif
}
