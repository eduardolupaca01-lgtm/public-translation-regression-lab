// New opt-in native presentation adapter for an authorized Unity project.
// Requires Unity 2021.3+ and TextMeshPro. Not an injector or binary installer.
using System;
using System.Collections;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using TMPro;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.UI;

namespace Servidor.UnityR1 {
    public sealed class UnityTextSlot : MonoBehaviour {
        [SerializeField] Text legacy;
        [SerializeField] TMP_Text tmp;
        [SerializeField, Range(8, 32)] int minimumFontSize = 12;
        int generation;
        string original = "", painted = "";
        string sessionToken;
        int port;
        string language;
        int originalSize;
        float originalTmpSize;
        bool originalAuto;
        HorizontalWrapMode originalHorizontal;
        VerticalWrapMode originalVertical;
        bool configured, saved;
        public string Status { get; private set; } = "idle";
        static readonly Regex Controls = new Regex(@"<[^<>\r\n]+>|\{[^{}\r\n]+\}|%(?:\d+\$)?[sdif]|\[[A-Za-z0-9_ +.\-]+\]");
        static readonly Regex Numbers = new Regex(@"(?<!\w)\d+(?:[.,:/]\d+)*%?");
        [Serializable] class Request { public string source, target, text; }
        [Serializable] class Reply { public string source, target, translated; }
        // Host supplies credentials from its verified game-local session. Never expose them in logs.
        public void Configure(int loopbackPort, string token, string sourceLanguage) {
            if (loopbackPort < 1024 || loopbackPort > 65535 || string.IsNullOrEmpty(token) || (sourceLanguage != "en" && sourceLanguage != "ja")) throw new ArgumentException("session");
            if ((legacy == null) == (tmp == null)) throw new InvalidOperationException("assign exactly one presentation control");
            if (GetComponentInParent<InputField>() != null || GetComponentInParent<TMP_InputField>() != null) throw new InvalidOperationException("editable field");
            ++generation; port = loopbackPort; sessionToken = token; language = sourceLanguage; configured = true;
        }
        string Current { get { return tmp != null ? tmp.text : legacy.text; } }
        void SaveLayout() {
            if (saved) return;
            if (tmp != null) { originalTmpSize = tmp.fontSize; originalAuto = tmp.enableAutoSizing; }
            else { originalSize = legacy.fontSize; originalAuto = legacy.resizeTextForBestFit; originalHorizontal = legacy.horizontalOverflow; originalVertical = legacy.verticalOverflow; }
            saved = true;
        }
        void RestoreLayout() {
            if (!saved) return;
            if (tmp != null) { tmp.fontSize = originalTmpSize; tmp.enableAutoSizing = originalAuto; }
            else if (legacy != null) { legacy.fontSize = originalSize; legacy.resizeTextForBestFit = originalAuto; legacy.horizontalOverflow = originalHorizontal; legacy.verticalOverflow = originalVertical; }
            saved = false;
        }
        // Explicit display-only hook; never use it for keys, editable fields, or game logic.
        public void Present(string source) {
            if (!configured || string.IsNullOrWhiteSpace(source) || !isActiveAndEnabled) return;
            if (GetComponentInParent<InputField>() != null || GetComponentInParent<TMP_InputField>() != null) return;
            ++generation; RestoreLayout(); original = source; painted = source;
            if (tmp != null) tmp.text = source; else legacy.text = source;
            Status = "pending";
            StartCoroutine(Resolve(generation, source));
        }
        static bool Valid(string source, string answer) {
            if (string.IsNullOrWhiteSpace(answer) || source == answer || answer.IndexOf('\0') >= 0) return false;
            var a = Controls.Matches(source).Cast<Match>().Select(x => x.Value);
            var b = Controls.Matches(answer).Cast<Match>().Select(x => x.Value);
            if (!a.SequenceEqual(b)) return false;
            string plainA = Controls.Replace(source, ""), plainB = Controls.Replace(answer, "");
            if (plainA.IndexOfAny(new[]{'<','>','{','}'}) >= 0 || plainB.IndexOfAny(new[]{'<','>','{','}'}) >= 0) return false;
            return plainB.Any(char.IsLetter) && source.Count(c => c == '\n') == answer.Count(c => c == '\n') && Numbers.Matches(plainA).Cast<Match>().Select(x => x.Value).OrderBy(x=>x).SequenceEqual(Numbers.Matches(plainB).Cast<Match>().Select(x => x.Value).OrderBy(x=>x));
        }
        IEnumerator Resolve(int ticket, string source) {
            byte[] body = Encoding.UTF8.GetBytes(JsonUtility.ToJson(new Request { source=language, target="es", text=source }));
            if (body.Length > 8192) { Status="request-size"; yield break; }
            using (var request = new UnityWebRequest("http://127.0.0.1:"+port+"/translate", "POST")) {
                request.uploadHandler = new UploadHandlerRaw(body);
                request.downloadHandler = new DownloadHandlerBuffer();
                request.SetRequestHeader("Content-Type", "application/json");
                request.SetRequestHeader("X-IA-Token", sessionToken);
                request.redirectLimit=0; request.timeout=3;
                yield return request.SendWebRequest();
                if (ticket!=generation || !isActiveAndEnabled || Current!=source) yield break;
                if (request.result!=UnityWebRequest.Result.Success || request.downloadedBytes>65536) { Status="worker-unavailable"; yield break; }
                Reply reply=null;
                try { reply=JsonUtility.FromJson<Reply>(request.downloadHandler.text); } catch (ArgumentException) { }
                if (reply==null || reply.source!=language || reply.target!="es" || !Valid(source,reply.translated)) { Status="rejected"; yield break; }
                if (!FitAndPublish(reply.translated)) { Status="native-reflow-required"; yield break; }
                painted=reply.translated; Status="displayed";
            }
        }
        bool FitAndPublish(string candidate) {
            SaveLayout();
            if (tmp!=null) {
                var rect=tmp.rectTransform.rect;
                var margin=tmp.margin;
                float w=rect.width-margin.x-margin.z, h=rect.height-margin.y-margin.w;
                if (w<=0 || h<=0) { RestoreLayout(); return false; }
                // The full text is measured; no substring or original-length cap.
                tmp.enableAutoSizing=false;
                float start=originalTmpSize, floor=Mathf.Min(start,minimumFontSize);
                for (float size=start;size>=floor;size-=1f) {
                    tmp.fontSize=size;
                    Vector2 pref=tmp.GetPreferredValues(candidate,w,float.PositiveInfinity);
                    if (pref.x<=w+0.1f && pref.y<=h+0.1f) { tmp.text=candidate; return true; }
                }
            } else {
                Rect rect=legacy.rectTransform.rect;
                if (rect.width<=0 || rect.height<=0 || legacy.font==null) { RestoreLayout(); return false; }
                legacy.resizeTextForBestFit=false; legacy.horizontalOverflow=HorizontalWrapMode.Wrap; legacy.verticalOverflow=VerticalWrapMode.Overflow;
                var generator=new TextGenerator();
                int floor=Mathf.Min(originalSize,minimumFontSize);
                for (int size=originalSize;size>=floor;--size) {
                    var settings=legacy.GetGenerationSettings(rect.size); settings.fontSize=size;
                    float h=generator.GetPreferredHeight(candidate,settings)/legacy.pixelsPerUnit;
                    float w=generator.GetPreferredWidth(candidate,settings)/legacy.pixelsPerUnit;
                    if (w<=rect.width+0.1f && h<=rect.height+0.1f) { legacy.fontSize=size; legacy.text=candidate; return true; }
                }
            }
            RestoreLayout(); return false;
        }
        // A typewriter must call this using the complete source, not text substrings.
        // Preserve fractional reveal progress; reveal completion always shows the full translation.
        public void Reveal(float fraction) {
            if (tmp==null || !configured || Current!=painted) return;
            tmp.ForceMeshUpdate();
            tmp.maxVisibleCharacters=fraction>=1f?int.MaxValue:Mathf.FloorToInt(tmp.textInfo.characterCount*Mathf.Clamp01(fraction));
        }
        void OnDisable() {
            ++generation; StopAllCoroutines();
            if (configured && (legacy!=null || tmp!=null) && Current==painted) {
                if(tmp!=null) tmp.text=original; else legacy.text=original;
                RestoreLayout();
            }
            Status="inactive";
        }
    }
}
