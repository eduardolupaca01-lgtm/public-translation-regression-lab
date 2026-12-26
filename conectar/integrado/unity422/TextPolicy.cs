using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
namespace UnityRA.R18 {
public static class TextPolicy {
 // Canonicalize display-only white space, not script control sequences.
 public static string Flat(string s){return s==null?null:Regex.Replace(Compose(s).Replace("\\r\\n"," ").Replace("\\n"," ").Replace("\r"," ").Replace("\u200b","").Replace("\u2019", "\u0027").Replace("\u2026","..."),@"\s+"," ").Trim();}
 public static string Compose(string s){if(s==null)return null;try{return s.Normalize(System.Text.NormalizationForm.FormC);}catch(ArgumentException){return s;}}
 static readonly Regex Percent=new Regex(@"[0-9]+(?:[.,][0-9]+)?[ \u00a0\u202f]*%(?![A-Za-z0-9%])",RegexOptions.CultureInvariant);
 static bool LiteralPercent(string s){return !s.Contains("%")||Percent.Replace(s,"").IndexOf('%')<0;}
 static IEnumerable<string> Rates(string s){return Percent.Matches(s).Cast<Match>().Select(m=>Regex.Replace(m.Value,@"\s","").Replace(',','.')).OrderBy(x=>x,StringComparer.Ordinal);}
 public static bool SameRates(string a,string b){return (!a.Contains("%")&&!b.Contains("%"))||Rates(a).SequenceEqual(Rates(b));}
 public static bool Natural(string s){return !string.IsNullOrWhiteSpace(s)&&s.Length<=1800&&LiteralPercent(s)&&s.Any(char.IsLetter)&&s.IndexOfAny(new[]{'\0','\\','<','>','{','}' ,'$'})<0&&!s.Any(c=>char.IsControl(c)&&c!='\r'&&c!='\n'&&c!='\t')&&!Regex.IsMatch(s.Trim(),@"^[A-Za-z0-9_.-]+(?:[/_][A-Za-z0-9_.-]+)+$")&&!s.StartsWith("http",StringComparison.OrdinalIgnoreCase);}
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
 static readonly Regex Tags=new Regex(@"<CLT=(?:[0-9]{1,3}|font[A-Za-z]+|clt[A-Za-z]+|type[A-Za-z]+|size[0-9]+(?:\.[0-9]+)?)>|<PAD=[^<>\r\n]{1,32}>|<DIG=[^<>\r\n]{1,32}>",RegexOptions.CultureInvariant);
 public static bool TryMarkup(string source,out string[] parts){
  parts=null;if(string.IsNullOrEmpty(source)||source.Length>4096||!source.Contains("<"))return false;
  var result=new List<string>();int i=0;foreach(Match m in Tags.Matches(source)){
   var plain=source.Substring(i,m.Index-i);if(plain.Contains("<")||plain.Contains(">"))return false;result.Add(plain);result.Add(m.Value);i=m.Index+m.Length;
  }
  var rest=source.Substring(i);if(i==0||rest.Contains("<")||rest.Contains(">"))return false;result.Add(rest);parts=result.ToArray();return true;
 }
 public static bool RebuildSafe(IList<int> codes,IList<float> pos,IList<int> colors,string translated,out List<int> nc,out List<float> np,out List<int> nv){
  nc=null;np=null;nv=null;if(codes==null||pos==null||colors==null||codes.Any(c=>c<0||c>65535))return false;
  string source=new string(codes.Select(c=>(char)c).ToArray());
  if(!TryMarkup(source,out var from))return Rebuild(codes,pos,colors,translated,out nc,out np,out nv);
  if(!TryMarkup(translated,out var to)||from.Length!=to.Length)return false;
  // CLT is consumed by the native renderer without consuming vertices.
  // Button/icon commands are preserved in the resources, not reflowed.
  if(from.Where((p,i)=>i%2==1).Any(p=>!p.StartsWith("<CLT=",StringComparison.Ordinal)))return false;
  int glyphs=from.Where((p,i)=>i%2==0).Sum(p=>p.Count(c=>c!='\n'));
  if(pos.Count!=glyphs*4||colors.Count!=glyphs*2)return false;
  var cc=new List<int>();var pp=new List<float>();var vv=new List<int>();int at=0;
  for(int i=0;i<from.Length;i++){
   if(i%2==1){if(from[i]!=to[i])return false;cc.AddRange(from[i].Select(c=>(int)c));continue;}
   var a=from[i];var b=to[i];int n=a.Count(c=>c!='\n');
   var pc=pos.Skip(at*4).Take(n*4).ToList();var vc=colors.Skip(at*2).Take(n*2).ToList();at+=n;
   if(a==b){cc.AddRange(a.Select(c=>(int)c));pp.AddRange(pc);vv.AddRange(vc);continue;}
   if(!Rebuild(a.Select(c=>(int)c).ToList(),pc,vc,b,out var c1,out var p1,out var v1))return false;
   cc.AddRange(c1);pp.AddRange(p1);vv.AddRange(v1);
  }
  nc=cc;np=pp;nv=vv;return true;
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

