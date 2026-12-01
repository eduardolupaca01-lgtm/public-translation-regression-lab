// Native legacy text controls, explicitly bound by their owner. The supplied
// measurement must check real glyphs/layout and be side-effect free. If the
// owner cannot measure the complete text, retain the original.
using System;
using Servidor.UnityR5;
#if IA_UNITY_TEXTMESH || IA_UNITY_GUITEXT
using UnityEngine;
#endif
namespace Servidor.UnityR31 {
    public static class LegacySlots {
#if IA_UNITY_TEXTMESH
        public static IRenderSlot BindTextMesh(string id,TextMesh text,
                Func<bool> editable,Func<string,bool> nativeFits){
            if(text==null||editable==null||nativeFits==null)throw new ArgumentException("textmesh");
            return new ExplicitOwnerSlot(id,delegate{return text.text;},
                delegate{return text!=null;},editable,
                delegate{return text.text;},
                delegate(string full){if(!nativeFits(full))return false;text.text=full;return true;},
                delegate(object original){text.text=(string)original;});
        }
#endif
#if IA_UNITY_GUITEXT
        public static IRenderSlot BindGuiText(string id,GUIText text,
                Func<bool> editable,Func<string,bool> nativeFits){
            if(text==null||editable==null||nativeFits==null)throw new ArgumentException("guitext");
            return new ExplicitOwnerSlot(id,delegate{return text.text;},
                delegate{return text!=null&&text.enabled;},editable,
                delegate{return text.text;},
                delegate(string full){if(!nativeFits(full))return false;text.text=full;return true;},
                delegate(object original){text.text=(string)original;});
        }
#endif
    }
}
