// Bounded async resolver for IMGUI's immediate-mode string arguments.
using System;
using System.Collections.Generic;
using System.Threading;

namespace Servidor.UnityE1
{
    public sealed class UnityE1ValueResolver
    {
        private sealed class Retry
        {
            public int Attempts;
            public int NextFrame;
        }

        private const int MaxPending = 64;
        private const int MaxCacheEntries = 1024;
        private const int MaxRetryEntries = 512;
        private const int MaxSuppressedEntries = 512;
        private const int MaxRetryAttempts = 20;
        private const int RetryDelayFrames = 120;
        private const int MaxRetryDelayFrames = 1800;

        private readonly IPreparedTranslationStore store;
        private readonly Func<string, string, bool> validate;
        private readonly object gate = new object();
        private readonly HashSet<string> pending = new HashSet<string>(StringComparer.Ordinal);
        private readonly Dictionary<string, string> ready = new Dictionary<string, string>(StringComparer.Ordinal);
        private readonly Queue<string> readyOrder = new Queue<string>();
        private readonly Dictionary<string, Retry> retries = new Dictionary<string, Retry>(StringComparer.Ordinal);
        private readonly HashSet<string> suppressed = new HashSet<string>(StringComparer.Ordinal);
        private readonly Queue<string> suppressedOrder = new Queue<string>();
        private int frame;

        public UnityE1ValueResolver(IPreparedTranslationStore preparedStore,
            Func<string, string, bool> translationValidator)
        {
            if (preparedStore == null || translationValidator == null)
                throw new ArgumentNullException();
            store = preparedStore;
            validate = translationValidator;
        }

        public void Pump()
        {
            lock (gate) frame++;
        }

        private static int Delay(int attempts)
        {
            int shift = Math.Min(Math.Max(attempts - 1, 0), 4);
            return Math.Min(RetryDelayFrames << shift, MaxRetryDelayFrames);
        }

        private void Suppress(string key)
        {
            if (!suppressed.Add(key)) return;
            suppressedOrder.Enqueue(key);
            while (suppressed.Count > MaxSuppressedEntries && suppressedOrder.Count > 0)
                suppressed.Remove(suppressedOrder.Dequeue());
        }

        private void ScheduleRetry(string key, int attempts)
        {
            if (attempts > MaxRetryAttempts || (!retries.ContainsKey(key) && retries.Count >= MaxRetryEntries))
            {
                Suppress(key);
                return;
            }
            retries[key] = new Retry { Attempts = attempts, NextFrame = frame + Delay(attempts) };
        }

        public bool TryResolve(string language, string source, out string translated)
        {
            translated = null;
            if ((language != "en" && language != "ja") || String.IsNullOrEmpty(source) ||
                source.Length > 100000 || source.IndexOf('\0') >= 0)
                return false;

            string key = language + "\0" + source;
            int previousAttempts = 0;
            lock (gate)
            {
                if (ready.TryGetValue(key, out translated))
                    return true;
                if (suppressed.Contains(key) || pending.Contains(key) || pending.Count >= MaxPending)
                    return false;
                Retry retry;
                if (retries.TryGetValue(key, out retry))
                {
                    if (frame < retry.NextFrame) return false;
                    previousAttempts = retry.Attempts;
                    retries.Remove(key);
                }
                if (previousAttempts >= MaxRetryAttempts) return false;
                pending.Add(key);
            }

            int nextAttempt = previousAttempts + 1;
            bool queued = ThreadPool.QueueUserWorkItem(delegate(object state)
            {
                string result = null;
                bool found = false;
                try { found = store.TryGetPrepared(language, source, out result); }
                catch { found = false; result = null; }

                lock (gate)
                {
                    pending.Remove(key);
                    if (found && validate(source, result))
                    {
                        ready[key] = result;
                        readyOrder.Enqueue(key);
                        retries.Remove(key);
                        suppressed.Remove(key);
                        while (ready.Count > MaxCacheEntries && readyOrder.Count > 0)
                        {
                            string oldest = readyOrder.Dequeue();
                            if (!String.Equals(oldest, key, StringComparison.Ordinal))
                                ready.Remove(oldest);
                        }
                    }
                    else
                        ScheduleRetry(key, nextAttempt);
                }
            });

            if (!queued)
            {
                lock (gate)
                {
                    pending.Remove(key);
                    ScheduleRetry(key, nextAttempt);
                }
            }
            return false;
        }
    }
}
