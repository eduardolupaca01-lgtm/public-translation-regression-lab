using System;
using System.Text.RegularExpressions;
namespace UnityRA.Native
{
    public static class RichTextLexicon
    {
        // Known Unity/TMP names and bounded attributes, not arbitrary prose.
        public const string TagPattern=@"<(?:/?(?:align|allcaps|alpha|b|br|color|cspace|font|font-weight|gradient|i|indent|line-height|line-indent|link|lowercase|margin|margin-left|margin-right|mark|material|mspace|nobr|noparse|page|pos|quad|rotate|s|size|smallcaps|space|sprite|strikethrough|style|sub|sup|u|uppercase|voffset|width)(?:\s*=\s*(?:""[^<>\r\n]{0,240}""|'[^<>\r\n]{0,240}'|[^<>\s]{1,240}))?(?:\s+[A-Za-z][A-Za-z-]*\s*=\s*(?:""[^<>\r\n]{0,240}""|'[^<>\r\n]{0,240}'|[^<>\s]{1,240}))*\s*/?|#[0-9a-fA-F]{3,8})>";
        static readonly Regex Tags=new Regex(TagPattern,RegexOptions.CultureInvariant|RegexOptions.IgnoreCase);
        static readonly Regex Args=new Regex(@"\{[^{}\r\n]*\}|\[[^\[\]\r\n]*\]",RegexOptions.CultureInvariant);
        public static string Visible(string text){return text==null?null:Tags.Replace(text,"");}
        public static string LanguageText(string text){return text==null?null:Args.Replace(Visible(text)," ");}
        public static int TagLength(string text,int at)
        {if(text==null||at<0||at>=text.Length||text[at]!='<')return 0;var m=Tags.Match(text,at);return m.Success&&m.Index==at?m.Length:0;}
    }
}
