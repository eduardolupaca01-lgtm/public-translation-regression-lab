// R11 owner-controlled native dialogue pagination. C# 3-compatible core.
// Never paginate a choice/button/notification, replace an input, or advance story logic.
// The authored dialogue owner supplies a native fit predicate and original slot.
using System;
using System.Collections.Generic;
using System.Text;
using System.Text.RegularExpressions;
using Servidor.UnityR5;

namespace Servidor.UnityR11 {
    public sealed class DialoguePage {
        public readonly int Start,Length;
        public readonly string Rendered;
        internal DialoguePage(int start,int length,string rendered){Start=start;Length=length;Rendered=rendered;}
    }
    public static class PagePlanner {
        static readonly Regex Token=new Regex(@"<[^<>\r\n]+>|\{[^{}\r\n]+\}|%(?:\d+\$)?[sdif]|\[(?:Enter|Space|Esc|Escape|Tab|Shift|Ctrl|Alt|F(?:[1-9]|1[0-2])|[A-Z0-9])\]|\s+|[^\s<>{}\[\]%]+|[\[\]%]",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        static readonly Regex Open=new Regex(@"^<(b|i|u|s|color|size)(?:=[^<>\r\n]+)?>$",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        static readonly Regex Close=new Regex(@"^</(b|i|u|s|color|size)>$",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        static readonly Regex Color=new Regex(@"^<#[0-9a-fA-F]{3,8}>$");
        static readonly Regex Standalone=new Regex(@"^<(?:br|sprite|space)(?:=[^<>]+|\s+[^<>]+)?\s*/?>$",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        sealed class Mark {
            public string Name,Raw;
            public Mark(string name,string raw){Name=name;Raw=raw;}
        }
        sealed class Atom{
            public int End;public bool Break,Ink;
            public Mark[] Stack;
        }
        static string Prefix(Mark[] stack){
            StringBuilder b=new StringBuilder();foreach(Mark m in stack)b.Append(m.Raw);return b.ToString();
        }
        static string Suffix(Mark[] stack){
            StringBuilder b=new StringBuilder();for(int i=stack.Length-1;i>=0;i--)b.Append("</").Append(stack[i].Name).Append(">");
            return b.ToString();
        }
        static bool HasInk(string text){foreach(char c in text)if(!Char.IsWhiteSpace(c))return true;return false;}
        static Atom[] Parse(string full){
            var stack=new List<Mark>();var list=new List<Atom>();
            int pos=0;
            foreach(Match m in Token.Matches(full)){
                if(m.Index!=pos)throw new ArgumentException("unsupported-token");
                string raw=m.Value;bool ink=true;
                if(raw.StartsWith("<",StringComparison.Ordinal)){
                    Match open=Open.Match(raw),close=Close.Match(raw);
                    if(open.Success||Color.IsMatch(raw)){
                        stack.Add(new Mark(open.Success?open.Groups[1].Value.ToLowerInvariant():"color",raw));ink=false;
                    }else if(close.Success){
                        if(stack.Count==0||stack[stack.Count-1].Name!=close.Groups[1].Value.ToLowerInvariant())throw new ArgumentException("unbalanced-format");
                        stack.RemoveAt(stack.Count-1);ink=false;
                    }else if(Standalone.IsMatch(raw)){ink=raw.StartsWith("<sprite",StringComparison.OrdinalIgnoreCase);}
                    else throw new ArgumentException("unsupported-format");
                }else ink=HasInk(raw);
                pos=m.Index+m.Length;
                // Split only at full whitespace or an authored line break.
                bool boundary=Char.IsWhiteSpace(raw[0])||raw.StartsWith("<br",StringComparison.OrdinalIgnoreCase);
                list.Add(new Atom{End=pos,Break=boundary,Ink=ink,Stack=stack.ToArray()});
            }
            if(pos!=full.Length||stack.Count!=0)throw new ArgumentException("unbalanced-format");
            return list.ToArray();
        }
        public static DialoguePage[] Build(string full,Predicate<string> nativeFits,int maxPages){
            if(String.IsNullOrEmpty(full)||full.Length>100000||nativeFits==null||maxPages<1||maxPages>256)
                throw new ArgumentException("pagination");
            Atom[] atoms=Parse(full);
            if(atoms.Length==0)return null;
            if(nativeFits(full))return new DialoguePage[]{new DialoguePage(0,full.Length,full)};
            var pages=new List<DialoguePage>();int start=0,index=0;
            Mark[] before=new Mark[0];
            while(index<atoms.Length){
                if(pages.Count>=maxPages)return null;
                int best=-1;string rendered=null;bool ink=false;
                // Scan all candidate boundaries until the first non-fit after
                // a valid page. All text stays intact, including whitespace.
                for(int j=index;j<atoms.Length;j++){
                    Atom atom=atoms[j];ink|=atom.Ink;
                    if(!ink||(!atom.Break&&j!=atoms.Length-1))continue;
                    string candidate=Prefix(before)+full.Substring(start,atom.End-start)+Suffix(atom.Stack);
                    if(nativeFits(candidate)){best=j;rendered=candidate;}
                    else if(best>=0)break;
                    else return null; // an indivisible word/token does not fit
                }
                if(best<0)return null;
                int end=atoms[best].End;
                pages.Add(new DialoguePage(start,end-start,rendered));
                start=end;before=atoms[best].Stack;index=best+1;
            }
            if(start!=full.Length)return null;
            return pages.ToArray();
        }
    }
    public enum AdvanceResult { ShownNext, Finished, Invalidated, Rejected }
    public sealed class DialoguePager {
        readonly IRenderSlot slot;
        readonly Func<bool> owner;
        DialoguePage[] pages;
        object original;
        int index;
        string shown;
        public DialoguePager(IRenderSlot slot,Func<bool> currentOwner){
            if(slot==null||currentOwner==null)throw new ArgumentNullException();
            this.slot=slot;owner=currentOwner;
        }
        public bool Active{get{return pages!=null;}}
        public int PageNumber{get{return Active?index+1:0;}}
        public int TotalPages{get{return Active?pages.Length:0;}}
        bool Current(){return owner()&&slot.Alive&&!slot.Editable&&slot.Current==shown;}
        public bool Begin(string full,Predicate<string> nativeFits,int maxPages){
            if(Active||!owner()||!slot.Alive||slot.Editable)return false;
            DialoguePage[] result=PagePlanner.Build(full,nativeFits,maxPages);
            if(result==null||result.Length==0)return false;
            object saved=slot.Capture();bool committed=false;
            try {
                if(!slot.TrySet(result[0].Rendered)||slot.Current!=result[0].Rendered)return false;
                original=saved;pages=result;index=0;shown=result[0].Rendered;committed=true;return true;
            }finally{if(!committed&&slot.Alive)slot.Restore(saved);}
        }
        // The caller must not advance the actual story until Finished.
        public AdvanceResult Advance(){
            if(!Active||!Current()){Clear();return AdvanceResult.Invalidated;}
            if(index+1==pages.Length)return AdvanceResult.Finished;
            object snapshot=slot.Capture();bool committed=false;
            try{
                string next=pages[index+1].Rendered;
                if(!slot.TrySet(next)||slot.Current!=next)return AdvanceResult.Rejected;
                index++;shown=next;committed=true;return AdvanceResult.ShownNext;
            }finally{if(!committed&&slot.Alive)slot.Restore(snapshot);}
        }
        public bool Restore(){
            if(!Active||!Current()){Clear();return false;}
            try{slot.Restore(original);return true;}finally{Clear();}
        }
        void Clear(){pages=null;original=null;shown=null;index=0;}
    }
}
