// Initial BepInEx 5 / Unity Mono bootstrap.
// UI package types are resolved at runtime, so a single plugin build does not
// hard-link one UnityEngine.UI or TextMeshPro assembly version.
using System;
using System.Reflection;
using BepInEx;
using HarmonyLib;

namespace Servidor.UnityE1.Mono
{
    [BepInPlugin("servidor.ia.unity.e1", "IA Traductora Unity E1", "0.1.0")]
    public sealed class UnityE1MonoBootstrap : BaseUnityPlugin
    {
        private Harmony harmony;
        private PreparedTextPresenter presenter;
        private bool applying;
        private int patchedTypes;

        private void Awake()
        {
            string portValue = Environment.GetEnvironmentVariable("IA_UNITY_E1_PORT");
            string token = Environment.GetEnvironmentVariable("IA_UNITY_E1_TOKEN");
            int port;
            if (!Int32.TryParse(portValue, out port) || port < 1024 || port > 65535 ||
                String.IsNullOrEmpty(token) || token.Length != 64)
            {
                Logger.LogWarning("Unity E1 session is not supplied by the Server; presentation remains inactive.");
                return;
            }

            LoopbackPreparedStore store = new LoopbackPreparedStore(port, token);
            presenter = new PreparedTextPresenter(store, UnityE1TextContract.Valid);
            harmony = new Harmony("servidor.ia.unity.e1.mono");

            PatchTextType("UnityEngine.UI.Text");
            PatchTextType("TMPro.TMP_Text");

            if (patchedTypes == 0)
                Logger.LogWarning("No supported uGUI/TMP text surface was found. Original game text is unchanged.");
            else
                Logger.LogInfo("Unity E1 Mono prepared-only hooks initialized for " + patchedTypes + " text surfaces.");
        }

        private void PatchTextType(string typeName)
        {
            Type type = AccessTools.TypeByName(typeName);
            if (type == null) return;
            PropertyInfo property = type.GetProperty("text", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
            MethodInfo setter = property == null ? null : property.GetSetMethod(true);
            if (setter == null) return;
            harmony.Patch(setter, postfix: new HarmonyMethod(typeof(UnityE1MonoBootstrap).GetMethod(
                "AfterTextSet", BindingFlags.Static | BindingFlags.NonPublic)));
            patchedTypes++;
        }

        private void Update()
        {
            if (presenter == null) return;
            applying = true;
            try { presenter.Pump(); }
            finally { applying = false; }
        }

        private static string SourceLanguage(string value)
        {
            if (String.IsNullOrEmpty(value)) return null;
            foreach (char c in value)
                if ((c >= '\u3040' && c <= '\u30ff') || (c >= '\u31f0' && c <= '\u31ff'))
                    return "ja";
            foreach (char c in value)
                if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z')) return "en";
            return null;
        }

        private static void AfterTextSet(object __instance)
        {
            UnityE1MonoBootstrap host = FindHost();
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

        private static UnityE1MonoBootstrap FindHost()
        {
            // BepInEx owns a single plugin instance; this avoids static Unity object references.
            return UnityEngineObjectBridge.Host;
        }

        private void OnDestroy()
        {
            if (harmony != null) harmony.UnpatchAll("servidor.ia.unity.e1.mono");
            presenter = null;
            UnityEngineObjectBridge.Host = null;
        }

        private void Start()
        {
            UnityEngineObjectBridge.Host = this;
        }
    }

    internal static class UnityEngineObjectBridge
    {
        internal static UnityE1MonoBootstrap Host;
    }
}
