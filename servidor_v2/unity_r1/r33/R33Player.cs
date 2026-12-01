// Original owned Unity fixture, real framebuffer sampled every frame before reveal.
// Live OPUS and synthetic 2x/3x layout stress are deliberately separate.
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.EventSystems;
using Servidor.UnityR5;
using Servidor.UnityR9;
using Servidor.UnityR30;
using Servidor.UnityR31;
#if IA_R33_TMP
using TMPro;
#endif
namespace Servidor.UnityR33 {
    public sealed class R33Player:MonoBehaviour {
        [Serializable] public sealed class Receipt {
            public string schema,unity,backend;
            public bool reopened,first_visible_complete,blank_before_reveal,original_controls,
                native_pointer_dispatch,dynamic_values,exact_restore,ugui_2x,ugui_3x,
                late_original_preserved,tmp_full_animation,real_framebuffer;
            public int width,height,hidden_frames,first_frame_pixels,layout_2x_pixels,layout_3x_pixels;
        }
        sealed class Memory:ITranslationStore {
            public string Answer;
            public void Request(Line l,Priority p){}
            public string Lookup(Line l){return Answer;}
        }
        static void Need(bool ok,string code){if(!ok)throw new InvalidOperationException(code);}
        static string Arg(string key){
            string[] args=Environment.GetCommandLineArgs();
            for(int i=0;i+1<args.Length;i++)if(args[i]==key)return args[i+1];
            throw new ArgumentException("R33_ARG");
        }
        static Text Make(Canvas canvas,Font font,string name,string source,float y){
            var go=new GameObject(name,typeof(RectTransform),typeof(CanvasRenderer),typeof(Text));
            go.transform.SetParent(canvas.transform,false);
            Text t=go.GetComponent<Text>();t.font=font;t.fontSize=26;t.color=Color.white;t.supportRichText=true;
            t.alignment=TextAnchor.MiddleCenter;t.horizontalOverflow=HorizontalWrapMode.Wrap;
            t.verticalOverflow=VerticalWrapMode.Truncate;
            t.rectTransform.anchorMin=t.rectTransform.anchorMax=new Vector2(.5f,.5f);
            t.rectTransform.anchoredPosition=new Vector2(0,y);t.rectTransform.sizeDelta=new Vector2(700,90);t.text=source;
            return t;
        }
        static void Show(CanvasGroup group,bool visible){
            group.alpha=visible?1:0;group.blocksRaycasts=visible;group.interactable=visible;
        }
        static int[] Pixels(params RectTransform[] regions){
            Need(Screen.width>=640&&Screen.height>=480&&Screen.width<=4096&&Screen.height<=4096,"R33_SCREEN");
            var image=new Texture2D(Screen.width,Screen.height,TextureFormat.RGB24,false);
            try{
                image.ReadPixels(new Rect(0,0,Screen.width,Screen.height),0,0);image.Apply(false);
                Color32[] p=image.GetPixels32();int[] counts=new int[regions.Length];
                for(int i=0;i<regions.Length;i++){
                    var c=new Vector3[4];regions[i].GetWorldCorners(c);
                    Vector2 lo=RectTransformUtility.WorldToScreenPoint(null,c[0]),hi=RectTransformUtility.WorldToScreenPoint(null,c[2]);
                    int x0=Mathf.CeilToInt(lo.x),x1=Mathf.FloorToInt(hi.x),y0=Mathf.CeilToInt(lo.y),y1=Mathf.FloorToInt(hi.y);
                    Need(x0>=0&&y0>=0&&x1<=image.width&&y1<=image.height&&x1>x0&&y1>y0,"R33_CONTROL_OUTSIDE");
                    for(int y=y0;y<y1;y++)for(int x=x0;x<x1;x++){
                        Color32 q=p[y*image.width+x];
                        if(q.r+q.g+q.b>100)counts[i]++;
                    }
                }
                return counts;
            }finally{Destroy(image);}
        }
        static bool AllBlank(int[] a){foreach(int n in a)if(n!=0)return false;return true;}
        static bool AllVisible(int[] a){foreach(int n in a)if(n<20)return false;return true;}
        static int Sum(int[] a){int n=0;foreach(int v in a)n+=v;return n;}
        static bool Geometry(Text t){
            Canvas.ForceUpdateCanvases();
            string plain=Regex.Replace(t.text,@"<[^<>]+>","");
            foreach(char c in plain)if(!Char.IsWhiteSpace(c)&&!t.font.HasCharacter(c))return false;
            return t.fontSize>=14&&t.cachedTextGenerator.vertexCount>4&&t.preferredHeight<=t.rectTransform.rect.height+1f;
        }
        bool succeeded;
        IEnumerator Start(){
            Application.runInBackground=true;
            IEnumerator body=Exercise();
            while(true){
                object current;
                try{if(!body.MoveNext())break;current=body.Current;}
                catch(Exception e){Debug.LogError(e is InvalidOperationException&&e.Message.StartsWith("R33_")?e.Message:"R33_NATIVE_HELD");break;}
                yield return current;
            }
            Application.Quit(succeeded?0:2);
        }
        IEnumerator Exercise(){
            Need(Application.platform==RuntimePlatform.WindowsPlayer,"R33_WINDOWS_PLAYER");
            bool reopen=Arg("--r33-reopen")=="1";
            var host=gameObject.AddComponent<UnityOwnedHost>();
            host.Configure(Arg("--ia-fixture-exe"),Arg("--ia-approval"),Arg("--ia-manifest"));
            float until=Time.realtimeSinceStartup+180;
            while(!host.WorkerReady&&!host.WorkerFailed&&Time.realtimeSinceStartup<until)yield return null;
            Need(host.WorkerReady,"R33_WORKER_READY");
            var owner=gameObject.AddComponent<OwnerFirstAppearanceHost>();owner.Configure(host.PresentationStore);
            var camera=new GameObject("black-camera",typeof(Camera)).GetComponent<Camera>();
            camera.clearFlags=CameraClearFlags.SolidColor;camera.backgroundColor=Color.black;camera.cullingMask=0;
            var canvas=new GameObject("owner-canvas",typeof(Canvas),typeof(CanvasGroup),typeof(GraphicRaycaster)).GetComponent<Canvas>();
            canvas.renderMode=RenderMode.ScreenSpaceOverlay;
            var group=canvas.GetComponent<CanvasGroup>();Show(group,false);
#if UNITY_6000_0_OR_NEWER
            Font font=Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
#else
            Font font=Resources.GetBuiltinResource<Font>("Arial.ttf");
#endif
            Need(font!=null,"R33_FONT");
            var d=Make(canvas,font,"dialogue",Corpus.Dialogue,150);
            var n=Make(canvas,font,"notification",Corpus.Notification,40);
            var c=Make(canvas,font,"choice","No",-70);
            var t=Make(canvas,font,"counter",Corpus.T.FormatOriginal(Corpus.Values("1")),-180);
            var button=c.gameObject.AddComponent<Button>();button.targetGraphic=c;button.transition=Selectable.Transition.None;
            int clicks=0;button.onClick.AddListener(delegate{clicks++;});
            var events=new GameObject("owner-event-system",typeof(EventSystem)).GetComponent<EventSystem>();
            var rects=new[]{d.rectTransform,n.rectTransform,c.rectTransform,t.rectTransform};
            yield return new WaitForEndOfFrame();
            Need(AllBlank(Pixels(rects)),"R33_PREPAINT_NOT_BLANK");
            int hidden=1;
            var frame=owner.CreateFrame(delegate{return canvas!=null;},delegate(bool show){Show(group,show);});
            frame.Begin(new[]{new PresentationUnit(Corpus.D,new UguiSlot("dialogue",d,14,null,90)),
                new PresentationUnit(Corpus.N,new UguiSlot("notification",n,14,null,90)),
                new PresentationUnit(Corpus.C,new UguiSlot("choice",c,14,null,0)),
                new PresentationUnit(Corpus.T,Corpus.Values("1"),new UguiSlot("counter",t,14,null,90))},25);
            int[] pixels=null;
            until=Time.realtimeSinceStartup+26;
            while(Time.realtimeSinceStartup<until){
                yield return new WaitForEndOfFrame();
                pixels=Pixels(rects);
                if(group.alpha==1)break;
                Need(AllBlank(pixels)&&frame.State==DisplayState.Waiting&&!group.blocksRaycasts,"R33_EARLY_PAINT");
                hidden++;
            }
            Need(pixels!=null&&AllVisible(pixels)&&frame.State==DisplayState.Translated&&group.alpha==1,"R33_FIRST_VISIBLE_FRAME");
            Need(Corpus.Valid(Corpus.D,d.text)&&Corpus.Valid(Corpus.N,n.text)&&Corpus.Valid(Corpus.T.Source,host.PresentationStore.Lookup(Corpus.T.Source))
                &&c.text=="No"&&t.text==Corpus.T.FormatTranslated(host.PresentationStore.Lookup(Corpus.T.Source),Corpus.Values("1")),"R33_TEXT");
            Need(Geometry(d)&&Geometry(n)&&Geometry(c)&&Geometry(t)&&canvas.GetComponentsInChildren<Text>().Length==4,"R33_NATIVE_GEOMETRY");
            var pointer=new PointerEventData(events){button=PointerEventData.InputButton.Left};
            ExecuteEvents.Execute(c.gameObject,pointer,ExecuteEvents.pointerClickHandler);
            Need(clicks==1,"R33_NATIVE_POINTER");
            Show(group,false);owner.ReleaseFrame(frame,true);
            Need(d.text==Corpus.Dialogue&&n.text==Corpus.Notification&&c.text=="No"&&t.text==Corpus.T.FormatOriginal(Corpus.Values("1"))&&d.fontSize==26,"R33_RESTORE");
            // Retire the three earlier controls before revealing the next
            // independent counter view. Restored English/Japanese text must
            // not flash when the owner reveals the translated counter.
            d.gameObject.SetActive(false);n.gameObject.SetActive(false);c.gameObject.SetActive(false);
            // Owner changes only the runtime value; the same cached template
            // remains the sole translation key.
            foreach(string count in new[]{"25","1000000"}){
                t.text=Corpus.T.FormatOriginal(Corpus.Values(count));
                var counter=owner.CreateFrame(delegate{return canvas!=null;},delegate(bool show){Show(group,show);});
                Need(counter.Begin(new[]{new PresentationUnit(Corpus.T,Corpus.Values(count),new UguiSlot("counter",t,14,null,90))},0)==DisplayState.Translated,"R33_DYNAMIC");
                yield return new WaitForEndOfFrame();
                Need(t.text==Corpus.T.FormatTranslated(host.PresentationStore.Lookup(Corpus.T.Source),Corpus.Values(count))&&Geometry(t)&&AllVisible(Pixels(t.rectTransform)),"R33_DYNAMIC_PIXELS");
                Need(AllBlank(Pixels(d.rectTransform,n.rectTransform,c.rectTransform)),"R33_RETIRED_VIEW_FLASH");
                Show(group,false);owner.ReleaseFrame(counter,true);
                Need(t.text==Corpus.T.FormatOriginal(Corpus.Values(count))&&t.fontSize==26,"R33_DYNAMIC_RESTORE");
            }
            // Never present the untranslated old content during the controlled
            // layout exercise; remove it before rendering the native slots.
            t.gameObject.SetActive(false);
            const string source="Open the door now.";
            string[] targets={"¡Abre la puerta ahora, por favor, y espera aquí!",
                "¡Abre la puerta, continúa por el pasillo y espera aquí hasta recibir la señal!"};
            Text stress=Make(canvas,font,"layout-stress",source,0);stress.rectTransform.sizeDelta=new Vector2(500,120);
            var mem=new Memory();var controlled=new FirstAppearance(mem,delegate{return Time.realtimeSinceStartup;},
                delegate{return stress!=null;},delegate(bool show){Show(group,show);});
            int[] layout=new int[2];
            for(int i=0;i<targets.Length;i++){
                Need(targets[i].Length>=source.Length*(i+2),"R33_LAYOUT_RATIO");
                mem.Answer=targets[i];
                var line=new Line("stress","controlled","en",source);
                Need(controlled.Begin(new[]{new PresentationUnit(line,new UguiSlot("stress",stress,14,null,120))},0)==DisplayState.Translated,"R33_LAYOUT");
                yield return new WaitForEndOfFrame();
                Need(stress.text==targets[i]&&Geometry(stress)&&AllVisible(Pixels(stress.rectTransform)),"R33_LAYOUT_PIXELS");
                layout[i]=Sum(Pixels(stress.rectTransform));Show(group,false);controlled.Close(true);
                Need(stress.text==source&&stress.fontSize==26,"R33_LAYOUT_RESTORE");
            }
            mem.Answer=null;
            var late=new Line("stress","controlled-late","en",source);
            Need(controlled.Begin(new[]{new PresentationUnit(late,new UguiSlot("stress",stress,14,null,120))},25)==DisplayState.Waiting,"R33_LATE_WAIT");
            controlled.Skip();mem.Answer=targets[0];
            yield return null;controlled.Tick();
            Need(controlled.State==DisplayState.Original&&stress.text==source,"R33_LATE_WRITE");
            Show(group,false);controlled.Close(true);stress.gameObject.SetActive(false);
            bool tmpPassed=false;
#if IA_R33_TMP
            var tmpGo=new GameObject("native-tmp-stress",typeof(RectTransform),typeof(CanvasRenderer));
            tmpGo.transform.SetParent(canvas.transform,false);var tmp=tmpGo.AddComponent<TextMeshProUGUI>();
            var asset=TMP_FontAsset.CreateFontAsset(font);Need(asset!=null,"R33_TMP_FONT");
            string missing;Need(asset.TryAddCharacters(source+targets[1],out missing),"R33_TMP_GLYPHS");
            tmp.font=asset;tmp.fontSize=26;tmp.color=Color.white;tmp.alignment=TextAlignmentOptions.Center;
            tmp.rectTransform.anchorMin=tmp.rectTransform.anchorMax=new Vector2(.5f,.5f);tmp.rectTransform.anchoredPosition=Vector2.zero;
            tmp.rectTransform.sizeDelta=new Vector2(500,120);tmp.margin=Vector4.zero;
            tmp.overflowMode=TextOverflowModes.Truncate;tmp.text=source;tmp.maxVisibleCharacters=5;tmp.ForceMeshUpdate();
            var slot=new TmpSlot("tmp",tmp,14,null,120);object original=slot.Capture();
            Need(slot.TrySet(targets[1])&&tmp.text==targets[1]&&tmp.maxVisibleCharacters<tmp.textInfo.characterCount,"R33_TMP_ANIMATION");
            slot.Reveal(1);Show(group,true);
            yield return new WaitForEndOfFrame();
            Need(tmp.maxVisibleCharacters==tmp.textInfo.characterCount&&!tmp.isTextTruncated&&!tmp.isTextOverflowing&&AllVisible(Pixels(tmp.rectTransform)),"R33_TMP_FRAMEBUFFER");
            Show(group,false);slot.Restore(original);Need(tmp.text==source&&tmp.maxVisibleCharacters==5&&tmp.fontSize==26,"R33_TMP_RESTORE");
            tmpPassed=true;Destroy(tmpGo);Destroy(asset);
#endif
            Need(!owner.Faulted&&owner.FrameCount==0,"R33_OWNER_LIFECYCLE");
            var receipt=new Receipt{schema="unity-r33-owner-native-v1",unity=Application.unityVersion,
#if ENABLE_IL2CPP
                backend="il2cpp",
#else
                backend="mono",
#endif
                reopened=reopen,width=Screen.width,height=Screen.height,first_visible_complete=true,
                blank_before_reveal=true,original_controls=true,native_pointer_dispatch=true,
                dynamic_values=true,exact_restore=true,ugui_2x=true,ugui_3x=true,
                late_original_preserved=true,tmp_full_animation=tmpPassed,real_framebuffer=true,
                hidden_frames=hidden,first_frame_pixels=Sum(pixels),layout_2x_pixels=layout[0],layout_3x_pixels=layout[1]};
            using(var stream=new FileStream(Arg("--r33-result"),FileMode.CreateNew))
            using(var writer=new StreamWriter(stream))writer.Write(JsonUtility.ToJson(receipt));
            succeeded=true;
        }
    }
}
