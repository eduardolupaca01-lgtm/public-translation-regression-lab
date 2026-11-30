// These tests MUST run in the official licensed editor, not a fake Unity API.
using System;
using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.TestTools;
using Servidor.UnityR5;
using Servidor.UnityR11;

public class R11NativePagingTests {
    [UnityTest] public IEnumerator NativePageGeometryAndRestore(){
        var canvas=new GameObject("owned-paged-dialogue",typeof(Canvas)).GetComponent<Canvas>();
        canvas.renderMode=RenderMode.ScreenSpaceOverlay;
        try{
            var go=new GameObject("original-dialogue",typeof(RectTransform),typeof(CanvasRenderer),typeof(Text));
            go.transform.SetParent(canvas.transform,false);var text=go.GetComponent<Text>();
#if UNITY_6000_0_OR_NEWER
            text.font=Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
#else
            text.font=Resources.GetBuiltinResource<Font>("Arial.ttf");
#endif
            Assert.IsNotNull(text.font);
            text.fontSize=20;text.supportRichText=true;text.horizontalOverflow=HorizontalWrapMode.Wrap;
            text.verticalOverflow=VerticalWrapMode.Truncate;text.rectTransform.anchorMin=text.rectTransform.anchorMax=new Vector2(.5f,.5f);
            text.rectTransform.sizeDelta=new Vector2(200,40);text.text="Open.";
            yield return null;Canvas.ForceUpdateCanvases();
            var slot=new UguiSlot("dialogue",text,14,null,0);
            const string full="<color=#FF0000>Abre la puerta y continúa por el castillo. Después guarda la partida y vuelve al pueblo.</color>";
            // Probe the actual native control, then restore its exact snapshot.
            Predicate<string> fits=delegate(string candidate){
                object original=slot.Capture();
                try{return slot.TrySet(candidate)&&text.text==candidate;}
                finally{slot.Restore(original);}
            };
            var pages=PagePlanner.Build(full,fits,20);
            Assert.IsNotNull(pages);Assert.Greater(pages.Length,1);
            var pager=new DialoguePager(slot,delegate{return go!=null;});
            Assert.IsTrue(pager.Begin(full,fits,20));
            for(int i=0;i<pages.Length;i++){
                yield return null;Canvas.ForceUpdateCanvases();
                Assert.AreEqual(pages[i].Rendered,text.text);
                Assert.Greater(text.cachedTextGenerator.vertexCount,4);
                Assert.AreEqual(1,canvas.GetComponentsInChildren<Text>().Length);
                Assert.AreEqual(i==pages.Length-1?AdvanceResult.Finished:AdvanceResult.ShownNext,pager.Advance());
            }
            Assert.IsTrue(pager.Restore());Assert.AreEqual("Open.",text.text);Assert.AreEqual(20,text.fontSize);
        }finally{UnityEngine.Object.DestroyImmediate(canvas.gameObject);}
    }
}
