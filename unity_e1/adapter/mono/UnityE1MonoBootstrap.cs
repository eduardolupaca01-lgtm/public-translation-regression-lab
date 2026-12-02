// Initial BepInEx 5 / Unity Mono bootstrap.
// UI package types are resolved at runtime, so this plugin does not hard-link
// one UnityEngine.UI or TextMeshPro assembly version.
using System;
using System.Collections.Generic;
using System.Reflection;
using BepInEx;
using HarmonyLib;

namespace Servidor.UnityE1.Mono
{
    [BepInPlugin("servidor.ia.unity.e1", "IA Traductora Unity E1", "0.1.1")]
    public sealed class UnityE1MonoBootstrap : BaseUnityPlugin
    {
        private Harmony harmony;
        private PreparedTextPresenter presenter;
        private bool applying;
        private int patchProbeFrame;
        private readonly HashSet<string> patchedTypeNames = new HashSet<string>(StringComparer.Ordinal);
        private readonly HashSet<MethodBase> patchedMethods = new HashSet<MethodBase>();

        private void Awake()
        {
            UnityE1HostBridge.Host = this;
            string portValue = Environment.GetEnvironmentVariable("IA_UNITY_E1_PORT");
            string token = Environment.GetEnvironmentVariable("IA_UNITY_E1_TOKEN");
            int port;
            if (!Int32.TryParse(portValue, out port) || port < 1024 || port > 65535 ||
                !IsSessionToken(token))
            {
                Logger.LogWarning("Unity E1 session is not supplied by the Server; presentation remains inactive.");
                return;
            }

            LoopbackPreparedStore store = new LoopbackPreparedStore(port, token);
            presenter = new PreparedTextPresenter(store, UnityE1TextContract.Valid);
            harmony = new Harmony("servidor.ia.unity.e1.mono");
            PatchAvailableTextTypes();
        }

        private void PatchAvailableTextTypes()
        {
            PatchTextType("UnityEngine.UI.Text");
            PatchTextType("TMPro.TMP_Text");
            if (patchedTypeNames.Count == 0)
                return;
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

                // TextMeshPro games frequently update labels through SetText(...)
                // rather than assigning TMP_Text.text. Hook every string-first overload.
                if (typeName == "TMPro.TMP_Text")
                    patched = PatchStringSetTextMethods(type) || patched;

                if (!patched) return;
                patchedTypeNames.Add(typeName);
                Logger.LogInfo("Unity E1 cache-first runtime adapter detected " + typeName + ".");
            }
            catch (Exception ex)
            {
                Logger.LogWarning("Unity E1 could not hook " + typeName + ": " + ex.GetType().Name);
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
                try
                {
                    patched = PatchMethod(method) || patched;
                }
                catch (Exception ex)
                {
                    Logger.LogWarning("Unity E1 could not hook TextMeshPro SetText overload: " + ex.GetType().Name);
                }
            }
            return patched;
        }

        private bool PatchMethod(MethodInfo method)
        {
            if (method == null || harmony == null || patchedMethods.Contains(method))
                return false;
            harmony.Patch(method, postfix: new HarmonyMethod(typeof(UnityE1MonoBootstrap).GetMethod(
                "AfterTextSet", BindingFlags.Static | BindingFlags.NonPublic)));
            patchedMethods.Add(method);
            return true;
        }

        private void Update()
        {
            try
            {
                if (harmony != null && patchedTypeNames.Count < 2)
                {
                    patchProbeFrame++;
                    if (patchProbeFrame >= 120)
                    {
                        patchProbeFrame = 0;
                        PatchAvailableTextTypes();
                    }
                }
                if (presenter == null) return;
                applying = true;
                try { presenter.Pump(); }
                finally { applying = false; }
            }
            catch
            {
                applying = false;
            }
        }

        private static bool IsSessionToken(string value)
        {
            if (String.IsNullOrEmpty(value) || value.Length != 64) return false;
            foreach (char c in value)
                if (!Uri.IsHexDigit(c)) return false;
            return true;
        }

        private static string SourceLanguage(string value)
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
            UnityE1MonoBootstrap host = UnityE1HostBridge.Host;
            if (host == null || host.applying || host.presenter == null || __instance == null)
                return;
            try
            {
                UnityE1ReflectionSurface surface = new UnityE1ReflectionSurface(__instance);
                if (!surface.IsAlive || surface.IsEditable) return;
                string source = surface.CurrentText;
                string language = SourceLanguage(source);
                if (language == null || String.IsNullOrEmpty(source)) return;
                host.presenter.Request(surface, language, source);
            }
            catch
            {
                // Every error preserves the original text.
            }
        }

        private void OnDestroy()
        {
            if (harmony != null) harmony.UnpatchSelf();
            presenter = null;
            UnityE1HostBridge.Host = null;
        }
    }

    internal static class UnityE1HostBridge
    {
        internal static UnityE1MonoBootstrap Host;
    }
}
