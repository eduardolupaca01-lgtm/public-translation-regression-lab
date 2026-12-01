// Original neutral QA text only, never an arbitrary game's content.
using System;
using System.Collections.Generic;
using System.Text.RegularExpressions;
using Servidor.UnityR5;
using Servidor.UnityR9;
using Servidor.UnityR12;
namespace Servidor.UnityR33 {
    public static class Corpus {
        public const string Context="r33-owned-intro";
        public const string Dialogue="<color=#f00>Thank you for your help.</color>";
        public const string Notification="<b>おはようございます。</b> [Enter]";
        public const string Counter="<color=red>Coins:</color> {count}";
        public static readonly Line D=new Line("dialogue",Context,"en",Dialogue);
        public static readonly Line N=new Line("notification",Context,"ja",Notification);
        public static readonly Line C=new Line("choice",Context,"en","No");
        public static readonly DynamicTemplate T=new DynamicTemplate("counter",Context,"en",Counter);
        public static Dictionary<string,string> Values(string count){
            return new Dictionary<string,string>{{"count",count}};
        }
        public static bool Valid(Line line,string answer){
            if(!TextContract.Valid(line.Text,answer))return false;
            string pattern=line.Id=="dialogue"?"gracias|agradezco|agradecemos|ayuda|asistencia":
                line.Id=="notification"?"buenos|buen|días|día|hola":
                line.Id=="counter"?"moneda":null;
            return pattern!=null&&Regex.IsMatch(answer,pattern,RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        }
    }
}
