// NGUI UILabel adapter. Uses its own printed-size measurement and excludes UIInput.
using System;
using System.Reflection;
using HarmonyLib;

namespace Servidor.UnityE1
{
    public sealed class UnityE1NGuISurface : IUnityTextSurface
    {
        private readonly object label;
        private readonly Type labelType;

        public UnityE1NGuISurface(object value)
        {
            label = value;
            labelType = value == null ? null : value.GetType();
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

        private static bool SetMember(object target, string name, object value)
        {
            if (target == null) return false;
            try
            {
                Type type = target.GetType();
                PropertyInfo property = type.GetProperty(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (property != null && property.CanWrite)
                {
                    object converted = value;
                    if (value != null && property.PropertyType != value.GetType())
                        converted = Convert.ChangeType(value, property.PropertyType);
                    property.SetValue(target, converted, null);
                    return true;
                }
                FieldInfo field = type.GetField(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (field == null || field.IsInitOnly) return false;
                object fieldValue = value;
                if (value != null && field.FieldType != value.GetType())
                    fieldValue = Convert.ChangeType(value, field.FieldType);
                field.SetValue(target, fieldValue);
                return true;
            }
            catch { return false; }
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

        public string CacheKey
        {
            get
            {
                if (label == null) return null;
                try
                {
                    MethodInfo method = labelType.GetMethod("GetInstanceID", Type.EmptyTypes);
                    return method == null ? "ngui:" + label.GetHashCode().ToString() : "ngui:" + method.Invoke(label, null).ToString();
                }
                catch { return null; }
            }
        }

        public string CurrentText { get { return Member(label, "text") as string; } }

        public bool IsAlive
        {
            get
            {
                if (label == null) return false;
                object gameObject = Member(label, "gameObject");
                if (gameObject == null) return false;
                object active = Member(gameObject, "activeInHierarchy");
                if (active == null) return false;
                try { return Convert.ToBoolean(active); }
                catch { return false; }
            }
        }

        public bool IsEditable
        {
            get
            {
                if (label == null) return true;
                Type inputType = AccessTools.TypeByName("UIInput");
                if (inputType == null) inputType = AccessTools.TypeByName("NGUI.UIInput");
                // If NGUI's input component cannot be inspected, fail closed.
                if (inputType == null) return true;
                try
                {
                    MethodInfo method = labelType.GetMethod("GetComponentInParent", new Type[] { typeof(Type) });
                    if (method != null)
                        return method.Invoke(label, new object[] { inputType }) != null;
                }
                catch { return true; }
                object transform = Member(label, "transform");
                for (int depth = 0; depth < 128 && transform != null; depth++)
                {
                    object gameObject = Member(transform, "gameObject");
                    if (gameObject == null) return true;
                    try
                    {
                        MethodInfo getComponent = gameObject.GetType().GetMethod("GetComponent", new Type[] { typeof(Type) });
                        if (getComponent == null) return true;
                        if (getComponent.Invoke(gameObject, new object[] { inputType }) != null) return true;
                    }
                    catch { return true; }
                    transform = Member(transform, "parent");
                }
                return false;
            }
        }

        public bool TrySetText(string value)
        {
            if (!IsAlive || IsEditable || String.IsNullOrEmpty(value)) return false;
            if (Member(label, "font") == null && Member(label, "trueTypeFont") == null) return false;
            object originalText = Member(label, "text");
            object originalWidth = Member(label, "width");
            object originalHeight = Member(label, "height");
            float width = Number(label, "width");
            float height = Number(label, "height");
            if (originalText == null || originalWidth == null || originalHeight == null ||
                !Finite(width) || !Finite(height) || width <= 0 || height <= 0)
                return false;

            if (!SetMember(label, "text", value)) return false;
            object printed = Member(label, "printedSize");
            float printedWidth = Number(printed, "x");
            float printedHeight = Number(printed, "y");
            float afterWidth = Number(label, "width");
            float afterHeight = Number(label, "height");
            bool fits = Finite(printedWidth) && Finite(printedHeight) &&
                Finite(afterWidth) && Finite(afterHeight) &&
                Math.Abs(afterWidth - width) <= 0.1f && Math.Abs(afterHeight - height) <= 0.1f &&
                printedWidth <= width + 0.1f && printedHeight <= height + 0.1f;
            if (fits) return true;

            SetMember(label, "text", originalText);
            SetMember(label, "width", originalWidth);
            SetMember(label, "height", originalHeight);
            return false;
        }
    }
}
