using System;

namespace UnityEngine {
    public class MonoBehaviour { }
    public enum RuntimePlatform { WindowsPlayer, Other }
    public static class Application {
        public static RuntimePlatform platform { get; set; }
    }
    public static class Time {
        public static float realtimeSinceStartup { get; set; }
    }
    public static class Screen {
        public static int width { get; set; }
        public static int height { get; set; }
    }
    public struct Rect {
        public float x, y, width, height;
        public Rect(float x, float y, float width, float height) {
            this.x=x; this.y=y; this.width=width; this.height=height;
        }
    }
    public static class GUILayout {
        public static void Label(string text) { }
        public static void BeginHorizontal() { }
        public static bool Button(string text) { return false; }
        public static void EndHorizontal() { }
    }
    public static class GUI {
        public delegate void WindowFunction(int id);
        public static void DragWindow() { }
        public static Rect Window(int id, Rect rect, WindowFunction function, string title) {
            return rect;
        }
    }
    public static class JsonUtility {
        public static T FromJson<T>(string json) { return default(T); }
        public static string ToJson(object value) { return "{}"; }
    }
}

namespace UnityEngine.Networking {
    public class DownloadHandler {
        public string text { get; set; }
    }
    public sealed class DownloadHandlerBuffer : DownloadHandler { }
    public class UploadHandler { }
    public sealed class UploadHandlerRaw : UploadHandler {
        public UploadHandlerRaw(byte[] data) { }
    }
    public sealed class UnityWebRequest : IDisposable {
        public enum Result { Success, ConnectionError, ProtocolError, DataProcessingError }
        public Result result { get; set; }
        public bool isDone { get; set; }
        public ulong downloadedBytes { get; set; }
        public long responseCode { get; set; }
        public bool isNetworkError { get; set; }
        public bool isHttpError { get; set; }
        public int redirectLimit { get; set; }
        public int timeout { get; set; }
        public DownloadHandler downloadHandler { get; set; }
        public UploadHandler uploadHandler { get; set; }

        public UnityWebRequest(string uri, string method) {
            downloadHandler = new DownloadHandlerBuffer();
        }
        public static UnityWebRequest Get(string uri) {
            return new UnityWebRequest(uri, "GET");
        }
        public void SetRequestHeader(string name, string value) { }
        public void SendWebRequest() { }
        public void Abort() { }
        public void Dispose() { }
    }
}
