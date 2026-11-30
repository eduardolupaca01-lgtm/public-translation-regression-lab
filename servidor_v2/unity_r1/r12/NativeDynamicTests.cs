// Official editor test, not an API stub. Requires an activated Unity SDK.
using System;
using System.Collections;
using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.TestTools;
using Servidor.UnityR5;
using Servidor.UnityR12;
public class R12NativeDynamicTests {
    class Store:ITranslationStore{
        public readonly HashSet<string> Requests=new HashSet<string>();
        public void Request(Line l,Priority p){Requests.Add(l.Text);}
        public string Lookup(Line l){return "<color=red>Monedas:</color> {count}";}
    }
    [UnityTest] public IEnumerator DynamicValueNativeGeometry(){
        var canvas=new GameObject("owned-dynamic-canvas",typeof(Canvas)).GetComponent<Canvas>();
        canvas.renderMode=RenderMode.ScreenSpaceOverlay;
        try{
            var go=new GameObject("original-inventory",typeof(RectTransform),typeof(CanvasRenderer),typeof(Text));
            go.transform.SetParent(canvas.transform,false);var t=go.GetComponent<Text>();
#if UNITY_6000_0_OR_NEWER
            t.font=Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
#else
            t.font=Resources.GetBuiltinResource<Font>("Arial.ttf");
#endif
            Assert.IsNotNull(t.font);t.fontSize=24;t.supportRichText=true;
            t.horizontalOverflow=HorizontalWrapMode.Wrap;t.verticalOverflow=VerticalWrapMode.Truncate;
            t.rectTransform.anchorMin=t.rectTransform.anchorMax=new Vector2(.5f,.5f);
            t.rectTransform.sizeDelta=new Vector2(400,80);
            t.text="<color=red>Coins:</color> 1";yield return null;
            var slot=new UguiSlot("inventory",t,14,null,0);
            var store=new Store();var binding=new DynamicBinding(store,slot,delegate{return go!=null;});
            var template=new DynamicTemplate("inventory","hud","en","<color=red>Coins:</color> {count}");
            foreach(string count in new[]{"1","25","1000000"}){
                var data=new Dictionary<string,string>{{"count",count}};
                t.text=template.FormatOriginal(data);t.fontSize=24;
                Assert.IsTrue(binding.Observe(template,data));Assert.AreEqual(DynamicState.Translated,binding.Tick());
                yield return null;Canvas.ForceUpdateCanvases();
                Assert.AreEqual("<color=red>Monedas:</color> "+count,t.text);
                Assert.Greater(t.cachedTextGenerator.vertexCount,4);
                Assert.AreEqual(1,canvas.GetComponentsInChildren<Text>().Length);
                Assert.IsTrue(binding.Restore());Assert.AreEqual(template.FormatOriginal(data),t.text);
                Assert.AreEqual(24,t.fontSize);
            }
            Assert.AreEqual(1,store.Requests.Count);
        }finally{UnityEngine.Object.DestroyImmediate(canvas.gameObject);}
    }
}
