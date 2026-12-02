// Structural validation for prepared translations. Semantic quality remains OPUS-owned.
using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;

namespace Servidor.UnityE1
{
    public static class UnityE1TextContract
    {
        private static readonly Regex Marks = new Regex(
            @"<[^<>\r\n]+>|\{[A-Za-z_][A-Za-z0-9_]*\}|%(?:\d+\$)?[sdif]|\[[A-Za-z0-9 _+.-]{1,32}\]",
            RegexOptions.CultureInvariant);
        private static readonly Regex Numbers = new Regex(@"\d+(?:[.,:/]\d+)*%?", RegexOptions.CultureInvariant);

        private static Dictionary<string, int> Count(MatchCollection matches)
        {
            Dictionary<string, int> result = new Dictionary<string, int>(StringComparer.Ordinal);
            foreach (Match match in matches)
            {
                int count;
                result.TryGetValue(match.Value, out count);
                result[match.Value] = count + 1;
            }
            return result;
        }

        public static bool Valid(string source, string translated)
        {
            if (String.IsNullOrEmpty(source) || String.IsNullOrEmpty(translated) || source == translated ||
                source.IndexOf('\0') >= 0 || translated.IndexOf('\0') >= 0)
                return false;
            MatchCollection aMarks = Marks.Matches(source);
            MatchCollection bMarks = Marks.Matches(translated);
            if (aMarks.Count != bMarks.Count) return false;
            for (int i = 0; i < aMarks.Count; i++)
                if (aMarks[i].Value != bMarks[i].Value) return false;
            if (Regex.Matches(source, @"\r\n|\r|\n").Count != Regex.Matches(translated, @"\r\n|\r|\n").Count)
                return false;
            string a = Marks.Replace(source, "");
            string b = Marks.Replace(translated, "");
            if (a.IndexOfAny(new char[] { '<', '>', '{', '}' }) >= 0 || b.IndexOfAny(new char[] { '<', '>', '{', '}' }) >= 0)
                return false;
            Dictionary<string, int> aNumbers = Count(Numbers.Matches(a));
            Dictionary<string, int> bNumbers = Count(Numbers.Matches(b));
            if (aNumbers.Count != bNumbers.Count) return false;
            foreach (KeyValuePair<string, int> item in aNumbers)
            {
                int count;
                if (!bNumbers.TryGetValue(item.Key, out count) || count != item.Value) return false;
            }
            foreach (char c in b) if (Char.IsLetter(c)) return true;
            return false;
        }
    }
}
