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
            public string Language;
            public string Translated;
            public bool Found;
            public int Attempts;
        }

        private sealed class Retry
        {
            public IUnityTextSurface Surface;
            public string Key;
            public string Source;
            public string Language;
            public int Attempts;
            public int NextFrame;
        }

        private const int MaxPerPump = 32;
        private const int MaxPendingRequests = 64;
        private const int MaxRetriesPerPump = 8;
        private const int MaxRetryEntries = 128;
        private const int MaxRetryAttempts = 20;
        private const int RetryDelayFrames = 120;
        private const int MaxRetryDelayFrames = 1800;
        private readonly IPreparedTranslationStore store;
        private readonly Func<string, string, bool> validate;
        private readonly object gate = new object();
        private readonly HashSet<string> pendingKeys = new HashSet<string>(StringComparer.Ordinal);
        private readonly Queue<Pending> completed = new Queue<Pending>();
        // Main-thread-only retry state. Cache misses are retried with bounded backoff
        // while the game still displays the exact same source string.
        private readonly Dictionary<string, Retry> retryAfterFrame = new Dictionary<string, Retry>(StringComparer.Ordinal);
        private int frame;

        public PreparedTextPresenter(IPreparedTranslationStore preparedStore,
            Func<string, string, bool> translationValidator)
        {
            if (preparedStore == null || translationValidator == null)
                throw new ArgumentNullException();
            store = preparedStore;
            validate = translationValidator;
        }

        private static bool IsCurrent(IUnityTextSurface surface, string source)
        {
            try
            {
                return surface != null && surface.IsAlive && !surface.IsEditable &&
                    surface.CurrentText == source;
            }
            catch { return false; }
        }

        private void ScheduleRetry(IUnityTextSurface surface, string key, string language,
            string source, int attempts)
        {
            if (attempts > MaxRetryAttempts || !IsCurrent(surface, source))
            {
                retryAfterFrame.Remove(key);
                return;
            }
            if (!retryAfterFrame.ContainsKey(key) && retryAfterFrame.Count >= MaxRetryEntries)
                return;

            int shift = Math.Min(Math.Max(attempts - 1, 0), 4);
            int delay = Math.Min(RetryDelayFrames << shift, MaxRetryDelayFrames);
            retryAfterFrame[key] = new Retry
            {
                Surface = surface,
                Key = key,
                Source = source,
                Language = language,
                Attempts = attempts,
                NextFrame = frame + delay
            };
        }

        private bool QueueRequest(IUnityTextSurface surface, string key, string sourceLanguage,
            string sourceText, int attempts)
        {
            bool queueFull;
            lock (gate)
            {
                if (pendingKeys.Contains(key))
                    return false;
                queueFull = pendingKeys.Count >= MaxPendingRequests;
                if (!queueFull)
                    pendingKeys.Add(key);
            }
            if (queueFull)
            {
                ScheduleRetry(surface, key, sourceLanguage, sourceText, attempts + 1);
                return false;
            }

            bool queued = ThreadPool.QueueUserWorkItem(delegate(object state)
            {
                Pending result = new Pending
                {
                    Surface = surface,
                    Key = key,
                    Source = sourceText,
                    Language = sourceLanguage,
                    Attempts = attempts
                };
                try
                {
                    result.Found = store.TryGetPrepared(sourceLanguage, sourceText, out result.Translated);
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
                ScheduleRetry(surface, key, sourceLanguage, sourceText, attempts + 1);
                return false;
            }
            return true;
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
            if (retryAfterFrame.ContainsKey(key))
                return false;
            return QueueRequest(surface, key, sourceLanguage, sourceText, 0);
        }

        private void ProcessDueRetries()
        {
            if (retryAfterFrame.Count == 0)
                return;

            List<Retry> due = new List<Retry>();
            foreach (Retry retry in retryAfterFrame.Values)
            {
                if (frame >= retry.NextFrame)
                {
                    due.Add(retry);
                    if (due.Count >= MaxRetriesPerPump)
                        break;
                }
            }

            foreach (Retry retry in due)
            {
                retryAfterFrame.Remove(retry.Key);
                if (!IsCurrent(retry.Surface, retry.Source))
                    continue;
                QueueRequest(retry.Surface, retry.Key, retry.Language, retry.Source, retry.Attempts);
            }
        }

        // Call from Unity Update. Every Unity API call happens on the main thread.
        public void Pump()
        {
            frame++;
            ProcessDueRetries();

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
                    if (!item.Found)
                    {
                        ScheduleRetry(surface, item.Key, item.Language, item.Source, item.Attempts + 1);
                        continue;
                    }

                    retryAfterFrame.Remove(item.Key);
                    if (surface == null || !surface.IsAlive || surface.IsEditable ||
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
