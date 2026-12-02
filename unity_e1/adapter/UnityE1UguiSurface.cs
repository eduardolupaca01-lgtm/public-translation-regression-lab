// Safe uGUI display-only surface. Never touches InputField text or game logic.
using System;
using UnityEngine;
using UnityEngine.UI;

namespace Servidor.UnityE1
{
    public sealed class UnityE1UguiSurface : IUnityTextSurface
    {
        private readonly Text text;
        private sealed class Snapshot
        {
            public string Text;
            public int FontSize;
            public bool BestFit;
            public HorizontalWrapMode Horizontal;
            public VerticalWrapMode Vertical;
        }

        public UnityE1UguiSurface(Text component) { text = component; }
        public string CacheKey { get { return text == null ? "destroyed" : text.GetInstanceID().ToString(); } }
        public string CurrentText { get { return text == null ? null : text.text; } }
        public bool IsAlive { get { return text != null && text.gameObject.activeInHierarchy; } }
        public bool IsEditable
        {
            get { return text == null || text.GetComponentInParent<InputField>() != null; }
        }

        public object CaptureLayout()
        {
            if (text == null) return null;
            Snapshot s = new Snapshot();
            s.Text = text.text;
            s.FontSize = text.fontSize;
            s.BestFit = text.resizeTextForBestFit;
            s.Horizontal = text.horizontalOverflow;
            s.Vertical = text.verticalOverflow;
            return s;
        }

        public bool TrySetText(string value)
        {
            if (!IsAlive || IsEditable || String.IsNullOrEmpty(value) || text.font == null)
                return false;
            Rect rect = text.rectTransform.rect;
            if (rect.width <= 0 || rect.height <= 0) return false;

            int original = text.fontSize;
            int minimum = Math.Min(original, 12);
            TextGenerator generator = new TextGenerator();
            TextGenerationSettings settings = text.GetGenerationSettings(rect.size);
            settings.resizeTextForBestFit = false;
            settings.horizontalOverflow = HorizontalWrapMode.Wrap;
            settings.verticalOverflow = VerticalWrapMode.Overflow;

            int selected = 0;
            for (int size = original; size >= minimum; size--)
            {
                settings.fontSize = size;
                float width = generator.GetPreferredWidth(value, settings) / text.pixelsPerUnit;
                float height = generator.GetPreferredHeight(value, settings) / text.pixelsPerUnit;
                if (width <= rect.width + 0.1f && height <= rect.height + 0.1f)
                {
                    selected = size;
                    break;
                }
            }
            if (selected == 0) return false;

            // Mutate only after the whole translation fits; otherwise keep the original UI untouched.
            text.fontSize = selected;
            text.resizeTextForBestFit = false;
            text.horizontalOverflow = HorizontalWrapMode.Wrap;
            text.verticalOverflow = VerticalWrapMode.Overflow;
            text.text = value;
            return true;
        }

        public void Restore(object snapshot)
        {
            Snapshot s = snapshot as Snapshot;
            if (s == null || text == null || IsEditable) return;
            text.fontSize = s.FontSize;
            text.resizeTextForBestFit = s.BestFit;
            text.horizontalOverflow = s.Horizontal;
            text.verticalOverflow = s.Vertical;
            text.text = s.Text;
        }
    }
}
