using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;
namespace UnityRA.Native
{
    public static class SourceLanguage
    {
        static readonly HashSet<string> Menus=new HashSet<string>(StringComparer.OrdinalIgnoreCase){"start","continue","new game","load","load game","save","save game","settings","options","exit","quit","quit game","back","cancel","confirm","apply","yes","no","help","credits","close","resume","paused","skip","retry","inventory","quests","map","language","controls","audio","video","welcome","hello","not really","not yet","of course","all right","alright","okay","ok","i see","maybe","never mind","mysterious voice","voice","return","quick save","quick load","q.save","q.load","history","title","auto","hide","preferences","backlog","delete","next","previous"};
        static readonly Regex English=new Regex(@"\b(?:the|you|your|you're|we|we're|they|their|this|that|these|those|with|without|please|thank|thanks|would|could|should|don't|doesn't|can't|isn't|it's|what|where|when|which|have|has|are|not|really|here|there|did|does|will|can|was|were|and|but|from|for|into|about|now|again|enough|something|anything|nothing|everything|why|how|who|just|want|need|know|think|look|come|let|got|i|it|he|she|my|his|her)\b",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        public static string Infer(string text)
        {
            if(!Identity.ValidSource(text))return null;
            var clean=Regex.Replace(text,@"<[^<>\r\n]*>|\{[^{}\r\n]*\}|\[[^\[\]\r\n]*\]"," ").Replace('\u2019','\'').Trim();
            if(Identity.Kana(clean))return "ja";
            if(Identity.Han(clean)||!Identity.Latin(clean))return null;
            var label=Regex.Replace(clean,@"\s+"," ").Trim(' ','.','!',':','?','\u2026');
            return Menus.Contains(label)||English.IsMatch(clean)?"en":null;
        }
    }
}
