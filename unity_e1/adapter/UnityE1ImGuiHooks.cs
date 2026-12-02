// Harmony prefix for display-only IMGUI Label calls. Input controls are never patched.
using System;
using System.Reflection;

namespace Servidor.UnityE1
{
    public static class UnityE1ImGuiHooks
    {
        private static UnityE1ValueResolver resolver;
        private static Func<string, string> languageDetector;

        public static void Configure(UnityE1ValueResolver valueResolver, Func<string, string> detector)
        {
            resolver = valueResolver;
            languageDetector = detector;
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
                    property.SetValue(target, value, null);
                    return true;
                }
                FieldInfo field = type.GetField(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (field == null || field.IsInitOnly) return false;
                field.SetValue(target, value);
                return true;
            }
            catch { return false; }
        }

        private static object CloneContent(object original, string translated)
        {
            Type type = original.GetType();
            object image = Member(original, "image");
            object tooltip = Member(original, "tooltip");
            try
            {
                ConstructorInfo[] constructors = type.GetConstructors(BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                foreach (ConstructorInfo constructor in constructors)
                {
                    ParameterInfo[] parameters = constructor.GetParameters();
                    if (parameters.Length == 3 && parameters[0].ParameterType == typeof(string) &&
                        parameters[2].ParameterType == typeof(string) &&
                        (image == null || parameters[1].ParameterType.IsInstanceOfType(image)))
                        return constructor.Invoke(new object[] { translated, image, tooltip as string ?? String.Empty });
                }
                foreach (ConstructorInfo constructor in constructors)
                {
                    ParameterInfo[] parameters = constructor.GetParameters();
                    if (parameters.Length == 1 && parameters[0].ParameterType == typeof(string))
                    {
                        object clone = constructor.Invoke(new object[] { translated });
                        if (image != null) SetMember(clone, "image", image);
                        if (tooltip != null) SetMember(clone, "tooltip", tooltip);
                        return clone;
                    }
                }
            }
            catch { }
            return null;
        }

        // Harmony special arguments: __originalMethod and __args.
        public static void BeforeLabel(MethodBase __originalMethod, object[] __args)
        {
            UnityE1ValueResolver currentResolver = resolver;
            Func<string, string> detect = languageDetector;
            if (currentResolver == null || detect == null || __originalMethod == null || __args == null)
                return;

            try
            {
                ParameterInfo[] parameters = __originalMethod.GetParameters();
                int count = Math.Min(parameters.Length, __args.Length);
                for (int index = 0; index < count; index++)
                {
                    Type parameterType = parameters[index].ParameterType;
                    if (parameterType == typeof(string))
                    {
                        string source = __args[index] as string;
                        if (String.IsNullOrEmpty(source)) return;
                        string language = detect(source);
                        string translated;
                        if (language != null && currentResolver.TryResolve(language, source, out translated))
                            __args[index] = translated;
                        return;
                    }

                    if (String.Equals(parameterType.FullName, "UnityEngine.GUIContent", StringComparison.Ordinal))
                    {
                        object content = __args[index];
                        string source = Member(content, "text") as string;
                        if (String.IsNullOrEmpty(source)) return;
                        string language = detect(source);
                        string translated;
                        if (language != null && currentResolver.TryResolve(language, source, out translated))
                        {
                            object clone = CloneContent(content, translated);
                            if (clone != null) __args[index] = clone;
                        }
                        return;
                    }
                }
            }
            catch
            {
                // A failed lookup or unsupported overload leaves the original IMGUI content intact.
            }
        }
    }
}
