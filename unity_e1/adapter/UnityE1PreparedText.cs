// Unity E1 presentation contract. Framework-specific adapters implement these
// interfaces for uGUI, TextMeshPro, UI Toolkit, TextMesh, NGUI and IMGUI.
// This layer can only read prepared results; it has no translation/inference API.
using System;

namespace Servidor.UnityE1
{
    public interface IPreparedTranslationStore
    {
        bool TryGetPrepared(string lineId, string context, string sourceLanguage,
            string sourceText, out string translatedText);
    }

    public interface IUnityTextSurface
    {
        string CurrentText { get; }
        bool IsAlive { get; }
        bool IsEditable { get; }
        object CaptureLayout();
        bool TrySetText(string value);
        void Restore(object snapshot);
    }

    public sealed class PreparedTextPresenter
    {
        private readonly IPreparedTranslationStore store;
        private readonly Func<string, string, bool> validate;

        public PreparedTextPresenter(IPreparedTranslationStore preparedStore,
            Func<string, string, bool> translationValidator)
        {
            if (preparedStore == null || translationValidator == null)
                throw new ArgumentNullException();
            store = preparedStore;
            validate = translationValidator;
        }

        // Returns false on a cache miss. It never asks the worker to translate.
        public bool TryPresent(IUnityTextSurface surface, string lineId,
            string context, string sourceLanguage, string sourceText)
        {
            if (surface == null || !surface.IsAlive || surface.IsEditable ||
                String.IsNullOrEmpty(lineId) || String.IsNullOrEmpty(context) ||
                String.IsNullOrEmpty(sourceText) || surface.CurrentText != sourceText)
                return false;

            string translated;
            if (!store.TryGetPrepared(lineId, context, sourceLanguage,
                sourceText, out translated))
                return false;
            if (!validate(sourceText, translated)) return false;

            object snapshot = surface.CaptureLayout();
            if (!surface.IsAlive || surface.IsEditable || surface.CurrentText != sourceText)
                return false;
            if (surface.TrySetText(translated) && surface.CurrentText == translated)
                return true;
            if (surface.IsAlive && !surface.IsEditable)
                surface.Restore(snapshot);
            return false;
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
