// First native loader profile: BepInEx 5 + Unity Mono + uGUI.
// The Server launcher supplies the ephemeral loopback port and session token.
using System;
using System.Reflection;
using BepInEx;
using HarmonyLib;
using UnityEngine;
using UnityEngine.UI;

namespace Servidor.UnityE1.Mono
{
    [BepInPlugin("servidor.ia.unity.e1", "IA Traductora Unity E1", "0.1.0")]
    public sealed class UnityE1MonoBootstrap : BaseUnityPlugin
    {
        private Harmony harmony;
        private static PreparedTextPresenter presenter;
        private static bool applying;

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
            harmony = new Harmony("servidor.ia.unity.e1.ugui");
            MethodInfo setter = typeof(Text).GetProperty("text").GetSetMethod();
            harmony.Patch(setter, postfix: new HarmonyMethod(typeof(UnityE1MonoBootstrap).GetMethod(
                "AfterUguiTextSet", BindingFlags.Static | BindingFlags.NonPublic)));
            Logger.LogInfo("Unity E1 Mono/uGUI prepared-only hook initialized.");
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

        private static void AfterUguiTextSet(Text __instance)
        {
            if (applying || presenter == null || __instance == null ||
                !__instance.isActiveAndEnabled || __instance.GetComponentInParent<InputField>() != null)
                return;
            string source = __instance.text;
            string language = SourceLanguage(source);
            if (language == null || String.IsNullOrEmpty(source)) return;
            try { presenter.Request(new UnityE1UguiSurface(__instance), language, source); }
            catch (Exception) { /* Keep original game text on every presentation error. */ }
        }

        private void OnDestroy()
        {
            if (harmony != null) harmony.UnpatchAll("servidor.ia.unity.e1.ugui");
            presenter = null;
        }
    }
}
