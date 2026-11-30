// Explicit UI Toolkit slot. Preserve existing binding/action/style.
// Native geometry is conservative: no layout widening outside owner control.
#if IA_UNITY_R9_NATIVE
using System;
using UnityEngine;
using UnityEngine.UIElements;
using Servidor.UnityR5;
namespace Servidor.UnityR9 {
    public sealed class ToolkitSlot : IRenderSlot {
        readonly string id;
        readonly TextElement target;
        public ToolkitSlot(string key,TextElement control){
            if(String.IsNullOrEmpty(key)||control==null)throw new ArgumentException("UI Toolkit");
            id=key;target=control;
        }
        public string Id{get{return id;}}
        public string Current{get{return target.text;}}
        public bool Alive{get{return target.panel!=null;}}
        public bool Editable{
            get{
                if(!(target is Label||target is Button))return true;
                for(VisualElement node=target;node!=null;node=node.parent)if(node is TextField)return true;
                return false;
            }
        }
        public object Capture(){return target.text;}
        public void Restore(object snapshot){target.text=(string)snapshot;}
        bool InsideClips(){
            Rect world=target.worldBound;
            for(VisualElement node=target.parent;node!=null;node=node.parent){
                // Computed overflow is not a public IResolvedStyle member in
                // the inspected 2022/6000 player APIs. Inline overflow alone
                // misses USS clipping. Require containment in every ancestor;
                // overflow-visible layouts may be held, never falsely certified.
                Rect clip=node.worldBound;
                if(clip.width<=0||clip.height<=0||Single.IsNaN(clip.width)||Single.IsNaN(clip.height))return false;
                if(world.xMin<clip.xMin-.1f||world.yMin<clip.yMin-.1f||world.xMax>clip.xMax+.1f||world.yMax>clip.yMax+.1f)return false;
            }
            return true;
        }
        public bool TrySet(string full){
            if(!Alive||Editable||String.IsNullOrEmpty(full))return false;
            if(full==Current)return true;
            Rect rect=target.contentRect;
            if(rect.width<=0||rect.height<=0||!InsideClips())return false;
            bool wrap=target.resolvedStyle.whiteSpace!=WhiteSpace.NoWrap;
            Vector2 size=target.MeasureTextSize(full,wrap?rect.width:0,
                wrap?VisualElement.MeasureMode.AtMost:VisualElement.MeasureMode.Undefined,0,VisualElement.MeasureMode.Undefined);
            if(Single.IsNaN(size.x)||Single.IsNaN(size.y)||size.x>rect.width+.1f||size.y>rect.height+.1f)return false;
            target.text=full;return true;
        }
    }
}
#endif
