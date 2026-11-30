using System;
using System.Text.RegularExpressions;
using System.Text;
using Servidor.UnityR5;
using Servidor.UnityR11;
class PagingProbe {
    static int n;
    static void Check(bool ok,string name){if(!ok)throw new Exception(name);n++;Console.WriteLine("PASS "+name);}
    static string Plain(string text){return Regex.Replace(text,@"<[^<>]+>","");}
    static bool Fits(string t){return Plain(t).Length<=25;}
    sealed class Slot:IRenderSlot{
        public string Text="Open.";public bool AliveFlag=true,EditableFlag,Reject;public int Size=24;
        public string Id{get{return "dialogue";}}public string Current{get{return Text;}}
        public bool Alive{get{return AliveFlag;}}public bool Editable{get{return EditableFlag;}}
        public object Capture(){return new object[]{Text,Size};}
        public bool TrySet(string t){Text=t;Size=14;return !Reject;}
        public void Restore(object o){object[] a=(object[])o;Text=(string)a[0];Size=(int)a[1];}
    }
    static void Main(){
        string longText="<color=#FF0000>Abre la puerta y <b>continúa por el castillo.</b> Después guarda la partida.</color>";
        var pages=PagePlanner.Build(longText,Fits,20);
        Check(pages!=null&&pages.Length>=3,"long-dialogue-paginates");
        var full=new StringBuilder();int end=0;
        foreach(DialoguePage page in pages){
            Check(page.Start==end&&Fits(page.Rendered),"page-native-fit-and-order");
            full.Append(longText.Substring(page.Start,page.Length));end+=page.Length;
            Check(page.Rendered.StartsWith("<color=#FF0000>")&&page.Rendered.EndsWith("</color>"),"color-reopened-and-closed");
            Check(Regex.Matches(page.Rendered,"<b>").Count==Regex.Matches(page.Rendered,"</b>").Count,"balanced-inner-tag");
        }
        Check(full.ToString()==longText,"all-source-bytes-reconstruct");
        string controls="Abre {player} la puerta. Pulsa [Enter] para continuar.";
        pages=PagePlanner.Build(controls,Fits,20);
        Check(pages!=null&&pages.Length>=2,"controls-eligible");
        string joined="";foreach(DialoguePage page in pages)joined+=page.Rendered;
        Check(joined==controls&&joined.Contains("{player}")&&joined.Contains("[Enter]"),"controls-not-split");
        Check(PagePlanner.Build("UnaPalabraImposiblementeLargaDeUnaSolaPieza",Fits,10)==null,"never-cut-word");
        Check(PagePlanner.Build(longText,Fits,1)==null,"page-limit-hold");
        bool blocked=false;try{PagePlanner.Build("<link=key>texto</link>",Fits,10);}catch(ArgumentException){blocked=true;}
        Check(blocked,"unsupported-rich-tag-fails-closed");
        var slot=new Slot();bool owner=true;var pager=new DialoguePager(slot,delegate{return owner;});
        Check(pager.Begin(longText,Fits,20)&&pager.PageNumber==1,"first-page-original-control");
        slot.Reject=true;string first=slot.Text;
        Check(pager.Advance()==AdvanceResult.Rejected&&slot.Text==first&&pager.PageNumber==1,"rejected-next-rolls-back");
        slot.Reject=false;
        int seen=1;while(pager.Advance()==AdvanceResult.ShownNext)seen++;
        Check(seen==pager.TotalPages&&pager.Advance()==AdvanceResult.Finished,"story-advance-only-after-final-page");
        Check(pager.Restore()&&slot.Text=="Open."&&slot.Size==24,"restore-exact-authored-slot");
        Check(pager.Begin(longText,Fits,20),"restart-dialogue");
        owner=false;slot.Text="Next scene";
        Check(pager.Advance()==AdvanceResult.Invalidated&&slot.Text=="Next scene","stale-owner-not-overwritten");
        owner=true;slot.EditableFlag=true;
        Check(!pager.Begin(longText,Fits,20)&&slot.Text=="Next scene","editable-field-protected");
        Console.WriteLine("UNITY_R11_PAGING_PASS "+n);
    }
}
