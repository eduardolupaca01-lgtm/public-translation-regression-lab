using System.Collections;
using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.UIElements;
using UnityEngine.TestTools;
using TMPro;
using Servidor.UnityR5;
using Servidor.UnityR9;
using Servidor.UnityR8;

public class R9NativeTests {
    Canvas canvas;Font font;
    class Store:ITranslationStore{
        public Dictionary<string,string> Answers=new Dictionary<string,string>();
        public void Request(Line l,Priority p){}
        public string Lookup(Line l){string a;return Answers.TryGetValue(l.Id,out a)?a:null;}
    }
    [SetUp] public void SetUp(){
        canvas=new GameObject("R9-owned-canvas",typeof(Canvas)).GetComponent<Canvas>();canvas.renderMode=RenderMode.ScreenSpaceOverlay;
#if UNITY_6000_0_OR_NEWER
        font=Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
#else
        font=Resources.GetBuiltinResource<Font>("Arial.ttf");
#endif
        Assert.IsNotNull(font);
    }
    [TearDown] public void TearDown(){Object.DestroyImmediate(canvas.gameObject);}
    Text Make(Transform parent,string name,string text,float w,float h){
        var go=new GameObject(name,typeof(RectTransform),typeof(CanvasRenderer),typeof(Text));go.transform.SetParent(parent,false);
        var t=go.GetComponent<Text>();t.font=font;t.fontSize=20;t.alignment=TextAnchor.UpperLeft;
        t.horizontalOverflow=HorizontalWrapMode.Wrap;t.verticalOverflow=VerticalWrapMode.Truncate;t.supportRichText=true;
        t.rectTransform.anchorMin=t.rectTransform.anchorMax=new Vector2(.5f,.5f);t.rectTransform.sizeDelta=new Vector2(w,h);t.text=text;
        return t;
    }
    [UnityTest] public IEnumerator FirstViewNativeChoiceAndNotification(){
        var group=canvas.gameObject.AddComponent<CanvasGroup>();
        var dialogue=Make(canvas.transform,"dialogue","Open.",330,100);
        var option=Make(canvas.transform,"choice","Yes",200,50);
        option.gameObject.AddComponent<UnityEngine.UI.Button>();
        int clicks=0;var button=option.GetComponent<UnityEngine.UI.Button>();button.onClick.AddListener(delegate{clicks++;});
        var store=new Store();
        var frame=new SceneFrame(store,TextContract.Valid,delegate{return Time.realtimeSinceStartup;},delegate{return true;},
            delegate(bool show){group.alpha=show?1:0;group.blocksRaycasts=show;});
        Line[] lines={new Line("d","scene","en","Open."),new Line("c","scene","en","Yes")};
        frame.Begin(lines,new IRenderSlot[]{new UguiSlot("d",dialogue,14,null,130),new UguiSlot("c",option,14,null,0)},2,true);
        Assert.AreEqual(0,group.alpha);Assert.IsFalse(group.blocksRaycasts);
        store.Answers["d"]="<color=#FF0000>Abre la puerta y continúa.</color>";
        // Source lacks markup; reject this mismatched result instead of drawing it.
        Assert.AreEqual(DisplayState.Waiting,frame.Tick());
        store.Answers["d"]="Abre la puerta y continúa.";store.Answers["c"]="Sí";
        Assert.AreEqual(DisplayState.Translated,frame.Tick());
        yield return null;Canvas.ForceUpdateCanvases();
        Assert.AreEqual(1,group.alpha);Assert.AreEqual("Abre la puerta y continúa.",dialogue.text);Assert.AreEqual("Sí",option.text);
        Assert.Greater(dialogue.cachedTextGenerator.vertexCount,4);
        Assert.AreEqual(2,canvas.GetComponentsInChildren<Text>().Length);
        button.onClick.Invoke();Assert.AreEqual(1,clicks);
        frame.Close(true);Assert.AreEqual("Open.",dialogue.text);Assert.AreEqual("Yes",option.text);
    }
    [UnityTest] public IEnumerator MaskPreventsFalseFullRender(){
        var maskGo=new GameObject("native-mask",typeof(RectTransform),typeof(RectMask2D));
        maskGo.transform.SetParent(canvas.transform,false);var mask=maskGo.GetComponent<RectTransform>();
        mask.anchorMin=mask.anchorMax=new Vector2(.5f,.5f);mask.sizeDelta=new Vector2(40,40);
        var text=Make(maskGo.transform,"outside-mask","Open",250,90);
        var slot=new UguiSlot("m",text,14,null,0);
        Assert.IsFalse(slot.TrySet("Abre la puerta"));Assert.AreEqual("Open",text.text);Assert.AreEqual(20,text.fontSize);
        yield return null;
    }
    [UnityTest] public IEnumerator TmpFullTextAndAnimatedReveal(){
        var go=new GameObject("native-tmp",typeof(RectTransform),typeof(CanvasRenderer));go.transform.SetParent(canvas.transform,false);
        var t=go.AddComponent<TextMeshProUGUI>();
        var asset=TMP_FontAsset.CreateFontAsset(font);Assert.IsNotNull(asset,"official TMP resources must be available");
        const string full="<color=#FF0000>¡Abre la puerta y continúa la misión!</color>";
        try{
            Assert.IsTrue(asset.TryAddCharacters("Open.¡Abre la puerta y continúa misión!",out string missing),"missing native glyphs");
            t.font=asset;t.fontSize=24;t.richText=true;t.overflowMode=TextOverflowModes.Truncate;t.margin=Vector4.zero;
            t.rectTransform.anchorMin=t.rectTransform.anchorMax=new Vector2(.5f,.5f);t.rectTransform.sizeDelta=new Vector2(380,130);
            t.text="Open.";t.maxVisibleCharacters=2;t.ForceMeshUpdate();
            var slot=new TmpSlot("tmp",t,14,null,0);object original=slot.Capture();
            Assert.IsTrue(slot.TrySet(full));Assert.AreEqual(full,t.text);
            int count=t.textInfo.characterCount;Assert.Greater(count,5);
            Assert.AreEqual((int)System.Math.Floor(count*2.0/5),t.maxVisibleCharacters);
            slot.Reveal(1);yield return null;t.ForceMeshUpdate();
            Assert.AreEqual(count,t.maxVisibleCharacters);Assert.IsFalse(t.isTextTruncated);Assert.IsFalse(t.isTextOverflowing);
            int visible=0;for(int i=0;i<count;i++)if(t.textInfo.characterInfo[i].isVisible)visible++;
            Assert.Greater(visible,15);Assert.AreEqual(1,canvas.GetComponentsInChildren<TextMeshProUGUI>().Length);
            slot.Restore(original);Assert.AreEqual("Open.",t.text);Assert.AreEqual(2,t.maxVisibleCharacters);
        }finally{Object.DestroyImmediate(go);Object.DestroyImmediate(asset);}
    }
    [UnityTest] public IEnumerator ToolkitNativeLabelAndInput(){
        var panel=ScriptableObject.CreateInstance<PanelSettings>();
        var go=new GameObject("native-toolkit",typeof(UIDocument));
        var doc=go.GetComponent<UIDocument>();doc.panelSettings=panel;
        try{
            var label=new Label("Open");label.style.width=300;label.style.height=60;label.style.whiteSpace=WhiteSpace.Normal;
            var field=new TextField();field.value="Player";
            doc.rootVisualElement.Add(label);doc.rootVisualElement.Add(field);
            yield return null;yield return null;
            var slot=new ToolkitSlot("label",label);Assert.IsTrue(slot.Alive);Assert.IsTrue(slot.TrySet("Abre la puerta"));
            yield return null;Assert.AreEqual("Abre la puerta",label.text);Assert.IsFalse(label.isElided);
            var input=field.Q<TextElement>();
            Assert.IsNotNull(input);Assert.IsTrue(new ToolkitSlot("input",input).Editable);
            Assert.AreEqual("Player",field.value);
            slot.Restore("Open");Assert.AreEqual("Open",label.text);
        }finally{Object.DestroyImmediate(go);Object.DestroyImmediate(panel);}
    }

    [Test] public void R52PreparationStatusEnvelopeAndSkipAreValidated(){
        const string envelope="{\"schema\":\"ia-unity-mailbox-v1\",\"preparation\":{\"schema\":\"ia-unity-r52-progress-v1\",\"game_sha256\":\"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\",\"plan_sha256\":\"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\",\"model\":\"model-pin\",\"phase\":\"preparing\",\"files_scanned\":12,\"total\":55,\"done\":10,\"ready\":10,\"rejected\":0,\"pending\":45,\"initial_total\":48,\"initial_done\":10,\"initial_ready\":10,\"initial_rejected\":0,\"gate_active\":true,\"gate_reason\":\"\",\"remaining_seconds\":15,\"inventory_complete\":true}}";
        LocalStore.PreparationStatus status=LocalStore.ParsePreparationEnvelope(envelope);
        Assert.IsNotNull(status);
        Assert.AreEqual("ia-unity-r52-progress-v1",status.schema);
        Assert.AreEqual(48,status.initial_total);
        Assert.AreEqual(15,status.remaining_seconds);
        Assert.IsTrue(status.gate_active);
        const string skip="{\"schema\":\"ia-unity-r52-progress-v1\",\"phase\":\"user-skip\",\"gate_active\":false,\"gate_reason\":\"user-skip\",\"remaining_seconds\":15}";
        LocalStore.PreparationStatus skipped=LocalStore.ParsePreparationSkip(skip);
        Assert.IsNotNull(skipped);
        Assert.IsFalse(skipped.gate_active);
        Assert.IsNull(LocalStore.ParsePreparationEnvelope("{\"schema\":\"wrong\"}"));
    }
    [Test] public void R52OwnerExplicitlyOptsIntoPreparedOnlyMode(){
        string prepared=OwnedRuntime.BuildArguments(@"C:\Game\Game.exe",new string('a',64),new string('b',64),true);
        StringAssert.Contains("--r52-prepare",prepared);
        StringAssert.Contains("--approval-sha",prepared);
        StringAssert.Contains("--manifest-sha",prepared);
        string legacy=OwnedRuntime.BuildArguments(@"C:\Game\Game.exe",new string('a',64),new string('b',64));
        StringAssert.DoesNotContain("--r52-prepare",legacy);
    }

}
