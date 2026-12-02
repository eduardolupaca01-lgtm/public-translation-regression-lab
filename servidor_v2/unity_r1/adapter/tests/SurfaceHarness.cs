using System;
using System.Reflection;
using System.Threading;
using Servidor.UnityR1;

namespace HarmonyLib
{
    public static class AccessTools
    {
        public static Type TypeByName(string name)
        {
            foreach (Assembly assembly in AppDomain.CurrentDomain.GetAssemblies())
            {
                Type type = assembly.GetType(name, false);
                if (type != null) return type;
            }
            return null;
        }
    }
}

namespace UnityEngine
{
    public sealed class Vector2
    {
        public float x;
        public float y;
        public Vector2(float x, float y) { this.x = x; this.y = y; }
    }

    public sealed class Rect
    {
        public float width;
        public float height;
        public Rect(float width, float height) { this.width = width; this.height = height; }
    }

    public sealed class GameObject
    {
        public bool activeInHierarchy { get; set; } = true;
    }

    public sealed class Transform
    {
        public GameObject gameObject { get; set; } = new GameObject();
        public Transform parent { get; set; }
    }

    public sealed class Bounds
    {
        public Vector2 size { get; set; }
    }

    public sealed class Renderer
    {
        public Bounds bounds { get; set; }
    }

    public sealed class Font { }

    public sealed class TextMesh
    {
        private string value;
        private readonly Renderer renderer;
        public GameObject gameObject { get; private set; }
        public Font font { get; private set; }
        public int Id { get; private set; }
        private static int nextId;
        public TextMesh(string text)
        {
            value = text;
            Id = Interlocked.Increment(ref nextId);
            gameObject = new GameObject();
            font = new Font();
            renderer = new Renderer();
            UpdateBounds();
        }
        public string text
        {
            get { return value; }
            set { this.value = value; UpdateBounds(); }
        }
        private void UpdateBounds()
        {
            renderer.bounds = new Bounds { size = new Vector2(Math.Max(1, value.Length * 10), 20) };
        }
        public int GetInstanceID() { return Id; }
        public object GetComponent(Type type) { return type == typeof(Renderer) ? renderer : null; }
    }

    public sealed class GUIContent
    {
        public string text { get; set; }
        public object image { get; set; }
        public string tooltip { get; set; }
        public GUIContent(string text) { this.text = text; }
        public GUIContent(string text, object image, string tooltip)
        {
            this.text = text;
            this.image = image;
            this.tooltip = tooltip;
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

namespace UnityEngine.UIElements
{
    public class VisualElement
    {
        public enum MeasureMode { Undefined, Exactly, AtMost }
        public object panel { get; set; }
        public bool visible { get; set; } = true;
        public VisualElement parent { get; set; }
        public UnityEngine.Rect worldBound { get; set; }
        public UnityEngine.Vector2 MeasureTextSize(string text, float width, MeasureMode widthMode, float height, MeasureMode heightMode)
        {
            float required = text.Length * 8;
            return new UnityEngine.Vector2(Math.Min(required, width), required > width ? 40 : 20);
        }
    }

    public class TextElement : VisualElement
    {
        public string text { get; set; }
    }

    public class TextField : VisualElement { }
}

public sealed class UIInput { }

public sealed class UILabel
{
    private string value;
    public UnityEngine.GameObject gameObject { get; private set; }
    public UnityEngine.Transform transform { get; private set; }
    public object font { get; private set; }
    public object ParentInput { get; set; }
    public int width { get; set; }
    public int height { get; set; }
    public int Id { get; private set; }
    private static int nextId;
    public UILabel(string text, int width, int height)
    {
        value = text;
        this.width = width;
        this.height = height;
        gameObject = new UnityEngine.GameObject();
        transform = new UnityEngine.Transform { gameObject = gameObject };
        font = new object();
        Id = Interlocked.Increment(ref nextId);
    }
    public string text { get { return value; } set { this.value = value; } }
    public UnityEngine.Vector2 printedSize { get { return new UnityEngine.Vector2(value.Length * 8, 20); } }
    public int GetInstanceID() { return Id; }
    public object GetComponentInParent(Type type) { return ParentInput != null && type.IsInstanceOfType(ParentInput) ? ParentInput : null; }
}

public static class FakeGUI
{
    public static void Label(string text) { }
    public static void Label(UnityEngine.GUIContent content) { }
}

internal sealed class FakePreparedStore : IPreparedTranslationStore
{
    private readonly string translated;
    private readonly bool found;
    public readonly ManualResetEventSlim Completed = new ManualResetEventSlim(false);
    public int WorkerThreadId;
    public FakePreparedStore(string value, bool hasValue = true) { translated = value; found = hasValue; }
    public bool TryGetPrepared(string language, string source, out string value)
    {
        WorkerThreadId = Thread.CurrentThread.ManagedThreadId;
        value = found ? translated : null;
        Completed.Set();
        return found;
    }
}

internal static class SurfaceHarness
{
    private static int assertions;
    private static void Assert(bool value, string message)
    {
        assertions++;
        if (!value) throw new Exception("ASSERTION FAILED: " + message);
    }

    private static void TestUiToolkit()
    {
        var label = new UnityEngine.UIElements.TextElement
        {
            text = "PLAY",
            panel = new object(),
            worldBound = new UnityEngine.Rect(100, 30)
        };
        var surface = new UnityR1UiToolkitSurface(label);
        Assert(surface.IsAlive, "UI Toolkit element with panel is alive");
        Assert(!surface.IsEditable, "UI Toolkit label is display-only");
        Assert(surface.TrySetText("JUGAR"), "UI Toolkit translation fitting the visual bounds is accepted");
        Assert(label.text == "JUGAR", "UI Toolkit text is replaced");
        Assert(!surface.TrySetText(new string('X', 40)), "UI Toolkit translation exceeding width is rejected");
        Assert(label.text == "JUGAR", "UI Toolkit overflow leaves the last valid text untouched");

        var field = new UnityEngine.UIElements.TextElement
        {
            text = "PLAYER",
            panel = new object(),
            worldBound = new UnityEngine.Rect(100, 30),
            parent = new UnityEngine.UIElements.TextField()
        };
        var fieldSurface = new UnityR1UiToolkitSurface(field);
        Assert(fieldSurface.IsEditable, "UI Toolkit TextField ancestor is detected");
        Assert(!fieldSurface.TrySetText("JUGADOR"), "UI Toolkit editable text is never changed");
    }

    private static void TestNGuI()
    {
        var label = new UILabel("PLAY", 100, 30);
        var surface = new UnityR1NGuISurface(label);
        Assert(surface.IsAlive, "NGUI label is alive");
        Assert(!surface.IsEditable, "NGUI display label is not editable");
        Assert(surface.TrySetText("JUGAR"), "NGUI printed-size measurement accepts fitting text");
        Assert(label.text == "JUGAR", "NGUI text is replaced");
        Assert(!surface.TrySetText(new string('X', 30)), "NGUI text exceeding fixed widget bounds is rejected");
        Assert(label.text == "JUGAR", "NGUI overflow restores original text");

        var input = new UILabel("PLAYER", 100, 30);
        input.ParentInput = new UIInput();
        Assert(new UnityR1NGuISurface(input).IsEditable, "NGUI UIInput ancestor is detected");
    }

    private static void TestTextMesh()
    {
        var mesh = new UnityEngine.TextMesh("LONGER");
        var surface = new UnityR1TextMeshSurface(mesh);
        Assert(surface.IsAlive, "TextMesh component is alive");
        Assert(surface.TrySetText("SHORT"), "TextMesh translation that does not grow mesh bounds is accepted");
        Assert(mesh.text == "SHORT", "TextMesh text is replaced");
        Assert(!surface.TrySetText("A MUCH LONGER TRANSLATION"), "TextMesh growth beyond original bounds is rejected");
        Assert(mesh.text == "SHORT", "TextMesh overflow restores original text");
    }

    private static void TestFactory()
    {
        Assert(UnityR1SurfaceFactory.Create(new UnityEngine.TextMesh("A")) is UnityR1TextMeshSurface,
            "surface factory selects TextMesh adapter");
        Assert(UnityR1SurfaceFactory.Create(new UILabel("A", 50, 20)) is UnityR1NGuISurface,
            "surface factory selects NGUI adapter");
        Assert(UnityR1SurfaceFactory.Create(new UnityEngine.UIElements.TextElement()) is UnityR1UiToolkitSurface,
            "surface factory selects UI Toolkit adapter");
    }

    private static void TestImGuiResolver()
    {
        var store = new FakePreparedStore("JUGAR");
        var resolver = new UnityR1ValueResolver(store, UnityR1TextContract.Valid);
        UnityR1ImGuiHooks.Configure(resolver, delegate(string value) { return "en"; });

        MethodInfo stringLabel = typeof(FakeGUI).GetMethod("Label", new Type[] { typeof(string) });
        object[] stringArgs = new object[] { "PLAY" };
        UnityR1ImGuiHooks.BeforeLabel(stringLabel, stringArgs);
        Assert((string)stringArgs[0] == "PLAY", "IMGUI cache miss keeps the original string");
        Assert(store.Completed.Wait(3000), "IMGUI resolver performs lookup on a worker thread");
        Assert(store.WorkerThreadId != Thread.CurrentThread.ManagedThreadId, "IMGUI lookup never blocks the Unity thread");
        resolver.Pump();
        UnityR1ImGuiHooks.BeforeLabel(stringLabel, stringArgs);
        Assert((string)stringArgs[0] == "JUGAR", "IMGUI string label uses cached translation on the next draw");

        var contentStore = new FakePreparedStore("INICIAR");
        var contentResolver = new UnityR1ValueResolver(contentStore, UnityR1TextContract.Valid);
        UnityR1ImGuiHooks.Configure(contentResolver, delegate(string value) { return "en"; });
        MethodInfo contentLabel = typeof(FakeGUI).GetMethod("Label", new Type[] { typeof(UnityEngine.GUIContent) });
        var original = new UnityEngine.GUIContent("START", new object(), "Start game");
        object[] contentArgs = new object[] { original };
        UnityR1ImGuiHooks.BeforeLabel(contentLabel, contentArgs);
        Assert(contentStore.Completed.Wait(3000), "IMGUI GUIContent lookup completes asynchronously");
        contentResolver.Pump();
        UnityR1ImGuiHooks.BeforeLabel(contentLabel, contentArgs);
        var replaced = contentArgs[0] as UnityEngine.GUIContent;
        Assert(replaced != null && replaced.text == "INICIAR", "IMGUI GUIContent label uses cached translation");
        Assert(Object.ReferenceEquals(replaced.image, original.image), "IMGUI replacement preserves icon");
        Assert(replaced.tooltip == original.tooltip, "IMGUI replacement preserves tooltip");
        Assert(original.text == "START", "IMGUI does not mutate the game's shared GUIContent object");
        UnityR1ImGuiHooks.Configure(null, null);
    }

    public static int Main()
    {
        TestUiToolkit();
        TestNGuI();
        TestTextMesh();
        TestFactory();
        TestImGuiResolver();
        Console.WriteLine("UNITY_R1_SURFACE_ASSERTIONS_PASSED=" + assertions);
        return 0;
    }
}
