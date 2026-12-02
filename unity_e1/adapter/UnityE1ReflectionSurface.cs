// Reflection-based UI surface avoids compile-time dependencies on individual
// Unity UI packages. Only components exposing preferred dimensions are modified.
using System;
using System.Reflection;
using HarmonyLib;

namespace Servidor.UnityE1
{
    public sealed class UnityE1ReflectionSurface : IUnityTextSurface
    {
        private readonly object component;
        private readonly Type componentType;
        private sealed class Snapshot
        {
            public string Text;
            public object FontSize;
        }

        public UnityE1ReflectionSurface(object value)
        {
            component = value;
            componentType = value == null ? null : value.GetType();
        }

        private PropertyInfo Property(string name)
        {
            try
            {
                return componentType == null ? null : componentType.GetProperty(name,
                    BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
            }
            catch { return null; }
        }

        private object Get(string name)
        {
            try
            {
                PropertyInfo p = Property(name);
                return p == null ? null : p.GetValue(component, null);
            }
            catch { return null; }
        }

        private bool Set(string name, object value)
        {
            try
            {
                PropertyInfo p = Property(name);
                if (p == null || !p.CanWrite) return false;
                object converted = value;
                if (value != null && p.PropertyType != value.GetType())
                    converted = Convert.ChangeType(value, p.PropertyType);
                p.SetValue(component, converted, null);
                return true;
            }
            catch { return false; }
        }

        public string CacheKey
        {
            get
            {
                if (component == null) return null;
                try
                {
                    MethodInfo id = componentType.GetMethod("GetInstanceID", Type.EmptyTypes);
                    return id == null ? component.GetHashCode().ToString() : id.Invoke(component, null).ToString();
                }
                catch { return null; }
            }
        }

        public string CurrentText { get { return Get("text") as string; } }

        public bool IsAlive
        {
            get
            {
                if (component == null || componentType == null) return false;
                try
                {
                    object gameObject = Get("gameObject");
                    if (gameObject == null) return false;
                    PropertyInfo active = gameObject.GetType().GetProperty("activeInHierarchy");
                    return active == null || Convert.ToBoolean(active.GetValue(gameObject, null));
                }
                catch { return false; }
            }
        }

        private bool HasComponentInParents(Type targetType)
        {
            object transform = Get("transform");
            for (int depth = 0; depth < 128 && transform != null; depth++)
            {
                try
                {
                    PropertyInfo gameObjectProperty = transform.GetType().GetProperty("gameObject");
                    object gameObject = gameObjectProperty == null ? null : gameObjectProperty.GetValue(transform, null);
                    if (gameObject == null) return true;
                    MethodInfo getComponent = gameObject.GetType().GetMethod("GetComponent", new Type[] { typeof(Type) });
                    if (getComponent == null) return true;
                    if (getComponent.Invoke(gameObject, new object[] { targetType }) != null)
                        return true;
                    PropertyInfo parentProperty = transform.GetType().GetProperty("parent");
                    transform = parentProperty == null ? null : parentProperty.GetValue(transform, null);
                }
                catch { return true; }
            }
            return false;
        }

        public bool IsEditable
        {
            get
            {
                if (component == null) return true;
                string[] inputTypes = { "UnityEngine.UI.InputField", "TMPro.TMP_InputField" };
                MethodInfo getParent = null;
                try { getParent = componentType.GetMethod("GetComponentInParent", new Type[] { typeof(Type) }); }
                catch { }
                bool inspectedAnyType = false;
                foreach (string name in inputTypes)
                {
                    Type inputType = AccessTools.TypeByName(name);
                    if (inputType == null) continue;
                    inspectedAnyType = true;
                    try
                    {
                        if (getParent != null)
                        {
                            if (getParent.Invoke(component, new object[] { inputType }) != null)
                                return true;
                        }
                        else if (HasComponentInParents(inputType))
                            return true;
                    }
                    catch { return true; }
                }
                // If no input-field type can be resolved, fail closed rather than
                // accidentally translating editable user input.
                return !inspectedAnyType;
            }
        }

        public object CaptureLayout()
        {
            Snapshot snapshot = new Snapshot();
            snapshot.Text = CurrentText;
            snapshot.FontSize = Get("fontSize");
            return snapshot;
        }

        private static float Number(object value)
        {
            if (value == null) return Single.NaN;
            try { return Convert.ToSingle(value); }
            catch { return Single.NaN; }
        }

        private static bool IsFinite(float value)
        {
            return !Single.IsNaN(value) && !Single.IsInfinity(value);
        }

        public bool TrySetText(string value)
        {
            if (!IsAlive || IsEditable || String.IsNullOrEmpty(value) ||
                Property("preferredWidth") == null || Property("preferredHeight") == null ||
                Property("rectTransform") == null || Property("fontSize") == null)
                return false;

            object rectTransform = Get("rectTransform");
            if (rectTransform == null) return false;
            PropertyInfo rectProperty = rectTransform.GetType().GetProperty("rect");
            if (rectProperty == null) return false;
            object rect = rectProperty.GetValue(rectTransform, null);
            if (rect == null) return false;
            PropertyInfo widthProperty = rect.GetType().GetProperty("width");
            PropertyInfo heightProperty = rect.GetType().GetProperty("height");
            if (widthProperty == null || heightProperty == null) return false;
            float width = Number(widthProperty.GetValue(rect, null));
            float height = Number(heightProperty.GetValue(rect, null));
            if (!IsFinite(width) || !IsFinite(height) || width <= 0 || height <= 0) return false;

            object originalFont = Get("fontSize");
            float originalSize = Number(originalFont);
            if (!IsFinite(originalSize) || originalSize <= 0) return false;
            string originalText = CurrentText;
            if (originalText == null) return false;

            if (!Set("text", value)) return false;
            float preferredWidth = Number(Get("preferredWidth"));
            float preferredHeight = Number(Get("preferredHeight"));
            if (!IsFinite(preferredWidth) || !IsFinite(preferredHeight))
            {
                Set("text", originalText);
                if (originalFont != null) Set("fontSize", originalFont);
                return false;
            }
            if (preferredWidth <= width + 0.1f && preferredHeight <= height + 0.1f)
                return true;

            float scaleX = preferredWidth <= 0 ? 1f : width / preferredWidth;
            float scaleY = preferredHeight <= 0 ? 1f : height / preferredHeight;
            float selectedSize = originalSize * Math.Min(scaleX, scaleY);
            float minimum = Math.Min(originalSize, 12f);
            if (selectedSize < minimum) selectedSize = minimum;
            if (selectedSize >= originalSize) selectedSize = originalSize - 1f;

            if (IsFinite(selectedSize) && selectedSize > 0 && Set("fontSize", selectedSize))
            {
                preferredWidth = Number(Get("preferredWidth"));
                preferredHeight = Number(Get("preferredHeight"));
                if (IsFinite(preferredWidth) && IsFinite(preferredHeight) &&
                    preferredWidth <= width + 0.1f && preferredHeight <= height + 0.1f)
                    return true;
            }

            Set("text", originalText);
            if (originalFont != null) Set("fontSize", originalFont);
            return false;
        }

        public void Restore(object value)
        {
            Snapshot snapshot = value as Snapshot;
            if (snapshot == null || !IsAlive || IsEditable) return;
            Set("text", snapshot.Text);
            if (snapshot.FontSize != null) Set("fontSize", snapshot.FontSize);
        }
    }
}
