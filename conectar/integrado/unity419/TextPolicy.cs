using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
namespace UnityRA.R18 {
public static class TextPolicy {
 // Canonicalize display-only white space, not script control sequences.
 public static string Flat(string s){return s==null?null:Regex.Replace(s.Replace("\r",""),@"\s+"," ").Trim();}
 public static bool Natural(string s){return !string.IsNullOrWhiteSpace(s)&&s.Length<=1800&&s.Any(char.IsLetter)&&s.IndexOfAny(new[]{'\0','\\','<','>','{','}','%','$'})<0&&!s.Any(c=>char.IsControl(c)&&c!='\r'&&c!='\n'&&c!='\t')&&!Regex.IsMatch(s.Trim(),@"^[A-Za-z0-9_.-]+(?:[/_][A-Za-z0-9_.-]+)+$")&&!s.StartsWith("http",StringComparison.OrdinalIgnoreCase);}
 public static bool Placeholder(string s){return string.IsNullOrWhiteSpace(s)||s=="仮"||s=="TMP";}
 public static string Reflow(string value,int lines) {
  var s=Flat(value);if(string.IsNullOrEmpty(s)||lines<=1)return s;
  var words=s.Split(' ');if(words.Length<lines)return s;
  var rows=new List<string>();int at=0;for(int row=0;row<lines-1;row++){
   int available=words.Length-at-(lines-row-1);int remaining=string.Join(" ",words.Skip(at)).Length;
   int goal=(remaining+lines-row-1)/(lines-row);int take=1,len=words[at].Length;
   while(take<available&&Math.Abs(goal-(len+1+words[at+take].Length))<Math.Abs(goal-len)){len+=1+words[at+take].Length;take++;}
   rows.Add(string.Join(" ",words.Skip(at).Take(take)));at+=take;
  }rows.Add(string.Join(" ",words.Skip(at)));return string.Join("\n",rows);
 }
 // The verified text renderer consumes four float positions and two colors
 // per visible code. Only plain horizontal, consistent-color rows may reflow.
 public static bool Rebuild(IList<int> codes,IList<float> pos,IList<int> colors,string translated,out List<int> nc,out List<float> np,out List<int> nv) {
  nc=null;np=null;nv=null;
  if(codes==null||pos==null||colors==null||codes.Count<2||codes.Count>1800||!Natural(translated))return false;
  if(codes.Any(c=>c<32&&c!=10||c>65535||c==60||c==62||c>=0xd800&&c<=0xdfff))return false;
  int glyphs=codes.Count(c=>c!=10);if(glyphs<2||pos.Count!=glyphs*4||colors.Count!=glyphs*2)return false;
  if(pos.Any(x=>float.IsNaN(x)||float.IsInfinity(x)||Math.Abs(x)>1000000))return false;
  if(colors.Where((c,i)=>c!=colors[i%2]).Any())return false;
  var rows=new List<float[]>();int index=0;float x0=0,y0=0,x1=0,y1=0,last=0;int count=0;
  Action close=()=>{if(count>0)rows.Add(new[]{x0,y0,x1,y1,(float)count});count=0;};
  foreach(int c in codes){
   if(c==10){close();continue;}
   float a=pos[index],b=pos[index+1],e=pos[index+2],f=pos[index+3];index+=4;
   if(e<=a||f<=b)return false;
   if(count>0&&(Math.Abs(b-y0)>Math.Max(1,(y1-y0)*0.35f)||a<last))close();
   if(count==0){x0=a;y0=b;x1=e;y1=f;}else{if(Math.Abs(f-y1)>Math.Max(1,(y1-y0)*0.35f))return false;x1=Math.Max(x1,e);}
   last=a;count++;
  }close();if(rows.Count<1||rows.Count>12)return false;
  var lines=Reflow(translated,rows.Count).Split('\n');if(lines.Length!=rows.Count)return false;
  var cc=new List<int>();var pp=new List<float>();var vv=new List<int>();
  for(int i=0;i<rows.Count;i++){
   var r=rows[i];var line=lines[i];if(line.Length<1||line.Length>r[4]*1.9||line.Any(c=>char.IsSurrogate(c)||char.IsControl(c)))return false;
   if(i>0)cc.Add(10);
   float natural=(r[2]-r[0])/r[4];float width=Math.Min(natural,(r[2]-r[0])/line.Length);
   if(width<=0)return false;
   for(int k=0;k<line.Length;k++){cc.Add(line[k]);float a=r[0]+width*k;pp.Add(a);pp.Add(r[1]);pp.Add(a+width);pp.Add(r[3]);vv.Add(colors[0]);vv.Add(colors[1]);}
  }
  nc=cc;np=pp;nv=vv;return true;
 }
}
}
