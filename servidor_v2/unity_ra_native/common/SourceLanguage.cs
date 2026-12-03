using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;
namespace UnityRA.Native
{
    // Conservative fallback for undetermined game text. Explicit source locale takes precedence.
    public static class SourceLanguage
    {
        static readonly HashSet<string> Menus=new HashSet<string>(StringComparer.OrdinalIgnoreCase){"start","continue","new game","load","load game","save","save game","settings","options","exit","quit","quit game","back","cancel","confirm","apply","yes","no","help","credits","close","resume","paused","skip","retry","inventory","quests","map","language","controls","audio","video","welcome","hello"};
        static readonly Regex English=new Regex(@"\b(?:the|you|your|you're|we|we're|they|their|this|that|these|those|with|without|please|thank|thanks|would|could|should|don't|doesn't|can't|isn't|it's|what|where|when|which|have|has|are)\b",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        public static string Infer(string text)
        {
            if(!Identity.ValidSource(text))return null;
            var clean=Regex.Replace(text,@"<[^<>\r\n]*>|\{[^{}\r\n]*\}|\[[^\[\]\r\n]*\]"," ").Trim();
            if(Identity.Kana(clean))return "ja";
            if(Identity.Han(clean)||!Identity.Latin(clean))return null;
            var label=Regex.Replace(clean,@"\s+"," ").Trim(' ','.','!',':','?');
            return Menus.Contains(label)||English.IsMatch(clean)?"en":null;
        }
    }
}
