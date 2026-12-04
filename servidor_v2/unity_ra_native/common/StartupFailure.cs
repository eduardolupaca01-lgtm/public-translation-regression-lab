using System;
using System.Collections.Generic;
using System.IO;
using System.Text.RegularExpressions;
namespace UnityRA.Native
{
    // Per-attempt report: decode only bounded categories, never exception text,
    // filesystem paths, dialogue, request tokens or a report from an old nonce.
    public static class StartupFailure
    {
        static readonly Regex Code=new Regex(@"^IA_[A-Z0-9_]{4,86}$",RegexOptions.CultureInvariant);
        public static string Parse(byte[] raw)
        {
            if(raw==null||raw.Length==0||raw.Length>1024)return "IA_UNITY_RA_STARTUP_REPORT_INVALID";
            try
            {
                var value=WireJson.Decode<Dictionary<string,string>>(raw);
                string schema,code;
                if(value==null||value.Count!=2||!value.TryGetValue("schema",out schema)||
                    schema!="ia-traductora-startup-v1"||!value.TryGetValue("code",out code)||
                    code==null||!Code.IsMatch(code))return "IA_UNITY_RA_STARTUP_REPORT_INVALID";
                return code;
            }catch(Exception){return "IA_UNITY_RA_STARTUP_REPORT_INVALID";}
        }
        public static bool Permanent(string code)
        {
            if(code==null)return false;
            foreach(var prefix in new[]{"IA_UNITY_RA_DEPLOYMENT_","IA_UNITY_RA_OWNER_","IA_UNITY_RA_ENGINE_",
                "IA_UNITY_RA_PLAN_","IA_UNITY_RA_INSTALLATION_","IA_UNITY_RA_FILE_","IA_UNITY_RA_RECORD_",
                "IA_UNITY_RA_PARENT_","IA_UNITY_RA_SESSION_INVALID","IA_UNITY_RA_STARTUP_REPORT_INVALID"})
                if(code.StartsWith(prefix,StringComparison.Ordinal))return true;
            return false;
        }
    }
    internal sealed class WorkerStartupException:IOException
    {
        public readonly string Code;
        public WorkerStartupException(string code):base("Unity translation worker startup failed"){Code=code;}
    }
}
