// BepInEx 5 / Unity Mono bootstrap for cache-first runtime presentation.
using System;
using System.Collections.Generic;
using System.Reflection;
using BepInEx;
using HarmonyLib;

namespace Servidor.UnityR1.Mono
{
    [BepInPlugin("servidor.ia.unity.r1", "IA Traductora Unity R1", "0.1.2")]
    public sealed class UnityR1MonoBootstrap : BaseUnityPlugin
    {
        private Harmony harmony;
        private PreparedTextPresenter presenter;
        private UnityR1ValueResolver valueResolver;
        private bool applying;
        private int patchProbeFrame;
        private readonly HashSet<string> patchedTypeNames = new HashSet<string>(StringComparer.Ordinal);
        private readonly HashSet<string> patchedImGuiTypes = new HashSet<string>(StringComparer.Ordinal);
        private readonly HashSet<MethodBase> patchedMethods = new HashSet<MethodBase>();

        private void Awake()
        {
            UnityR1HostBridge.Host = this;
            string portValue = Environment.GetEnvironmentVariable("IA_UNITY_R1_PORT");
            string token = Environment.GetEnvironmentVariable("IA_UNITY_R1_TOKEN");
            int port;
            if (!Int32.TryParse(portValue, out port) || port < 1024 || port > 65535 ||
                !IsSessionToken(token))
            {
                Logger.LogWarning("Unity R1 session is not supplied by the Server; presentation remains inactive.");
                return;
            }

            LoopbackPreparedStore store = new LoopbackPreparedStore(port, token);
            presenter = new PreparedTextPresenter(store, UnityR1TextContract.Valid);
            valueResolver = new UnityR1ValueResolver(store, UnityR1TextContract.Valid);
            UnityR1ImGuiHooks.Configure(valueResolver, SourceLanguage);
            harmony = new Harmony("servidor.ia.unity.r1.mono");
            PatchAvailableTextTypes();
            PatchImGuiMethods();
        }

        private void PatchAvailableTextTypes()
        {
            PatchTextType("UnityEngine.UI.Text");
            PatchTextType("TMPro.TMP_Text");
            PatchTextType("UnityEngine.TextMesh");
            PatchTextType("UILabel");
            PatchTextType("NGUI.UILabel");
            PatchTextType("UnityEngine.UIElements.TextElement");
        }

        private void PatchTextType(string typeName)
        {
            if (harmony == null || patchedTypeNames.Contains(typeName)) return;
            Type type = AccessTools.TypeByName(typeName);
            if (type == null) return;
            try
            {
                bool patched = false;
                PropertyInfo property = type.GetProperty("text", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                MethodInfo setter = property == null ? null : property.GetSetMethod(true);
                if (setter != null)
                    patched = PatchMethod(setter) || patched;

                if (typeName == "TMPro.TMP_Text")
                    patched = PatchStringSetTextMethods(type) || patched;

                if (!patched) return;
                patchedTypeNames.Add(typeName);
                Logger.LogInfo("Unity R1 cache-first adapter detected " + typeName + ".");
            }
            catch (Exception ex)
            {
                Logger.LogWarning("Unity R1 could not hook " + typeName + ": " + ex.GetType().Name);
            }
        }

        private bool PatchStringSetTextMethods(Type type)
        {
            bool patched = false;
            MethodInfo[] methods = type.GetMethods(BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
            foreach (MethodInfo method in methods)
            {
                if (method == null || method.Name != "SetText" || patchedMethods.Contains(method))
                    continue;
                ParameterInfo[] parameters = method.GetParameters();
                if (parameters.Length == 0 || parameters[0].ParameterType != typeof(string))
                    continue;
                try { patched = PatchMethod(method) || patched; }
                catch (Exception ex) { Logger.LogWarning("Unity R1 could not hook TMP SetText: " + ex.GetType().Name); }
            }
            return patched;
        }

        private bool PatchMethod(MethodInfo method)
        {
            if (method == null || harmony == null || patchedMethods.Contains(method))
                return false;
            harmony.Patch(method, postfix: new HarmonyMethod(typeof(UnityR1MonoBootstrap).GetMethod(
                "AfterTextSet", BindingFlags.Static | BindingFlags.NonPublic)));
            patchedMethods.Add(method);
            return true;
        }

        private void PatchImGuiMethods()
        {
            PatchImGuiType("UnityEngine.GUI");
            PatchImGuiType("UnityEngine.GUILayout");
        }

        private void PatchImGuiType(string typeName)
        {
            if (harmony == null || patchedImGuiTypes.Contains(typeName)) return;
            Type type = AccessTools.TypeByName(typeName);
            if (type == null) return;
            MethodInfo[] methods = type.GetMethods(BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
            bool patched = false;
            foreach (MethodInfo method in methods)
            {
                if (method == null || method.Name != "Label" || patchedMethods.Contains(method))
                    continue;
                bool hasDisplayText = false;
                foreach (ParameterInfo parameter in method.GetParameters())
                {
                    if (parameter.ParameterType == typeof(string) ||
                        String.Equals(parameter.ParameterType.FullName, "UnityEngine.GUIContent", StringComparison.Ordinal))
                    {
                        hasDisplayText = true;
                        break;
                    }
                }
                if (!hasDisplayText) continue;
                try
                {
                    harmony.Patch(method, prefix: new HarmonyMethod(typeof(UnityR1ImGuiHooks).GetMethod(
                        "BeforeLabel", BindingFlags.Static | BindingFlags.Public)));
                    patchedMethods.Add(method);
                    patched = true;
                }
                catch (Exception ex)
                {
                    Logger.LogWarning("Unity R1 could not hook IMGUI Label: " + ex.GetType().Name);
                }
            }
            if (patched) patchedImGuiTypes.Add(typeName);
        }

        private void Update()
        {
            try
            {
                if (harmony != null && (patchedTypeNames.Count < 6 || patchedImGuiTypes.Count < 2))
                {
                    patchProbeFrame++;
                    if (patchProbeFrame >= 120)
                    {
                        patchProbeFrame = 0;
                        PatchAvailableTextTypes();
                        PatchImGuiMethods();
                    }
                }
                if (presenter != null)
                {
                    applying = true;
                    try { presenter.Pump(); }
                    finally { applying = false; }
                }
                if (valueResolver != null) valueResolver.Pump();
            }
            catch { applying = false; }
        }

        private static bool IsSessionToken(string value)
        {
            if (String.IsNullOrEmpty(value) || value.Length != 64) return false;
            foreach (char c in value)
                if (!Uri.IsHexDigit(c)) return false;
            return true;
        }

        internal static string SourceLanguage(string value)
        {
            if (String.IsNullOrEmpty(value)) return null;
            foreach (char c in value)
            {
                if ((c >= '\u3040' && c <= '\u30ff') ||
                    (c >= '\u31f0' && c <= '\u31ff') ||
                    (c >= '\u3400' && c <= '\u9fff') ||
                    (c >= '\uf900' && c <= '\ufaff'))
                    return "ja";
            }
            foreach (char c in value)
                if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z')) return "en";
            return null;
        }

        private static void AfterTextSet(object __instance)
        {
            UnityR1MonoBootstrap host = UnityR1HostBridge.Host;
            if (host == null || host.applying || host.presenter == null || __instance == null)
                return;
            try
            {
                IUnityTextSurface surface = UnityR1SurfaceFactory.Create(__instance);
                if (!surface.IsAlive || surface.IsEditable) return;
                string source = surface.CurrentText;
                string language = SourceLanguage(source);
                if (language == null || String.IsNullOrEmpty(source)) return;
                host.presenter.Request(surface, language, source);
            }
            catch { }
        }

        private void OnDestroy()
        {
            if (harmony != null) harmony.UnpatchSelf();
            UnityR1ImGuiHooks.Configure(null, null);
            presenter = null;
            valueResolver = null;
            UnityR1HostBridge.Host = null;
        }
    }

    internal static class UnityR1HostBridge
    {
        internal static UnityR1MonoBootstrap Host;
    }
}
