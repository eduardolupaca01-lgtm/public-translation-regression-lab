// Reflection-only UI Toolkit adapter. It never modifies TextField/TextInputBaseField.
using System;
using System.Reflection;

namespace Servidor.UnityE1
{
    public sealed class UnityE1UiToolkitSurface : IUnityTextSurface
    {
        private readonly object element;
        private readonly Type elementType;

        public UnityE1UiToolkitSurface(object value)
        {
            element = value;
            elementType = value == null ? null : value.GetType();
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

        private static float Number(object target, string name)
        {
            object value = Member(target, name);
            if (value == null) return Single.NaN;
            try { return Convert.ToSingle(value); }
            catch { return Single.NaN; }
        }

        private static bool Finite(float value)
        {
            return !Single.IsNaN(value) && !Single.IsInfinity(value);
        }

        public string CacheKey
        {
            get { return element == null ? null : "uitk:" + element.GetHashCode().ToString(); }
        }

        public string CurrentText
        {
            get { return Member(element, "text") as string; }
        }

        public bool IsAlive
        {
            get
            {
                if (element == null || elementType == null) return false;
                object panel = Member(element, "panel");
                if (panel == null) return false;
                object visible = Member(element, "visible");
                if (visible != null)
                {
                    try { if (!Convert.ToBoolean(visible)) return false; }
                    catch { return false; }
                }
                return true;
            }
        }

        private static bool IsInputType(Type type)
        {
            for (Type current = type; current != null; current = current.BaseType)
            {
                string name = current.FullName ?? current.Name;
                if (name.IndexOf("TextField", StringComparison.OrdinalIgnoreCase) >= 0 ||
                    name.IndexOf("TextInputBaseField", StringComparison.OrdinalIgnoreCase) >= 0)
                    return true;
            }
            return false;
        }

        public bool IsEditable
        {
            get
            {
                object current = element;
                for (int depth = 0; depth < 128 && current != null; depth++)
                {
                    if (IsInputType(current.GetType())) return true;
                    current = Member(current, "parent");
                }
                return false;
            }
        }

        private MethodInfo MeasureMethod()
        {
            if (elementType == null) return null;
            try
            {
                MethodInfo[] methods = elementType.GetMethods(BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                foreach (MethodInfo method in methods)
                {
                    if (method.Name != "MeasureTextSize") continue;
                    ParameterInfo[] parameters = method.GetParameters();
                    if (parameters.Length == 5 && parameters[0].ParameterType == typeof(string) &&
                        parameters[1].ParameterType == typeof(float) && parameters[3].ParameterType == typeof(float) &&
                        parameters[2].ParameterType.IsEnum && parameters[4].ParameterType.IsEnum)
                        return method;
                }
            }
            catch { }
            return null;
        }

        public bool TrySetText(string value)
        {
            if (!IsAlive || IsEditable || String.IsNullOrEmpty(value)) return false;
            object bounds = Member(element, "worldBound");
            float width = Number(bounds, "width");
            float height = Number(bounds, "height");
            if (!Finite(width) || !Finite(height) || width <= 0 || height <= 0) return false;

            MethodInfo measure = MeasureMethod();
            if (measure == null) return false;
            try
            {
                ParameterInfo[] parameters = measure.GetParameters();
                object widthMode = Enum.Parse(parameters[2].ParameterType, "AtMost", true);
                object heightMode = Enum.Parse(parameters[4].ParameterType, "Undefined", true);
                object measured = measure.Invoke(element, new object[] { value, width, widthMode, 0f, heightMode });
                float measuredWidth = Number(measured, "x");
                float measuredHeight = Number(measured, "y");
                if (!Finite(measuredWidth) || !Finite(measuredHeight) ||
                    measuredWidth > width + 0.1f || measuredHeight > height + 0.1f)
                    return false;

                PropertyInfo textProperty = elementType.GetProperty("text", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (textProperty == null || !textProperty.CanWrite) return false;
                textProperty.SetValue(element, value, null);
                return true;
            }
            catch { return false; }
        }
    }
}
