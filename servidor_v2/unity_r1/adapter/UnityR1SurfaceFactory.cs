using System;

namespace Servidor.UnityR1
{
    public static class UnityR1SurfaceFactory
    {
        private static bool IsOrDerives(Type type, string fullName, string simpleName)
        {
            for (Type current = type; current != null; current = current.BaseType)
            {
                if (String.Equals(current.FullName, fullName, StringComparison.Ordinal) ||
                    String.Equals(current.Name, simpleName, StringComparison.Ordinal))
                    return true;
            }
            return false;
        }

        public static IUnityTextSurface Create(object component)
        {
            if (component == null) return new UnityR1ReflectionSurface(null);
            Type type = component.GetType();
            if (IsOrDerives(type, "UnityEngine.UIElements.TextElement", "TextElement"))
                return new UnityR1UiToolkitSurface(component);
            if (IsOrDerives(type, "UILabel", "UILabel") || IsOrDerives(type, "NGUI.UILabel", "UILabel"))
                return new UnityR1NGuISurface(component);
            if (IsOrDerives(type, "UnityEngine.TextMesh", "TextMesh"))
                return new UnityR1TextMeshSurface(component);
            return new UnityR1ReflectionSurface(component);
        }
    }
}
