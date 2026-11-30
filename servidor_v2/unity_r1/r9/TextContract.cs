// Native-side structural gate. Worker remains the semantic-quality authority.
using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;
using System.Text;
namespace Servidor.UnityR9 {
    public static class TextContract {
        static readonly Regex Marks=new Regex(@"<[^<>\r\n]+>|\{(?:[A-Za-z_]\w*|\d+)(?:[,:][^{}\r\n]*)?\}|%(?:\d+\$)?[sdif]|\[(?:Enter|Space|Esc|Escape|Tab|Shift|Ctrl|Alt|F(?:[1-9]|1[0-2])|[A-Z0-9])\]",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        static readonly Regex Numbers=new Regex(@"(?<![A-Za-z0-9])\d+(?:[.,:/]\d+)*%?");
        static readonly Regex Breaks=new Regex(@"\r\n|\r|\n");
        static bool Same(MatchCollection a,MatchCollection b){
            if(a.Count!=b.Count)return false;for(int i=0;i<a.Count;i++)if(a[i].Value!=b[i].Value)return false;return true;
        }
        static Dictionary<string,int> Counts(MatchCollection matches){
            var d=new Dictionary<string,int>(StringComparer.Ordinal);
            foreach(Match m in matches){int n;d.TryGetValue(m.Value,out n);d[m.Value]=n+1;}return d;
        }
        public static bool Valid(string source,string answer){
            if(String.IsNullOrEmpty(source)||String.IsNullOrEmpty(answer)||source==answer||source.IndexOf('\0')>=0||answer.IndexOf('\0')>=0)return false;
            if(!Same(Marks.Matches(source),Marks.Matches(answer))||!Same(Breaks.Matches(source),Breaks.Matches(answer)))return false;
            string a=Marks.Replace(source,""),b=Marks.Replace(answer,"");
            if(a.IndexOfAny(new char[]{'<','>','{','}'})>=0||b.IndexOfAny(new char[]{'<','>','{','}'})>=0)return false;
            bool letters=false;foreach(char c in b)if(Char.IsLetter(c)){letters=true;break;}
            if(!letters)return false;
            var x=Counts(Numbers.Matches(a.Normalize(NormalizationForm.FormKC)));var y=Counts(Numbers.Matches(b.Normalize(NormalizationForm.FormKC)));
            if(x.Count!=y.Count)return false;
            foreach(KeyValuePair<string,int> item in x){int n;if(!y.TryGetValue(item.Key,out n)||n!=item.Value)return false;}
            return true;
        }
    }
}
