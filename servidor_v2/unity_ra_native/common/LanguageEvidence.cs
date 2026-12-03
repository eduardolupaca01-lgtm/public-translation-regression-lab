using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;
namespace UnityRA.Native
{
    // A dominant verified resource language can cover novel short captions.
    // It does not relabel technical rows, foreign scripts or arbitrary names.
    public sealed class LanguageEvidence
    {
        readonly HashSet<string> english=new HashSet<string>(StringComparer.Ordinal);
        readonly HashSet<string> japanese=new HashSet<string>(StringComparer.Ordinal);
        static readonly Regex Technical=new Regex(@"^\s*""[A-Za-z_]\w*""\s*:|^[A-Za-z0-9_.-]+(?:[/\\_][A-Za-z0-9_.-]+)+$",RegexOptions.CultureInvariant);
        static readonly Regex Spanish=new Regex(@"\b(?:estoy|estas|estás|usted|ustedes|gracias|hola|porque|también|tambien|ahora|había|habia|ellos|ellas|nosotros)\b",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        static readonly Regex Short=new Regex(@"^(?:happy|sad|like|easy|nice|fine|great|good|bad|okay|perhaps|exactly|absolutely|seriously|really|ready|understood|listen|stop|go|wait|huh|hey)[.!?…]*$",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        public static bool Natural(string text)
        {
            if(!Identity.ValidSource(text)||text.IndexOf('\t')>=0||Technical.IsMatch(text.Trim()))return false;
            return true;
        }
        public LanguageEvidence(IEnumerable<PlannedUnit> rows)
        {
            if(rows==null)return;
            foreach(var row in rows)
            {
                if(row==null||!Natural(row.Text))continue;
                if(row.Locale=="en"&&english.Count<1024)english.Add(row.Text);
                if(row.Locale=="ja"&&japanese.Count<1024)japanese.Add(row.Text);
            }
        }
        public static string InferShort(string text)
        {
            if(!Natural(text)||Identity.Kana(text)||Identity.Han(text))return null;
            var clean=Regex.Replace(text,@"<[^<>]*>|\{[^{}]*\}|\[[^\[\]]*\]"," ").Trim();
            return Short.IsMatch(clean)?"en":null;
        }
        public string Infer(string text)
        {
            if(!Natural(text)||Identity.Kana(text)||Identity.Han(text)||!Identity.Latin(text))return null;
            var clean=Regex.Replace(text,@"<[^<>]*>|\{[^{}]*\}|\[[^\[\]]*\]"," ").Trim();
            if(Spanish.IsMatch(clean))return null;
            if(Short.IsMatch(clean))return "en";
            if(english.Count>=6&&english.Count>=5*japanese.Count&&Regex.Matches(clean,@"[A-Za-z]+(?:['’][A-Za-z]+)?").Count>=2)return "en";
            return null;
        }
    }
}
