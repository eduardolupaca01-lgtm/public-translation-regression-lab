using System.Collections;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.TestTools;
using Servidor.UnityR5;

public class R5NativeTests {
    Canvas canvas;
    Font font;
    [SetUp] public void SetUp(){
        canvas=new GameObject("owned-test-canvas",typeof(Canvas)).GetComponent<Canvas>();
        canvas.renderMode=RenderMode.ScreenSpaceOverlay;
#if UNITY_6000_0_OR_NEWER
        font=Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
#else
        font=Resources.GetBuiltinResource<Font>("Arial.ttf");
#endif
        Assert.IsNotNull(font);
    }
    [TearDown] public void TearDown(){Object.DestroyImmediate(canvas.gameObject);}
    Text Make(string name,string value,float width,float height) {
        var go=new GameObject(name,typeof(RectTransform),typeof(CanvasRenderer),typeof(Text));
        go.transform.SetParent(canvas.transform,false);var t=go.GetComponent<Text>();
        t.font=font;t.fontSize=20;t.alignment=TextAnchor.UpperLeft;
        t.supportRichText=true;t.horizontalOverflow=HorizontalWrapMode.Wrap;t.verticalOverflow=VerticalWrapMode.Truncate;
        t.rectTransform.anchorMin=t.rectTransform.anchorMax=new Vector2(.5f,.5f);
        t.rectTransform.sizeDelta=new Vector2(width,height);t.text=value;return t;
    }
    [UnityTest] public IEnumerator CompleteNativeTextAndRestore() {
        var t=Make("dialogue","Open.",200,80);
        var original=t.rectTransform.sizeDelta;
        var slot=new UguiSlot("dialogue",t,14,null,160);
        object snapshot=slot.Capture();
        string full="<color=#FF0000>Abre la puerta y continúa.</color> ¡Elige tu próxima misión!";
        Assert.IsTrue(slot.TrySet(full),"native fit or authorized vertical reflow");
        yield return null;
        Canvas.ForceUpdateCanvases();
        Assert.AreEqual(full,t.text);
        Assert.Greater(t.cachedTextGenerator.vertexCount,4,"native generated glyph geometry");
        Assert.AreEqual(1,canvas.GetComponentsInChildren<Text>().Length,"no overlay");
        slot.Restore(snapshot);
        Assert.AreEqual("Open.",t.text);Assert.AreEqual(20,t.fontSize);Assert.AreEqual(original,t.rectTransform.sizeDelta);
    }
    [UnityTest] public IEnumerator FailedNativeChoiceRollsBackGroup() {
        var a=Make("first","Open",300,100);
        var b=Make("second","No",30,25);
        var view=new AtomicFrameView(delegate(long r){return r==1;});
        var left=new UguiSlot("a",a,14,null,0);var right=new UguiSlot("b",b,14,null,0);
        view.Bind(1,new IRenderSlot[]{left,right});
        Assert.IsFalse(view.TryPresent(1,new Line[]{
            new Line("a","menu","en","Abrir"),
            new Line("b","menu","en","Una descripción demasiado larga para este rectángulo.")}));
        yield return null;
        Assert.AreEqual("Open",a.text);Assert.AreEqual("No",b.text);
        Assert.AreEqual(20,a.fontSize);Assert.AreEqual(20,b.fontSize);
    }
    [UnityTest] public IEnumerator NativeInputRemainsUntouched(){
        var t=Make("input","Player",200,40);
        var input=t.gameObject.AddComponent<InputField>();
        input.textComponent=t;input.text="Player";
        var slot=new UguiSlot("input",t,14,null,0);
        Assert.IsTrue(slot.Editable);
        Assert.IsFalse(slot.TrySet("Jugador"));
        yield return null;
        Assert.AreEqual("Player",t.text);
    }
}
