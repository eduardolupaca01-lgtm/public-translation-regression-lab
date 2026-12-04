using System;
using System.Text.RegularExpressions;
namespace UnityRA.Native
{
    // Translate the complete caption behind a single moving transparent suffix.
    // Never remove arbitrary colors or expose a deliberately hidden caption.
    public static class AnimatedCaption
    {
        static readonly Regex Tail=new Regex(@"^(?<prefix>[^<>]*)<color=(?:#(?<rgb>[0-9a-fA-F]{6})00|""#(?<quoted>[0-9a-fA-F]{6})00"")>(?<hidden>[^<>]*)</color>$",RegexOptions.CultureInvariant|RegexOptions.Singleline|RegexOptions.IgnoreCase);
        public static bool TryRead(string raw,out string whole,out bool revealing)
        {
            whole=raw;revealing=false;
            if(string.IsNullOrEmpty(raw)||raw.Length>6000)return false;
            var m=Tail.Match(raw);if(!m.Success)return false;
            whole=m.Groups["prefix"].Value+m.Groups["hidden"].Value;
            if(!Identity.ValidSource(whole)){whole=raw;return false;}
            revealing=m.Groups["hidden"].Length>0;return true;
        }
        public static string Source(string raw)
        {string whole;bool hidden;return TryRead(raw,out whole,out hidden)?whole:raw;}
        public static bool Revealing(string raw)
        {string whole;bool hidden;return TryRead(raw,out whole,out hidden)&&hidden;}
    }
    public interface IRevealReadiness { bool CanApplyNow {get;} }
}
