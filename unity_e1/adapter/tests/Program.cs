using System;
using System.Collections.Generic;
using System.Threading;
using Servidor.UnityE1;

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

    public float preferredWidth { get { return Math.Max(1, text.Length * fontSize * 0.5f); } }
    public float preferredHeight { get { return 20; } }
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
    public int Calls { get; private set; }

    public FakePreparedStore(string value, bool hasValue = true)
    {
        translation = value;
        found = hasValue;
    }

    public bool TryGetPrepared(string lineId, string context, string sourceLanguage,
        string sourceText, out string translatedText)
    {
        WorkerThreadId = Thread.CurrentThread.ManagedThreadId;
        Interlocked.Increment(ref Calls);
        translatedText = found ? translation : null;
        Completed.Set();
        return found;
    }
}

internal sealed class BlockingPreparedStore : IPreparedTranslationStore
{
    public readonly ManualResetEventSlim Started = new ManualResetEventSlim(false);
    public readonly ManualResetEventSlim Release = new ManualResetEventSlim(false);
    public readonly ManualResetEventSlim Completed = new ManualResetEventSlim(false);

    public bool TryGetPrepared(string lineId, string context, string sourceLanguage,
        string sourceText, out string translatedText)
    {
        Started.Set();
        Release.Wait(5000);
        translatedText = "JUGAR";
        Completed.Set();
        return true;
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
        Assert(UnityE1TextContract.Valid("PLAY 12", "JUGAR 12"), "preserve numeric tokens");
        Assert(!UnityE1TextContract.Valid("PLAY 12", "JUGAR 13"), "reject changed number");
        Assert(!UnityE1TextContract.Valid("Use {item}", "Usar {object}"), "reject changed placeholder");
        Assert(!UnityE1TextContract.Valid("PLAY\nNOW", "JUGAR"), "reject changed line breaks");
    }

    private static void TestReflectionSurface()
    {
        var component = new FakeTextSurface("PLAY");
        var surface = new UnityE1ReflectionSurface(component);
        Assert(surface.IsAlive, "active Unity object is alive");
        Assert(!surface.IsEditable, "display-only text is not editable");
        Assert(surface.TrySetText("JUGAR"), "fitting translation is applied");
        Assert(component.text == "JUGAR", "translated text is visible");
        Assert(component.LastTextSetThreadId == Thread.CurrentThread.ManagedThreadId, "surface mutation runs on caller thread");

        component.text = "PLAY";
        component.fontSize = 20;
        var tooLong = new FakeTextSurface("PLAY", 120, 30);
        var tooLongSurface = new UnityE1ReflectionSurface(tooLong);
        Assert(!tooLongSurface.TrySetText(new string('X', 100)), "non-fitting translation is rejected");
        Assert(tooLong.text == "PLAY", "failed fit restores original text");
        Assert(Math.Abs(tooLong.fontSize - 20) < 0.01f, "failed fit restores font size");

        var input = new FakeTextSurface("PLAYER NAME");
        input.ParentInput = new UnityEngine.UI.InputField();
        var inputSurface = new UnityE1ReflectionSurface(input);
        Assert(inputSurface.IsEditable, "uGUI input field is detected");
        Assert(!inputSurface.TrySetText("JUGADOR"), "editable input field is never modified");

        var tmpInput = new FakeTextSurface("ENTER NAME");
        tmpInput.ParentInput = new TMPro.TMP_InputField();
        Assert(new UnityE1ReflectionSurface(tmpInput).IsEditable, "TMP input field is detected");

        var inactive = new FakeTextSurface("PLAY");
        inactive.gameObject.activeInHierarchy = false;
        Assert(!new UnityE1ReflectionSurface(inactive).IsAlive, "inactive object is rejected");
    }

    private static void TestAsyncPreparedPresentation()
    {
        int mainThread = Thread.CurrentThread.ManagedThreadId;
        var component = new FakeTextSurface("PLAY");
        var surface = new UnityE1ReflectionSurface(component);
        var store = new FakePreparedStore("JUGAR");
        var presenter = new PreparedTextPresenter(store, UnityE1TextContract.Valid);

        Assert(presenter.Request(surface, "en", "PLAY"), "prepared lookup is queued");
        Assert(store.Completed.Wait(3000), "worker completed prepared lookup");
        Assert(store.WorkerThreadId != mainThread, "prepared lookup runs off the Unity thread");
        Assert(component.text == "PLAY", "worker does not mutate Unity text");
        presenter.Pump();
        Assert(component.text == "JUGAR", "main-thread pump applies prepared text");
        Assert(component.LastTextSetThreadId == mainThread, "main-thread pump owns UI mutation");

        var missComponent = new FakeTextSurface("PLAY");
        var missSurface = new UnityE1ReflectionSurface(missComponent);
        var missStore = new FakePreparedStore(null, false);
        var missPresenter = new PreparedTextPresenter(missStore, UnityE1TextContract.Valid);
        Assert(missPresenter.Request(missSurface, "en", "PLAY"), "cache miss lookup is queued");
        Assert(missStore.Completed.Wait(3000), "cache miss completed");
        missPresenter.Pump();
        Assert(missComponent.text == "PLAY", "cache miss preserves original");

        var editableComponent = new FakeTextSurface("PLAYER");
        editableComponent.ParentInput = new UnityEngine.UI.InputField();
        Assert(!presenter.Request(new UnityE1ReflectionSurface(editableComponent), "en", "PLAYER"),
            "editable field is not queued");

        var staleComponent = new FakeTextSurface("PLAY");
        var staleSurface = new UnityE1ReflectionSurface(staleComponent);
        var blockingStore = new BlockingPreparedStore();
        var stalePresenter = new PreparedTextPresenter(blockingStore, UnityE1TextContract.Valid);
        Assert(stalePresenter.Request(staleSurface, "en", "PLAY"), "stale lookup queued");
        Assert(blockingStore.Started.Wait(3000), "stale lookup started");
        staleComponent.text = "CHANGED BY GAME";
        blockingStore.Release.Set();
        Assert(blockingStore.Completed.Wait(3000), "stale lookup completed");
        stalePresenter.Pump();
        Assert(staleComponent.text == "CHANGED BY GAME", "stale cache result cannot overwrite new game text");
    }

    public static int Main()
    {
        TestStructuralContract();
        TestReflectionSurface();
        TestAsyncPreparedPresentation();
        Console.WriteLine("UNITY_E1_CSHARP_ADAPTER_ASSERTIONS_PASSED=" + assertions);
        return 0;
    }
}
