// Neutral, original laboratory game. It is not a commercial game patch.
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.UI;
using Servidor.UnityR5;
using Servidor.UnityR9;
using Servidor.UnityR12;
namespace Servidor.UnityFixture {
    public sealed class WindowsPlayerFixture : MonoBehaviour {
        [Serializable] public sealed class Receipt {
            public string schema,unity,backend;
            public bool first_view_spanish,original_controls,choice_action,glyph_geometry,complete_rich_text,reopened;
            public bool dynamic_values,dynamic_restore,framebuffer_visible;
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
        // Actual framebuffer measurement, not a fake geometry predicate. The
        // fixture has only a black camera and the four original text controls.
        static bool VisiblePixels(Texture2D image,RectTransform control){
            var corners=new Vector3[4];control.GetWorldCorners(corners);
            Vector2 low=RectTransformUtility.WorldToScreenPoint(null,corners[0]);
            Vector2 high=RectTransformUtility.WorldToScreenPoint(null,corners[2]);
            int x0=Mathf.Clamp(Mathf.FloorToInt(low.x),0,image.width),x1=Mathf.Clamp(Mathf.CeilToInt(high.x),0,image.width);
            int y0=Mathf.Clamp(Mathf.FloorToInt(low.y),0,image.height),y1=Mathf.Clamp(Mathf.CeilToInt(high.y),0,image.height);
            if(x1-x0<10||y1-y0<10)return false;
            Color32[] pixels=image.GetPixels32();int visible=0;
            for(int y=y0;y<y1;y++)for(int x=x0;x<x1;x++){
                Color32 pixel=pixels[y*image.width+x];
                if(pixel.r+pixel.g+pixel.b>100&&++visible>=20)return true;
            }
            return false;
        }
        static bool Framebuffer(Text[] controls){
            if(Screen.width<400||Screen.height<300||Screen.width>8192||Screen.height>8192)return false;
            var image=new Texture2D(Screen.width,Screen.height,TextureFormat.RGB24,false);
            try{
                image.ReadPixels(new Rect(0,0,Screen.width,Screen.height),0,0);image.Apply(false);
                foreach(Text control in controls)if(!VisiblePixels(image,control.rectTransform))return false;
                return true;
            }finally{Destroy(image);}
        }
        IEnumerator Start(){
            Application.runInBackground=true;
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
            var camera=new GameObject("fixture-background-camera",typeof(Camera)).GetComponent<Camera>();
            camera.clearFlags=CameraClearFlags.SolidColor;camera.backgroundColor=Color.black;camera.cullingMask=0;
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
            var template=new DynamicTemplate("counter","native-intro","en","<color=red>Coins:</color> {count}");
            var values=new Dictionary<string,string>{{"count","1"}};
            var counter=Create(canvas,font,"counter",template.FormatOriginal(values),-250);
            var button=choice.gameObject.AddComponent<Button>();int clicks=0;button.onClick.AddListener(delegate{clicks++;});
            Line[] frame={new Line("dialogue","native-intro","en",en),new Line("notification","native-intro","ja",ja),new Line("choice","native-intro","en","No")};
            // Existing control visibility is owned by this authored fixture.
            group.alpha=0;group.blocksRaycasts=false;
            host.Preparation.Start(new Line[]{frame[0],frame[1],frame[2],template.Source});
            while(host.Preparation.Waiting)yield return null;
            if(host.Preparation.Ready!=host.Preparation.Total){finish(false);yield break;}
            var counterSlot=new UguiSlot("counter",counter,14,null,0);
            var dynamicBinding=host.CreateDynamic(counterSlot,delegate{return counter!=null;});
            if(!dynamicBinding.Observe(template,values)||dynamicBinding.Tick()!=DynamicState.Translated){finish(false);yield break;}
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
            bool original=canvas.GetComponentsInChildren<Text>().Length==4&&choice.text=="No";
            bool pixels=Framebuffer(new Text[]{dialogue,notification,choice,counter});
            bool dynamicOk=TextContract.Valid(template.FormatOriginal(values),counter.text)&&counter.text.EndsWith(" 1",StringComparison.Ordinal);
            bool restored=true;
            foreach(string count in new[]{"25","1000000"}){
                // Restore the original native slot before the owner updates it.
                restored&=dynamicBinding.Restore();
                values["count"]=count;counter.text=template.FormatOriginal(values);
                dynamicOk&=dynamicBinding.Observe(template,values)&&dynamicBinding.Tick()==DynamicState.Translated&&
                    TextContract.Valid(template.FormatOriginal(values),counter.text)&&counter.text.EndsWith(" "+count,StringComparison.Ordinal);
                yield return new WaitForEndOfFrame();Canvas.ForceUpdateCanvases();
                dynamicOk&=counter.cachedTextGenerator.vertexCount>4&&Framebuffer(new Text[]{counter});
            }
            restored&=dynamicBinding.Restore()&&counter.text==template.FormatOriginal(values)&&counter.fontSize==24;
            host.RemoveDynamic(dynamicBinding,false);
            button.onClick.Invoke();
            var result=new Receipt{schema="ia-unity-r12-player-evidence-v1",unity=Application.unityVersion,
#if ENABLE_IL2CPP
                backend="il2cpp",
#else
                backend="mono",
#endif
                first_view_spanish=first,original_controls=original,choice_action=clicks==1,glyph_geometry=geometry,complete_rich_text=rich,reopened=reopen,
                dynamic_values=dynamicOk,dynamic_restore=restored,framebuffer_visible=pixels};
            // No private text, credentials, model files or game paths in the receipt.
            File.WriteAllText(receipt,JsonUtility.ToJson(result));
            host.RemoveFrame(presenter,true);
            finish(first&&original&&clicks==1&&geometry&&rich&&dynamicOk&&restored&&pixels);
        }
    }
}
