// Modern native slots. Opt-in on authored presentation controls only.
// No Unity overlay, no global font changes, no interception of game input or scripts.
#if IA_UNITY_R5_NATIVE
using System;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.UI;
#if IA_UNITY_R5_TMP
using TMPro;
#endif
namespace Servidor.UnityR5 {
    static class NativeGlyphs {
        public static string Plain(string value,bool rich) {
            string text=rich?Regex.Replace(value,@"<[^<>\r\n]+>",""):value;
            return text.Replace("\r","").Replace("\n","").Replace("\t","");
        }
        // A rectangular clip is a second constraint, independent of font fit.
        // Unknown stencil shapes are held instead of asserting a full render.
        public static bool InsideClips(RectTransform r) {
            foreach(Mask m in r.GetComponentsInParent<Mask>(false))if(m.isActiveAndEnabled)return false;
            Vector3[] world=new Vector3[4];r.GetWorldCorners(world);
            foreach(RectMask2D m in r.GetComponentsInParent<RectMask2D>(false)){
                if(!m.isActiveAndEnabled)continue;
                RectTransform clip=m.GetComponent<RectTransform>();
                Rect rect=clip.rect;
#if UNITY_2021_1_OR_NEWER
                Vector4 pad=m.padding;
                for(int i=0;i<world.Length;i++){
                    Vector3 v=clip.InverseTransformPoint(world[i]);
                    if(v.x<rect.xMin+pad.x-.01f||v.x>rect.xMax-pad.z+.01f||v.y<rect.yMin+pad.y-.01f||v.y>rect.yMax-pad.w+.01f)return false;
                }
#else
                // Conservative refusal until the old mask geometry is certified.
                return false;
#endif
            }
            return true;
        }
        public static bool CanGrow(RectTransform r) {
            // Never enlarge a masked or layout-managed child behind the owner's back.
            return r.anchorMin==r.anchorMax&&r.GetComponentInParent<Mask>()==null&&
                r.GetComponentInParent<RectMask2D>()==null&&r.GetComponentInParent<LayoutGroup>()==null&&
                r.GetComponentInParent<ContentSizeFitter>()==null;
        }
    }
    public sealed class UguiSlot : IRenderSlot {
        readonly Text target;
        readonly string id;
        readonly int min;
        readonly Font fallback;
        readonly float maxHeight;
        readonly Snap authored;
        sealed class Snap {
            public string Text;public Font Font;public int Size;public bool Best;
            public HorizontalWrapMode H;public VerticalWrapMode V;public Vector2 Delta;
        }
        public UguiSlot(string key,Text control,int minimum,Font localFallback,float ownerMaximumHeight) {
            if(String.IsNullOrEmpty(key)||control==null||minimum<1||ownerMaximumHeight<0||Single.IsNaN(ownerMaximumHeight)||Single.IsInfinity(ownerMaximumHeight))throw new ArgumentException("uGUI");
            id=key;target=control;min=minimum;fallback=localFallback;maxHeight=ownerMaximumHeight;authored=Take();
        }
        public string Id {get{return id;}}
        public string Current {get{return target.text;}}
        public bool Alive {get{return target!=null&&target.isActiveAndEnabled;}}
        public bool Editable {get{return target==null||target.GetComponentInParent<InputField>()!=null;}}
        Snap Take(){return new Snap{Text=target.text,Font=target.font,Size=target.fontSize,Best=target.resizeTextForBestFit,H=target.horizontalOverflow,V=target.verticalOverflow,Delta=target.rectTransform.sizeDelta};}
        public object Capture(){return Take();}
        public void Restore(object snapshot){
            Snap s=(Snap)snapshot;target.font=s.Font;target.fontSize=s.Size;target.resizeTextForBestFit=s.Best;
            target.horizontalOverflow=s.H;target.verticalOverflow=s.V;target.rectTransform.sizeDelta=s.Delta;target.text=s.Text;
            target.SetAllDirty();
        }
        bool Covered(Font font,string text){
            if(font==null)return false;
            foreach(char c in NativeGlyphs.Plain(text,target.supportRichText)){
                if(Char.IsSurrogate(c)||!font.HasCharacter(c))return false;
            }
            return true;
        }
        float PreferredHeight(string text,int n,Vector2 size){
            TextGenerationSettings settings=target.GetGenerationSettings(size);settings.fontSize=n;
            return new TextGenerator().GetPreferredHeight(text,settings)/target.pixelsPerUnit;
        }
        bool Fits(string text,int n) {
            Rect rect=target.rectTransform.rect;
            if(rect.width<=0||rect.height<=0||target.pixelsPerUnit<=0)return false;
            var settings=target.GetGenerationSettings(rect.size);settings.fontSize=n;settings.generateOutOfBounds=true;
            var gen=new TextGenerator();
            if(!gen.Populate(text,settings)||gen.vertexCount<4)return false;
            if(PreferredHeight(text,n,rect.size)>rect.height+0.5f)return false;
            // PreferredWidth is often the unwrapped width. Check actual wrapped
            // native glyph geometry instead of refusing every multi-line string.
            float left=Single.PositiveInfinity,right=Single.NegativeInfinity;
            var verts=gen.verts;
            for(int i=0;i<Math.Max(0,verts.Count-4);i++){
                float x=verts[i].position.x/target.pixelsPerUnit;
                left=Mathf.Min(left,x);right=Mathf.Max(right,x);
            }
            return !Single.IsInfinity(left)&&right-left<=rect.width+0.5f;
        }
        public bool TrySet(string full){
            if(!Alive||Editable||String.IsNullOrEmpty(full))return false;
            if(full==Current)return true;
            Snap before=Take();bool committed=false;
            try{
                // Start from the authored dimensions on every translation.
                target.rectTransform.sizeDelta=authored.Delta;target.fontSize=authored.Size;
                Font chosen=Covered(authored.Font,full)?authored.Font:Covered(fallback,full)?fallback:null;
                if(chosen==null)return false;target.font=chosen;
                target.resizeTextForBestFit=false;target.horizontalOverflow=HorizontalWrapMode.Wrap;
                target.verticalOverflow=VerticalWrapMode.Overflow;
                int start=authored.Size,floor=Math.Min(start,min);
                if(start<1)return false;
                FitDecision fit=FullTextLayout.Choose(full,start,floor,delegate(string t,int candidateSize){return Fits(t,candidateSize);},null);
                int n=fit.FontSize;
                if(n==0&&maxHeight>0&&NativeGlyphs.CanGrow(target.rectTransform)){
                    var rect=target.rectTransform.rect;
                    float h=Mathf.Ceil(PreferredHeight(full,floor,rect.size)+1f);
                    if(h>=rect.height&&h<=maxHeight){
                        target.rectTransform.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical,h);
                        if(Fits(full,floor))n=floor;
                    }
                }
                if(n==0||!NativeGlyphs.InsideClips(target.rectTransform))return false;
                target.fontSize=n;target.text=full;target.verticalOverflow=authored.V;
                target.SetAllDirty();Canvas.ForceUpdateCanvases();
                if(target.text!=full)return false;
                committed=true;return true;
            } finally {if(!committed)Restore(before);}
        }
    }
#if IA_UNITY_R5_TMP
    public sealed class TmpSlot : IRenderSlot {
        readonly TMP_Text target;readonly string id;readonly int min;
        readonly TMP_FontAsset fallback;readonly float maxHeight;
        readonly Snap authored;
        sealed class Snap {
            public string Text;public TMP_FontAsset Font;public float Size;public bool Auto;
            public TextOverflowModes Overflow;public int Visible,Words,Lines,First;public Vector2 Delta;
        }
        public TmpSlot(string key,TMP_Text control,int minimum,TMP_FontAsset localFallback,float ownerMaximumHeight){
            if(String.IsNullOrEmpty(key)||control==null||minimum<1||ownerMaximumHeight<0||Single.IsNaN(ownerMaximumHeight)||Single.IsInfinity(ownerMaximumHeight))throw new ArgumentException("TMP");
            id=key;target=control;min=minimum;fallback=localFallback;maxHeight=ownerMaximumHeight;authored=Take();
        }
        public string Id {get{return id;}}
        public string Current {get{return target.text;}}
        public bool Alive {get{return target!=null&&target.isActiveAndEnabled;}}
        public bool Editable {get{return target==null||target.GetComponentInParent<TMP_InputField>()!=null;}}
        Snap Take(){return new Snap{Text=target.text,Font=target.font,Size=target.fontSize,Auto=target.enableAutoSizing,Overflow=target.overflowMode,
            Visible=target.maxVisibleCharacters,Words=target.maxVisibleWords,Lines=target.maxVisibleLines,First=target.firstVisibleCharacter,Delta=target.rectTransform.sizeDelta};}
        public object Capture(){return Take();}
        public void Restore(object snapshot){
            Snap s=(Snap)snapshot;target.font=s.Font;target.fontSize=s.Size;target.enableAutoSizing=s.Auto;target.overflowMode=s.Overflow;
            target.rectTransform.sizeDelta=s.Delta;target.text=s.Text;target.maxVisibleCharacters=s.Visible;
            target.maxVisibleWords=s.Words;target.maxVisibleLines=s.Lines;target.firstVisibleCharacter=s.First;target.ForceMeshUpdate();
        }
        bool Covered(TMP_FontAsset font,string text){
            if(font==null)return false;
            uint[] missing;
            // No mutation of the shared font atlas. A fallback must be supplied by the owner.
            return font.HasCharacters(NativeGlyphs.Plain(text,target.richText),out missing,true,false);
        }
        Vector2 Bounds(){
            Rect rect=target.rectTransform.rect;Vector4 m=target.margin;
            return new Vector2(rect.width-m.x-m.z,rect.height-m.y-m.w);
        }
        bool Fits(string text,int n){
            Vector2 bounds=Bounds();if(bounds.x<=0||bounds.y<=0)return false;
            target.fontSize=n;Vector2 measured=target.GetPreferredValues(text,bounds.x,Single.PositiveInfinity);
            return measured.x<=bounds.x+0.1f&&measured.y<=bounds.y+0.1f;
        }
        public bool TrySet(string full){
            if(!Alive||Editable||String.IsNullOrEmpty(full))return false;
            if(full==Current)return true;
            Snap before=Take();bool committed=false;
            try{
                target.ForceMeshUpdate();
                int priorCount=target.textInfo.characterCount;
                // Word/line/page animations are different contracts. Preserve
                // authored content until the owner supplies an explicit route.
                if(before.First!=0||before.Words<target.textInfo.wordCount||before.Lines<target.textInfo.lineCount||
                    before.Overflow==TextOverflowModes.Page||before.Overflow==TextOverflowModes.Linked)return false;
                double fraction=priorCount>0&&before.Visible<priorCount?Math.Max(0,(double)before.Visible/priorCount):1;
                target.rectTransform.sizeDelta=authored.Delta;
                TMP_FontAsset chosen=Covered(authored.Font,full)?authored.Font:Covered(fallback,full)?fallback:null;
                if(chosen==null)return false;target.font=chosen;
                target.enableAutoSizing=false;target.overflowMode=TextOverflowModes.Overflow;
                target.maxVisibleCharacters=int.MaxValue;target.maxVisibleWords=int.MaxValue;target.maxVisibleLines=int.MaxValue;target.firstVisibleCharacter=0;
                int start=(int)Math.Floor(authored.Size),floor=Math.Min(start,min);
                if(start<1)return false;
                FitDecision fit=FullTextLayout.Choose(full,start,floor,delegate(string t,int candidateSize){return Fits(t,candidateSize);},null);
                int n=fit.FontSize;
                if(n==0&&maxHeight>0&&NativeGlyphs.CanGrow(target.rectTransform)){
                    Vector2 bounds=Bounds();if(bounds.x<=0)return false;
                    target.fontSize=floor;
                    float h=Mathf.Ceil(target.GetPreferredValues(full,bounds.x,Single.PositiveInfinity).y+target.margin.y+target.margin.w+1);
                    if(h>=target.rectTransform.rect.height&&h<=maxHeight){
                        target.rectTransform.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical,h);
                        if(Fits(full,floor))n=floor;
                    }
                }
                if(n==0||!NativeGlyphs.InsideClips(target.rectTransform))return false;
                target.fontSize=n;target.text=full;target.overflowMode=authored.Overflow;
                target.ForceMeshUpdate();
                if(target.text!=full||target.isTextOverflowing||target.isTextTruncated||target.textInfo.characterCount==0)return false;
                target.maxVisibleCharacters=FullTextLayout.Reveal(target.textInfo.characterCount,fraction);
                committed=true;return true;
            } finally {if(!committed)Restore(before);}
        }
        public void Reveal(double fraction){
            if(Alive&&!Editable){target.ForceMeshUpdate();target.maxVisibleCharacters=FullTextLayout.Reveal(target.textInfo.characterCount,fraction);}
        }
    }
#endif
}
#endif
