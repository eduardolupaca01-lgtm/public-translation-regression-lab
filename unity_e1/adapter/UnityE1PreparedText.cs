// Unity E1 presentation contract. Cache lookups are asynchronous;
// Unity object access and text assignment remain on the main thread.
using System;
using System.Collections.Generic;
using System.Threading;

namespace Servidor.UnityE1
{
    public interface IPreparedTranslationStore
    {
        bool TryGetPrepared(string sourceLanguage, string sourceText, out string translatedText);
    }

    public interface IUnityTextSurface
    {
        string CacheKey { get; }
        string CurrentText { get; }
        bool IsAlive { get; }
        bool IsEditable { get; }
        bool TrySetText(string value);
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

        private const int MaxPerPump = 32;
        private const int MaxPendingRequests = 64;
        private readonly IPreparedTranslationStore store;
        private readonly Func<string, string, bool> validate;
        private readonly object gate = new object();
        private readonly HashSet<string> pendingKeys = new HashSet<string>(StringComparer.Ordinal);
        private readonly Dictionary<string, int> retryAfterFrame = new Dictionary<string, int>(StringComparer.Ordinal);
        private readonly Queue<Pending> completed = new Queue<Pending>();
        private int frame;
        private const int MaxPending = 256;
        private const int MaxPerPump = 32;

        public PreparedTextPresenter(IPreparedTranslationStore preparedStore,
            Func<string, string, bool> translationValidator)
        {
            if (preparedStore == null || translationValidator == null)
                throw new ArgumentNullException();
            store = preparedStore;
            validate = translationValidator;
        }

        // Called on Unity's main thread. Only the captured immutable key/text
        // crosses to the worker; no Unity API is called from that worker.
        public bool Request(IUnityTextSurface surface, string sourceLanguage, string sourceText)
        {
            string cacheKey;
            try
            {
                if (surface == null || !surface.IsAlive || surface.IsEditable ||
                    (sourceLanguage != "en" && sourceLanguage != "ja") ||
                    String.IsNullOrEmpty(sourceText) || surface.CurrentText != sourceText)
                    return false;
                cacheKey = surface.CacheKey;
                if (String.IsNullOrEmpty(cacheKey)) return false;
            }
            catch { return false; }

            string key = cacheKey + "\0" + sourceLanguage + "\0" + sourceText;
            lock (gate)
            {
                if (pendingKeys.Count >= MaxPending || !pendingKeys.Add(key)) return false;
            }

            bool queued = ThreadPool.QueueUserWorkItem(delegate(object state)
            {
                Pending result = new Pending();
                result.Surface = surface;
                result.Key = key;
                result.Source = sourceText;
                try
                {
                    result.Found = store.TryGetPrepared(cacheKey, "runtime-text",
                        sourceLanguage, sourceText, out result.Translated);
                }
                catch
                {
                    result.Found = false;
                    result.Translated = null;
                }
                lock (gate) completed.Enqueue(result);
            });
            if (!queued)
            {
                lock (gate) pendingKeys.Remove(key);
                return false;
            }
            return true;
        }

        // Call from Unity Update. Every Unity API call happens on the main thread.
        public void Pump()
        {
            int processed = 0;
            while (processed < MaxPerPump)
            {
                Pending item;
                lock (gate)
                {
                    if (completed.Count == 0) return;
                    item = completed.Dequeue();
                    pendingKeys.Remove(item.Key);
                    processed++;
                }

                try
                {
                    IUnityTextSurface surface = item.Surface;
                    if (!item.Found || surface == null || !surface.IsAlive || surface.IsEditable ||
                        surface.CurrentText != item.Source || !validate(item.Source, item.Translated))
                        continue;

                    if (!surface.IsAlive || surface.IsEditable || surface.CurrentText != item.Source)
                        continue;
                    // Surface adapters must restore the original internally if the
                    // new text does not fit. Never roll back over a later game update.
                    if (!surface.TrySetText(item.Translated))
                        continue;
                    if (!surface.IsAlive || surface.IsEditable || surface.CurrentText != item.Translated)
                        continue;
                }
                catch
                {
                    // Any destroyed object, reflection failure or layout error keeps original UI text.
                }
            }
        }
    }

}
