using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;
using System.Threading;
using Servidor.UnityR1;

namespace HarmonyLib
{
    public static class AccessTools
    {
        public static Type TypeByName(string name)
        {
            foreach (var assembly in AppDomain.CurrentDomain.GetAssemblies())
            {
                var type = assembly.GetType(name, false);
                if (type != null) return type;
            }
            return null;
        }
    }
}

namespace UnityEngine.UI
{
    public sealed class InputField { }
}

namespace TMPro
{
    public sealed class TMP_InputField { }
}

internal sealed class FakeGameObject
{
    public bool activeInHierarchy { get; set; } = true;
}

internal sealed class FakeRect
{
    public float width { get; set; }
    public float height { get; set; }
}

internal sealed class FakeRectTransform
{
    public FakeRect rect { get; set; }
}

internal sealed class FakeTransform
{
    public FakeGameObject gameObject { get; set; }
    public FakeTransform parent { get; set; }
}

internal sealed class FakeTextSurface
{
    private static int nextId;
    private string textValue;
    public readonly int Id = Interlocked.Increment(ref nextId);
    public int LastTextSetThreadId { get; private set; }
    public float fontSize { get; set; }
    public FakeRectTransform rectTransform { get; private set; }
    public FakeGameObject gameObject { get; private set; }
    public FakeTransform transform { get; private set; }
    public object ParentInput { get; set; }
    public bool InvalidMetrics { get; set; }

    public FakeTextSurface(string text, float width = 300, float height = 40)
    {
        textValue = text;
        fontSize = 20;
        gameObject = new FakeGameObject();
        rectTransform = new FakeRectTransform { rect = new FakeRect { width = width, height = height } };
        transform = new FakeTransform { gameObject = gameObject };
        LastTextSetThreadId = Thread.CurrentThread.ManagedThreadId;
    }

    public string text
    {
        get { return textValue; }
        set
        {
            textValue = value;
            LastTextSetThreadId = Thread.CurrentThread.ManagedThreadId;
        }
    }

    public float preferredWidth { get { return InvalidMetrics ? Single.NaN : Math.Max(1, text.Length * fontSize * 0.5f); } }
    public float preferredHeight { get { return InvalidMetrics ? Single.NaN : 20; } }
    public string GetInstanceID() { return Id.ToString(); }

    public object GetComponentInParent(Type type)
    {
        return ParentInput != null && type.IsInstanceOfType(ParentInput) ? ParentInput : null;
    }
}

internal sealed class FakePreparedStore : IPreparedTranslationStore
{
    private readonly string translation;
    private readonly bool found;
    public readonly ManualResetEventSlim Completed = new ManualResetEventSlim(false);
    public int WorkerThreadId { get; private set; }
    public int Calls;

    public FakePreparedStore(string value, bool hasValue = true)
    {
        translation = value;
        found = hasValue;
    }

    public bool TryGetPrepared(string sourceLanguage, string sourceText,
        out string translatedText)
    {
        WorkerThreadId = Thread.CurrentThread.ManagedThreadId;
        Interlocked.Increment(ref Calls);
        translatedText = found ? translation : null;
        Completed.Set();
        return found;
    }
}

internal sealed class MutablePreparedStore : IPreparedTranslationStore
{
    public readonly ManualResetEventSlim Completed = new ManualResetEventSlim(false);
    public volatile bool Found;
    public int Calls;

    public bool TryGetPrepared(string sourceLanguage, string sourceText, out string translatedText)
    {
        Interlocked.Increment(ref Calls);
        translatedText = Found ? "JUGAR" : null;
        Completed.Set();
        return Found;
    }
}

internal sealed class BlockingPreparedStore : IPreparedTranslationStore
{
    public readonly ManualResetEventSlim Started = new ManualResetEventSlim(false);
    public readonly ManualResetEventSlim Release = new ManualResetEventSlim(false);
    public readonly ManualResetEventSlim Completed = new ManualResetEventSlim(false);

    public bool TryGetPrepared(string sourceLanguage, string sourceText,
        out string translatedText)
    {
        Started.Set();
        Release.Wait(5000);
        translatedText = "JUGAR";
        Completed.Set();
        return true;
    }
}

internal sealed class FakeLoopbackServer : IDisposable
{
    private readonly TcpListener listener;
    private readonly Thread thread;
    private readonly string response;
    public int Port { get; private set; }
    public string RequestPath { get; private set; }
    public string RequestToken { get; private set; }
    public string RequestBody { get; private set; }

    public FakeLoopbackServer(string jsonResponse)
    {
        response = jsonResponse;
        listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start();
        Port = ((IPEndPoint)listener.LocalEndpoint).Port;
        thread = new Thread(Serve);
        thread.IsBackground = true;
        thread.Start();
    }

    private void Serve()
    {
        try
        {
            using (TcpClient client = listener.AcceptTcpClient())
            using (NetworkStream stream = client.GetStream())
            {
                MemoryStream headerBytes = new MemoryStream();
                int state = 0;
                while (headerBytes.Length < 16384)
                {
                    int value = stream.ReadByte();
                    if (value < 0) return;
                    headerBytes.WriteByte((byte)value);
                    if ((state == 0 || state == 2) && value == 13) state++;
                    else if ((state == 1 || state == 3) && value == 10)
                    {
                        state++;
                        if (state == 4) break;
                    }
                    else state = value == 13 ? 1 : 0;
                }
                string header = Encoding.ASCII.GetString(headerBytes.ToArray());
                string[] lines = header.Split(new string[] { "\r\n" }, StringSplitOptions.None);
                if (lines.Length > 0)
                {
                    string[] first = lines[0].Split(' ');
                    if (first.Length > 1) RequestPath = first[1];
                }
                int length = 0;
                foreach (string line in lines)
                {
                    if (line.StartsWith("Content-Length:", StringComparison.OrdinalIgnoreCase))
                        Int32.TryParse(line.Substring(line.IndexOf(':') + 1).Trim(), out length);
                    if (line.StartsWith("X-IA-Token:", StringComparison.OrdinalIgnoreCase))
                        RequestToken = line.Substring(line.IndexOf(':') + 1).Trim();
                }
                if (length < 0 || length > 65536) return;
                byte[] body = new byte[length];
                int offset = 0;
                while (offset < length)
                {
                    int read = stream.Read(body, offset, length - offset);
                    if (read <= 0) return;
                    offset += read;
                }
                RequestBody = Encoding.UTF8.GetString(body);
                byte[] payload = Encoding.UTF8.GetBytes(response);
                string responseHeader = "HTTP/1.1 200 OK\r\nContent-Type: application/json; charset=utf-8\r\nContent-Length: " +
                    payload.Length.ToString() + "\r\nConnection: close\r\n\r\n";
                byte[] prefix = Encoding.ASCII.GetBytes(responseHeader);
                stream.Write(prefix, 0, prefix.Length);
                stream.Write(payload, 0, payload.Length);
                stream.Flush();
            }
        }
        catch { }
    }

    public bool Wait(int milliseconds) { return thread.Join(milliseconds); }

    public void Dispose()
    {
        try { listener.Stop(); } catch { }
        try { thread.Join(1000); } catch { }
    }
}

internal static class Program
{
    private static int assertions;

    private static void Assert(bool condition, string message)
    {
        assertions++;
        if (!condition) throw new Exception("ASSERTION FAILED: " + message);
    }

    private static void TestStructuralContract()
    {
        Assert(UnityR1TextContract.Valid("PLAY 12", "JUGAR 12"), "preserve numeric tokens");
        Assert(!UnityR1TextContract.Valid("PLAY 12", "JUGAR 13"), "reject changed number");
        Assert(!UnityR1TextContract.Valid("Use {item}", "Usar {object}"), "reject changed placeholder");
        Assert(!UnityR1TextContract.Valid("PLAY\nNOW", "JUGAR"), "reject changed line breaks");
    }

    private static void TestReflectionSurface()
    {
        var component = new FakeTextSurface("PLAY");
        var surface = new UnityR1ReflectionSurface(component);
        Assert(surface.IsAlive, "active Unity object is alive");
        Assert(!surface.IsEditable, "display-only text is not editable");
        Assert(surface.TrySetText("JUGAR"), "fitting translation is applied");
        Assert(component.text == "JUGAR", "translated text is visible");
        Assert(Math.Abs(component.fontSize - 20) < 0.01f, "successful presentation preserves original font size");
        Assert(component.LastTextSetThreadId == Thread.CurrentThread.ManagedThreadId, "surface mutation runs on caller thread");

        component.text = "PLAY";
        component.fontSize = 20;
        var tooLong = new FakeTextSurface("PLAY", 120, 30);
        var tooLongSurface = new UnityR1ReflectionSurface(tooLong);
        Assert(!tooLongSurface.TrySetText(new string('X', 100)), "non-fitting translation is rejected");
        Assert(tooLong.text == "PLAY", "failed fit restores original text");
        Assert(Math.Abs(tooLong.fontSize - 20) < 0.01f, "failed fit restores font size");

        var invalidMetrics = new FakeTextSurface("PLAY");
        invalidMetrics.InvalidMetrics = true;
        Assert(!new UnityR1ReflectionSurface(invalidMetrics).TrySetText("JUGAR"),
            "unavailable layout metrics fail closed");
        Assert(invalidMetrics.text == "PLAY", "invalid layout metrics preserve original text");

        var input = new FakeTextSurface("PLAYER NAME");
        input.ParentInput = new UnityEngine.UI.InputField();
        var inputSurface = new UnityR1ReflectionSurface(input);
        Assert(inputSurface.IsEditable, "uGUI input field is detected");
        Assert(!inputSurface.TrySetText("JUGADOR"), "editable input field is never modified");

        var tmpInput = new FakeTextSurface("ENTER NAME");
        tmpInput.ParentInput = new TMPro.TMP_InputField();
        Assert(new UnityR1ReflectionSurface(tmpInput).IsEditable, "TMP input field is detected");

        var inactive = new FakeTextSurface("PLAY");
        inactive.gameObject.activeInHierarchy = false;
        Assert(!new UnityR1ReflectionSurface(inactive).IsAlive, "inactive object is rejected");
    }

    private static void TestAsyncPreparedPresentation()
    {
        int mainThread = Thread.CurrentThread.ManagedThreadId;
        var component = new FakeTextSurface("PLAY");
        var surface = new UnityR1ReflectionSurface(component);
        var store = new FakePreparedStore("JUGAR");
        var presenter = new PreparedTextPresenter(store, UnityR1TextContract.Valid);

        Assert(presenter.Request(surface, "en", "PLAY"), "prepared lookup is queued");
        Assert(store.Completed.Wait(3000), "worker completed prepared lookup");
        Assert(store.WorkerThreadId != mainThread, "prepared lookup runs off the Unity thread");
        Assert(component.text == "PLAY", "worker does not mutate Unity text");
        presenter.Pump();
        Assert(component.text == "JUGAR", "main-thread pump applies prepared text");
        Assert(component.LastTextSetThreadId == mainThread, "main-thread pump owns UI mutation");

        var missComponent = new FakeTextSurface("PLAY");
        var missSurface = new UnityR1ReflectionSurface(missComponent);
        var missStore = new FakePreparedStore(null, false);
        var missPresenter = new PreparedTextPresenter(missStore, UnityR1TextContract.Valid);
        Assert(missPresenter.Request(missSurface, "en", "PLAY"), "cache miss lookup is queued");
        Assert(missStore.Completed.Wait(3000), "cache miss completed");
        missPresenter.Pump();
        Assert(missComponent.text == "PLAY", "cache miss preserves original");

        var editableComponent = new FakeTextSurface("PLAYER");
        editableComponent.ParentInput = new UnityEngine.UI.InputField();
        Assert(!presenter.Request(new UnityR1ReflectionSurface(editableComponent), "en", "PLAYER"),
            "editable field is not queued");

        var staleComponent = new FakeTextSurface("PLAY");
        var staleSurface = new UnityR1ReflectionSurface(staleComponent);
        var blockingStore = new BlockingPreparedStore();
        var stalePresenter = new PreparedTextPresenter(blockingStore, UnityR1TextContract.Valid);
        Assert(stalePresenter.Request(staleSurface, "en", "PLAY"), "stale lookup queued");
        Assert(blockingStore.Started.Wait(3000), "stale lookup started");
        staleComponent.text = "CHANGED BY GAME";
        blockingStore.Release.Set();
        Assert(blockingStore.Completed.Wait(3000), "stale lookup completed");
        stalePresenter.Pump();
        Assert(staleComponent.text == "CHANGED BY GAME", "stale cache result cannot overwrite new game text");
    }

    private static void TestCacheMissRetriesUntilPrepared()
    {
        var component = new FakeTextSurface("PLAY");
        var surface = new UnityR1ReflectionSurface(component);
        var store = new MutablePreparedStore();
        var presenter = new PreparedTextPresenter(store, UnityR1TextContract.Valid);

        Assert(presenter.Request(surface, "en", "PLAY"), "initial cache lookup is queued");
        Assert(store.Completed.Wait(3000), "initial cache miss completed");
        Thread.Sleep(25);
        presenter.Pump();
        Assert(component.text == "PLAY", "initial cache miss keeps original text");

        store.Found = true;
        store.Completed.Reset();
        for (int i = 0; i < 119; i++) presenter.Pump();
        Assert(store.Calls == 1, "retry backoff prevents per-frame cache polling");
        presenter.Pump();
        Assert(SpinWait.SpinUntil(() => store.Calls >= 2, 3000), "bounded retry is queued after delay");
        Assert(store.Completed.Wait(3000), "prepared cache retry completed");
        Thread.Sleep(25);
        presenter.Pump();
        Assert(component.text == "JUGAR", "text updates when preparation finishes later");
    }

    private static void TestLoopbackPreparedClient()
    {
        string token = new string('a', 64);
        bool invalidTokenRejected = false;
        try { new LoopbackPreparedStore(12345, new string('x', 64)); }
        catch (ArgumentException) { invalidTokenRejected = true; }
        Assert(invalidTokenRejected, "non-hex session tokens are rejected");
        string source = "PLAY \"NOW\"\n";
        string reply = JsonSerializer.Serialize(new Dictionary<string, object> {
            { "found", true }, { "translated", "JUGAR \"AHORA\"\n" }
        });
        using (FakeLoopbackServer server = new FakeLoopbackServer(reply))
        {
            var store = new LoopbackPreparedStore(server.Port, token);
            string translated;
            Assert(store.TryGetPrepared("en", source, out translated),
                "loopback client receives prepared translation");
            Assert(translated == "JUGAR \"AHORA\"\n", "loopback client decodes JSON escapes");
            Assert(server.Wait(3000), "loopback server completed request");
            Assert(server.RequestPath == "/v1/prepared-lookup", "client uses prepared-only route");
            Assert(server.RequestToken == token, "client supplies session token");
            using (JsonDocument body = JsonDocument.Parse(server.RequestBody))
            {
                Assert(body.RootElement.GetProperty("language").GetString() == "en", "request carries source language");
                Assert(body.RootElement.GetProperty("source").GetString() == source, "request safely escapes source text");
            }
        }

        using (FakeLoopbackServer server = new FakeLoopbackServer("{\"found\":false,\"translated\":null}"))
        {
            var store = new LoopbackPreparedStore(server.Port, token);
            string translated;
            Assert(!store.TryGetPrepared("en", "UNPREPARED", out translated),
                "loopback client treats cache miss as no translation");
            Assert(translated == null, "cache miss returns no translated text");
        }
    }

    public static int Main()
    {
        TestStructuralContract();
        TestReflectionSurface();
        TestAsyncPreparedPresentation();
        TestCacheMissRetriesUntilPrepared();
        TestLoopbackPreparedClient();
        Console.WriteLine("UNITY_R1_CSHARP_ADAPTER_ASSERTIONS_PASSED=" + assertions);
        return 0;
    }
}
