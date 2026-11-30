// R12 explicit dynamic presentation templates. C# 3-compatible source.
// An owner supplies an authored template and its already formatted values.
// Never infer a template from arbitrary rendered text or execute format expressions.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Text.RegularExpressions;
using Servidor.UnityR5;
using Servidor.UnityR9;

namespace Servidor.UnityR12 {
    public sealed class DynamicTemplate {
        static readonly Regex Tokens=new Regex(@"<[^<>\r\n]+>|\{([A-Za-z_][A-Za-z_0-9]*|[0-9]+)\}",RegexOptions.CultureInvariant);
        static readonly Regex UnsafePercent=new Regex(@"%(?:[0-9]+\$)?[sdif]",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        readonly HashSet<string> names=new HashSet<string>(StringComparer.Ordinal);
        public readonly Line Source;
        public DynamicTemplate(string id,string context,string language,string authoredTemplate){
            if(String.IsNullOrEmpty(authoredTemplate)||authoredTemplate.Length>8192)throw new ArgumentException("template");
            Source=new Line(id,context,language,authoredTemplate);
            int at=0;
            foreach(Match m in Tokens.Matches(authoredTemplate)){
                CheckLiteral(authoredTemplate.Substring(at,m.Index-at));
                if(m.Groups[1].Success)names.Add(m.Groups[1].Value);
                else if(m.Value.IndexOfAny(new char[]{'{','}'})>=0)throw new ArgumentException("dynamic-markup");
                at=m.Index+m.Length;
            }
            CheckLiteral(authoredTemplate.Substring(at));
            if(names.Count==0||names.Count>32)throw new ArgumentException("template-variables");
        }
        static void CheckLiteral(string text){
            if(text.IndexOfAny(new char[]{'<','>','{','}','\0'})>=0)throw new ArgumentException("unsupported-template");
        }
        static bool SafeValue(string text){
            if(text==null||text.Length>512||text.IndexOfAny(new char[]{'<','>','{','}','[',']','\r','\n','\0'})>=0||UnsafePercent.IsMatch(text))return false;
            for(int i=0;i<text.Length;i++){
                char c=text[i];
                if(Char.IsHighSurrogate(c)){
                    if(i+1>=text.Length||!Char.IsLowSurrogate(text[i+1]))return false;
                }else if(Char.IsLowSurrogate(c))return false;
                UnicodeCategory kind=CharUnicodeInfo.GetUnicodeCategory(text,i);
                if(kind==UnicodeCategory.Control||kind==UnicodeCategory.Format||kind==UnicodeCategory.LineSeparator||
                    kind==UnicodeCategory.ParagraphSeparator||kind==UnicodeCategory.OtherNotAssigned)return false;
                if(Char.IsHighSurrogate(c))i++;
            }
            return true;
        }
        public string FormatOriginal(IDictionary<string,string> values){return Format(Source.Text,values);}
        public string FormatTranslated(string translated,IDictionary<string,string> values){
            if(!TextContract.Valid(Source.Text,translated))throw new ArgumentException("invalid-template-translation");
            return Format(translated,values);
        }
        string Format(string template,IDictionary<string,string> values){
            if(values==null||values.Count!=names.Count)throw new ArgumentException("template-values");
            foreach(string name in names){
                string v;if(!values.TryGetValue(name,out v)||!SafeValue(v))throw new ArgumentException("unsafe-value");
            }
            // Substitute exactly once. No string.Format, nested expressions,
            // reflection, translated values, or text sent to the neural worker.
            StringBuilder result=new StringBuilder(template.Length+32);int at=0;
            foreach(Match m in Tokens.Matches(template)){
                string literal=template.Substring(at,m.Index-at);CheckLiteral(literal);result.Append(literal);
                if(m.Groups[1].Success){
                    string key=m.Groups[1].Value;
                    if(!names.Contains(key))throw new ArgumentException("unknown-placeholder");
                    result.Append(values[key]);
                }else{
                    if(m.Value.IndexOfAny(new char[]{'{','}'})>=0)throw new ArgumentException("dynamic-markup");
                    result.Append(m.Value);
                }
                at=m.Index+m.Length;
            }
            string tail=template.Substring(at);CheckLiteral(tail);result.Append(tail);
            if(result.Length>100000)throw new ArgumentException("render-size");
            return result.ToString();
        }
    }
    public enum DynamicState { Closed, Waiting, Translated, LayoutRejected, Invalidated }
    public sealed class DynamicBinding {
        readonly ITranslationStore store;
        readonly IRenderSlot slot;
        readonly Func<bool> owner;
        DynamicTemplate template;
        Dictionary<string,string> values;
        object snapshot;
        string expected;
        DynamicState state=DynamicState.Closed;
        public DynamicBinding(ITranslationStore store,IRenderSlot slot,Func<bool> owner){
            if(store==null||slot==null||owner==null)throw new ArgumentNullException();
            this.store=store;this.slot=slot;this.owner=owner;
        }
        public DynamicState State{get{return state;}}
        bool Owns(){return owner()&&slot.Alive&&!slot.Editable;}
        // Called on the native main thread after the owner authored a fresh
        // original value and layout. Do not derive from translated text.
        public bool Observe(DynamicTemplate next,IDictionary<string,string> current){
            if(next==null||current==null||next.Source.Id!=slot.Id||!Owns()){Invalidate();return false;}
            var copy=new Dictionary<string,string>(current,StringComparer.Ordinal);
            string original=next.FormatOriginal(copy);
            if(slot.Current!=original){Invalidate();return false;}
            template=next;values=copy;snapshot=slot.Capture();expected=original;state=DynamicState.Waiting;
            // Only the template enters the persistent queue. Personal names,
            // rapidly changing counts and current values stay in the owner.
            store.Request(next.Source,Priority.Current);
            return true;
        }
        public DynamicState Tick(){
            if(template==null)return state;
            if(!Owns()||slot.Current!=expected){Invalidate();return state;}
            if(state!=DynamicState.Waiting)return state;
            string answer=store.Lookup(template.Source);
            if(String.IsNullOrEmpty(answer))return state;
            string rendered;
            try{rendered=template.FormatTranslated(answer,values);}
            catch(ArgumentException){state=DynamicState.LayoutRejected;return state;}
            object before=slot.Capture();bool committed=false;
            try{
                if(!slot.TrySet(rendered)||slot.Current!=rendered){state=DynamicState.LayoutRejected;return state;}
                expected=rendered;state=DynamicState.Translated;committed=true;return state;
            }finally{if(!committed&&Owns())slot.Restore(before);}
        }
        public bool Restore(){
            if(template==null||!Owns()||slot.Current!=expected){Invalidate();return false;}
            try{slot.Restore(snapshot);return true;}
            finally{Invalidate();state=DynamicState.Closed;}
        }
        public void Invalidate(){template=null;values=null;snapshot=null;expected=null;state=DynamicState.Invalidated;}
    }
}
