// Legacy UnityEngine.TextMesh adapter. It never changes font or transform geometry.
using System;
using System.Reflection;
using HarmonyLib;

namespace Servidor.UnityE1
{
    public sealed class UnityE1TextMeshSurface : IUnityTextSurface
    {
        private readonly object component;
        private readonly Type componentType;

        public UnityE1TextMeshSurface(object value)
        {
            component = value;
            componentType = value == null ? null : value.GetType();
        }

        private static object Member(object target, string name)
        {
            if (target == null) return null;
            try
            {
                Type type = target.GetType();
                PropertyInfo property = type.GetProperty(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (property != null) return property.GetValue(target, null);
                FieldInfo field = type.GetField(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                return field == null ? null : field.GetValue(target);
            }
            catch { return null; }
        }

        private bool SetText(string value)
        {
            try
            {
                PropertyInfo property = componentType.GetProperty("text", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (property != null && property.CanWrite)
                {
                    property.SetValue(component, value, null);
                    return true;
                }
                FieldInfo field = componentType.GetField("text", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (field == null || field.IsInitOnly) return false;
                field.SetValue(component, value);
                return true;
            }
            catch { return false; }
        }

        private object Renderer()
        {
            Type rendererType = AccessTools.TypeByName("UnityEngine.Renderer");
            if (rendererType == null || component == null) return null;
            try
            {
                MethodInfo method = componentType.GetMethod("GetComponent", new Type[] { typeof(Type) });
                return method == null ? null : method.Invoke(component, new object[] { rendererType });
            }
            catch { return null; }
        }

        private static float Number(object value, string member)
        {
            object item = Member(value, member);
            if (item == null) return Single.NaN;
            try { return Convert.ToSingle(item); }
            catch { return Single.NaN; }
        }

        private static bool Finite(float value)
        {
            return !Single.IsNaN(value) && !Single.IsInfinity(value);
        }

        private bool TryBounds(out float width, out float height)
        {
            width = height = Single.NaN;
            object renderer = Renderer();
            object bounds = Member(renderer, "bounds");
            object size = Member(bounds, "size");
            width = Number(size, "x");
            height = Number(size, "y");
            return Finite(width) && Finite(height) && width > 0 && height > 0;
        }

        public string CacheKey
        {
            get
            {
                if (component == null) return null;
                try
                {
                    MethodInfo method = componentType.GetMethod("GetInstanceID", Type.EmptyTypes);
                    return method == null ? "textmesh:" + component.GetHashCode().ToString() : "textmesh:" + method.Invoke(component, null).ToString();
                }
                catch { return null; }
            }
        }

        public string CurrentText { get { return Member(component, "text") as string; } }

        public bool IsAlive
        {
            get
            {
                if (component == null) return false;
                object gameObject = Member(component, "gameObject");
                object active = Member(gameObject, "activeInHierarchy");
                if (active == null) return false;
                try { return Convert.ToBoolean(active); }
                catch { return false; }
            }
        }

        public bool IsEditable { get { return false; } }

        public bool TrySetText(string value)
        {
            if (!IsAlive || String.IsNullOrEmpty(value) || Member(component, "font") == null) return false;
            string original = CurrentText;
            float originalWidth, originalHeight;
            if (original == null || !TryBounds(out originalWidth, out originalHeight)) return false;
            if (!SetText(value)) return false;

            float translatedWidth, translatedHeight;
            if (TryBounds(out translatedWidth, out translatedHeight) &&
                translatedWidth <= originalWidth + 0.01f && translatedHeight <= originalHeight + 0.01f)
                return true;

            SetText(original);
            return false;
        }
    }
}
