// Neutral, original laboratory game. It is not a commercial game patch.
using System;
using System.Collections;
using System.IO;
using UnityEngine;
using UnityEngine.UI;
using Servidor.UnityR5;
using Servidor.UnityR9;
namespace Servidor.UnityFixture {
    public sealed class WindowsPlayerFixture : MonoBehaviour {
        [Serializable] public sealed class Receipt {
            public string schema,unity,backend;
            public bool first_view_spanish,original_controls,choice_action,glyph_geometry,complete_rich_text,reopened;
        }
        string Get(string key){
            string[] args=Environment.GetCommandLineArgs();
            for(int i=0;i+1<args.Length;i++)if(args[i]==key)return args[i+1];
            throw new ArgumentException("fixture-argument");
        }
        Text Create(Canvas canvas,Font font,string name,string value,float y){
            var go=new GameObject(name,typeof(RectTransform),typeof(CanvasRenderer),typeof(Text));
            go.transform.SetParent(canvas.transform,false);
            var t=go.GetComponent<Text>();t.font=font;t.fontSize=24;t.supportRichText=true;
            t.horizontalOverflow=HorizontalWrapMode.Wrap;t.verticalOverflow=VerticalWrapMode.Truncate;
            t.rectTransform.anchorMin=t.rectTransform.anchorMax=new Vector2(.5f,.5f);
            t.rectTransform.anchoredPosition=new Vector2(0,y);t.rectTransform.sizeDelta=new Vector2(760,100);t.text=value;
            return t;
        }
        IEnumerator Start(){
            bool ok=false;
            yield return Execute(delegate(bool passed){ok=passed;});
            Application.Quit(ok?0:2);
        }
        IEnumerator Execute(Action<bool> finish){
            string exe=Get("--ia-fixture-exe"),approval=Get("--ia-approval"),manifest=Get("--ia-manifest"),receipt=Get("--ia-result");
            bool reopen=Get("--ia-reopen")=="1";
            if(Application.platform!=RuntimePlatform.WindowsPlayer){finish(false);yield break;}
            var host=gameObject.AddComponent<UnityOwnedHost>();
            host.Configure(exe,approval,manifest);
            float end=Time.realtimeSinceStartup+180;
            while(!host.WorkerReady&&!host.WorkerFailed&&Time.realtimeSinceStartup<end)yield return null;
            if(!host.WorkerReady){finish(false);yield break;}
            var canvas=new GameObject("fixture-original-canvas",typeof(Canvas),typeof(CanvasGroup)).GetComponent<Canvas>();
            canvas.renderMode=RenderMode.ScreenSpaceOverlay;
            var group=canvas.GetComponent<CanvasGroup>();
#if UNITY_6000_0_OR_NEWER
            Font font=Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
#else
            Font font=Resources.GetBuiltinResource<Font>("Arial.ttf");
#endif
            if(font==null){finish(false);yield break;}
            const string en="<color=#f00>Thank you for your help.</color>";
            const string ja="<b>おはようございます。</b> [Enter]";
            var dialogue=Create(canvas,font,"dialogue",en,100);
            var notification=Create(canvas,font,"notification",ja,-10);
            var choice=Create(canvas,font,"choice","No",-130);
            var button=choice.gameObject.AddComponent<Button>();int clicks=0;button.onClick.AddListener(delegate{clicks++;});
            Line[] frame={new Line("dialogue","native-intro","en",en),new Line("notification","native-intro","ja",ja),new Line("choice","native-intro","en","No")};
            // Existing control visibility is owned by this authored fixture.
            group.alpha=0;group.blocksRaycasts=false;
            host.Preparation.Start(frame);
            while(host.Preparation.Waiting)yield return null;
            if(host.Preparation.Ready!=host.Preparation.Total){finish(false);yield break;}
            var presenter=host.CreateFrame(delegate{return canvas!=null;},delegate(bool visible){group.alpha=visible?1:0;group.blocksRaycasts=visible;});
            presenter.Begin(frame,new IRenderSlot[]{new UguiSlot("dialogue",dialogue,14,null,160),new UguiSlot("notification",notification,14,null,160),new UguiSlot("choice",choice,14,null,0)},1.5,true);
            bool first=false;
            end=Time.realtimeSinceStartup+2;
            while(group.alpha==0&&Time.realtimeSinceStartup<end)yield return null;
            first=presenter.State==DisplayState.Translated&&group.alpha==1;
            yield return new WaitForEndOfFrame();
            Canvas.ForceUpdateCanvases();
            bool geometry=dialogue.cachedTextGenerator.vertexCount>4&&notification.cachedTextGenerator.vertexCount>4;
            bool rich=TextContract.Valid(en,dialogue.text)&&TextContract.Valid(ja,notification.text);
            bool original=canvas.GetComponentsInChildren<Text>().Length==3&&choice.text=="No";
            button.onClick.Invoke();
            var result=new Receipt{schema="ia-unity-r9-player-evidence-v1",unity=Application.unityVersion,
#if ENABLE_IL2CPP
                backend="il2cpp",
#else
                backend="mono",
#endif
                first_view_spanish=first,original_controls=original,choice_action=clicks==1,glyph_geometry=geometry,complete_rich_text=rich,reopened=reopen};
            // No private text, credentials, model files or game paths in the receipt.
            File.WriteAllText(receipt,JsonUtility.ToJson(result));
            host.RemoveFrame(presenter,true);
            finish(first&&original&&clicks==1&&geometry&&rich);
        }
    }
}
