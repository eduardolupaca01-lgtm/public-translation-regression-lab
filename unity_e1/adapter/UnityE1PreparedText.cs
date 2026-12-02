// Unity E1 presentation contract. Cache lookups are asynchronous;
// Unity object access and text assignment remain on the main thread.
using System;
using System.Collections.Generic;
using System.Threading;

namespace Servidor.UnityE1
{
    public interface IPreparedTranslationStore
    {
        bool TryGetPrepared(string lineId, string context, string sourceLanguage,
            string sourceText, out string translatedText);
    }

    public interface IUnityTextSurface
    {
        string CacheKey { get; }
        string CurrentText { get; }
        bool IsAlive { get; }
        bool IsEditable { get; }
        object CaptureLayout();
        bool TrySetText(string value);
        void Restore(object snapshot);
    }

    public sealed class PreparedTextPresenter
    {
        private sealed class Pending
        {
            public IUnityTextSurface Surface;
            public string Key;
            public string Source;
            public string Translated;
            public bool Found;
        }

        private readonly IPreparedTranslationStore store;
        private readonly Func<string, string, bool> validate;
        private readonly object gate = new object();
        private readonly HashSet<string> pendingKeys = new HashSet<string>(StringComparer.Ordinal);
        private readonly Queue<Pending> completed = new Queue<Pending>();

        public PreparedTextPresenter(IPreparedTranslationStore preparedStore,
            Func<string, string, bool> translationValidator)
        {
            if (preparedStore == null || translationValidator == null)
                throw new ArgumentNullException();
            store = preparedStore;
            validate = translationValidator;
        }

        // Schedules a read-only cache lookup. It cannot submit translation work.
        public bool Request(IUnityTextSurface surface, string sourceLanguage, string sourceText)
        {
            if (surface == null || !surface.IsAlive || surface.IsEditable ||
                String.IsNullOrEmpty(surface.CacheKey) ||
                (sourceLanguage != "en" && sourceLanguage != "ja") ||
                String.IsNullOrEmpty(sourceText) || surface.CurrentText != sourceText)
                return false;

            string key = surface.CacheKey + "\0" + sourceLanguage + "\0" + sourceText;
            lock (gate)
            {
                if (!pendingKeys.Add(key)) return false;
            }

            ThreadPool.QueueUserWorkItem(delegate(object state)
            {
                Pending result = new Pending();
                result.Surface = surface;
                result.Key = key;
                result.Source = sourceText;
                try
                {
                    result.Found = store.TryGetPrepared(surface.CacheKey, "runtime-text",
                        sourceLanguage, sourceText, out result.Translated);
                }
                catch
                {
                    result.Found = false;
                    result.Translated = null;
                }
                lock (gate) completed.Enqueue(result);
            });
            return true;
        }

        // Call from Unity Update. No Unity API is accessed by the worker callback.
        public void Pump()
        {
            while (true)
            {
                Pending item;
                lock (gate)
                {
                    if (completed.Count == 0) return;
                    item = completed.Dequeue();
                    pendingKeys.Remove(item.Key);
                }

                IUnityTextSurface surface = item.Surface;
                if (!item.Found || surface == null || !surface.IsAlive || surface.IsEditable ||
                    surface.CurrentText != item.Source || !validate(item.Source, item.Translated))
                    continue;

                object snapshot = surface.CaptureLayout();
                if (!surface.IsAlive || surface.IsEditable || surface.CurrentText != item.Source)
                    continue;
                if (!surface.TrySetText(item.Translated) || surface.CurrentText != item.Translated)
                {
                    if (surface.IsAlive && !surface.IsEditable)
                        surface.Restore(snapshot);
                }
            }
        }
    }

    public abstract class UnityFrameworkAdapter
    {
        protected readonly PreparedTextPresenter Presenter;
        protected UnityFrameworkAdapter(PreparedTextPresenter presenter)
        {
            if (presenter == null) throw new ArgumentNullException("presenter");
            Presenter = presenter;
        }
        public abstract string FrameworkId { get; }
    }

    public sealed class UguiAdapter : UnityFrameworkAdapter
    {
        public UguiAdapter(PreparedTextPresenter p) : base(p) { }
        public override string FrameworkId { get { return "ugui"; } }
    }
    public sealed class TextMeshProAdapter : UnityFrameworkAdapter
    {
        public TextMeshProAdapter(PreparedTextPresenter p) : base(p) { }
        public override string FrameworkId { get { return "textmeshpro"; } }
    }
    public sealed class UiToolkitAdapter : UnityFrameworkAdapter
    {
        public UiToolkitAdapter(PreparedTextPresenter p) : base(p) { }
        public override string FrameworkId { get { return "ui-toolkit"; } }
    }
    public sealed class TextMeshAdapter : UnityFrameworkAdapter
    {
        public TextMeshAdapter(PreparedTextPresenter p) : base(p) { }
        public override string FrameworkId { get { return "textmesh"; } }
    }
    public sealed class NguiAdapter : UnityFrameworkAdapter
    {
        public NguiAdapter(PreparedTextPresenter p) : base(p) { }
        public override string FrameworkId { get { return "ngui"; } }
    }
    public sealed class ImguiAdapter : UnityFrameworkAdapter
    {
        public ImguiAdapter(PreparedTextPresenter p) : base(p) { }
        public override string FrameworkId { get { return "imgui"; } }
    }
}
