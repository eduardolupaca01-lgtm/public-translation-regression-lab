using System;
using System.Linq;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using System.Text;
namespace UnityRA.R18 {
public static partial class Specialized {
 sealed class Row {
  public object Obj;public FieldInfo C,P,V,T;public int Font,Mode;public string Text;
  public List<float> Pos;public List<int> Color;public IList Items;
 }
 static string Decode(IEnumerable<int> codes){
  if(codes==null)return null;
  var sb=new StringBuilder();
  foreach(int c in codes){
   if(c==0||c==13||c==0xfeff||c==0x200b)continue;
   if(c<32&&c!=10&&c!=9||c>65535||c>=0xd800&&c<=0xdfff||sb.Length>=1800)return null;
   sb.Append((char)c);
  }
  return sb.ToString();
 }
 static object Field(object o,string n){return o?.GetType().GetField(n,All)?.GetValue(o);}
 static Row ParseRow(object o,bool sprite){
  if(o==null)return null;
  var t=o.GetType();var r=new Row{Obj=o,C=t.GetField("Codes",All),P=t.GetField("Pos",All),V=t.GetField("Vcolor",All),T=t.GetField("Texts",All),Font=(int)(Field(o,"FontNo")??0),Mode=(int)(Field(o,"Mode")??0)};
  if(r.C?.FieldType!=typeof(List<int>))return null;
  var raw=r.C.GetValue(o) as List<int>;r.Text=Decode(raw);
  if(sprite){
   r.Items=r.T?.GetValue(o) as IList;
   if(r.Items==null||r.Items.Count==0||r.Items.Count>1800)return null;
   var codes=new List<int>();r.Pos=new List<float>();r.Color=new List<int>();
   foreach(var glyph in r.Items){
    if(!(Field(glyph,"Code") is int c))return null;
    codes.Add(c);var pos=Field(glyph,"Pos") as List<float>;
    if(pos==null||pos.Count!=8||pos.Any(v=>float.IsNaN(v)||float.IsInfinity(v)))return null;
    var xs=new[]{pos[0],pos[2],pos[4],pos[6]};var ys=new[]{pos[1],pos[3],pos[5],pos[7]};
    r.Pos.AddRange(new[]{xs.Min(),ys.Min(),xs.Max(),ys.Max()});r.Color.Add(1);r.Color.Add(1);
   }
   r.Text=Decode(codes);
  }else{
   r.Pos=r.P?.GetValue(o) as List<float>;r.Color=r.V?.GetValue(o) as List<int>;
   if(r.Pos==null||r.Pos.Count==0||r.Color==null)return null;
  }
  if(string.IsNullOrEmpty(r.Text))return null;
  if(r.Text.Length==1)letters++;
  return r;
 }
 // Only join neighboring fragments when a complete matching catalog entry exists.
 static bool Beside(Row a,Row b){
  if(a.Font!=b.Font||a.Mode!=b.Mode||a.Pos.Count<4||b.Pos.Count<4)return false;
  int i=a.Pos.Count-4;float h=Math.Max(0.00001f,Math.Abs(a.Pos[i+3]-a.Pos[i+1]));
  float gap=b.Pos[0]-a.Pos[i+2],dy=Math.Abs(b.Pos[1]-a.Pos[i+1]);
  return dy<=h*.55f&&gap>=-h*.8f&&gap<h*2.4f||dy>h*.55f&&dy<h*2.1f&&b.Pos[0]<a.Pos[i+2];
 }
 static int Join(List<Row> all,int at,out string source){
  var first=all[at];source=first.Text;
  if(known.ContainsKey(Clean(source))||source.Length>200||source.Contains("<"))return 1;
  int best=1;var sb=new StringBuilder(source);
  for(int i=at+1;i<Math.Min(at+256,all.Count)&&sb.Length<1000;i++){
   var x=all[i];if(x==null||x.Text.Contains("<")||!Beside(all[i-1],x))break;
   sb.Append(x.Text);string key=Clean(sb.ToString());
   if(key.Length>1&&known.ContainsKey(Canonical(key))){best=i-at+1;source=sb.ToString();}
  }
  return best;
 }
 static bool Finite(float x){return !float.IsNaN(x)&&!float.IsInfinity(x)&&Math.Abs(x)<1000000;}
 // Map the replacement onto the original line envelopes. Keep the original
 // vertical direction, color pairs and per-character style at the sampled index.
 static bool Layout(List<float> pos,List<int> color,string output,out List<int> codes,out List<float> pp,out List<int> vv,out List<int> map){
  codes=new List<int>();pp=new List<float>();vv=new List<int>();map=new List<int>();
  if(pos.Count%4!=0||color.Count*2!=pos.Count||pos.Count<4||!pos.All(Finite)||!Valid(TextPolicy.Flat(output)))return false;
  int n=pos.Count/4;var lines=new List<int>{0};
  for(int i=1;i<n;i++){
   int p=i*4;float h=Math.Abs(pos[p-1]-pos[p-3]);
   if(Math.Abs(pos[p+1]-pos[p-3])>Math.Max(.00001f,h*.65f)||pos[p]<pos[p-4]-h*.45f)lines.Add(i);
  }
  if(lines.Count>12)return false;
  string[] outLines=TextPolicy.Reflow(output,lines.Count).Split('\n');if(outLines.Length!=lines.Count)return false;
  lines.Add(n);
  for(int l=0;l<outLines.Length;l++){
   int from=lines[l],to=lines[l+1];float start=pos[from*4],end=pos[(to-1)*4+2];
   var s=outLines[l];if(s.Length<1||s.Length>Math.Max(6,3*(to-from))||end<=start||s.Any(char.IsSurrogate))return false;
   if(l>0)codes.Add(10);
   float step=(end-start)/Math.Max(s.Length,to-from);
   for(int j=0;j<s.Length;j++){
    int ix=from+j*(to-from)/s.Length;float left=start+step*j;
    codes.Add(s[j]);map.Add(ix);pp.Add(left);pp.Add(pos[ix*4+1]);pp.Add(left+step);pp.Add(pos[ix*4+3]);
    vv.Add(color[ix*2]);vv.Add(color[ix*2+1]);
   }
  }
  return true;
 }
 static readonly MethodInfo clone=typeof(object).GetMethod("MemberwiseClone",BindingFlags.NonPublic|BindingFlags.Instance);
 static bool Sprite(List<Row> rows,List<Swap> swaps,string output){
  var r=rows[0];if((r.Mode&1)!=0)return false;
  var items=rows.SelectMany(z=>z.Items.Cast<object>()).ToArray();
  var pos=rows.SelectMany(z=>z.Pos).ToList();var colors=rows.SelectMany(z=>z.Color).ToList();
  if(!Layout(pos,colors,output,out var codes,out var pp,out _,out var map))return false;
  var next=(IList)Activator.CreateInstance(r.T.FieldType);
  var symbols=codes.Where(c=>c!=10).ToList();
  for(int j=0;j<map.Count;j++){
   int ix=map[j];var glyph=clone.Invoke(items[ix],null);var offsets=new List<float>((List<float>)Field(glyph,"Pos"));
   float a=pos[ix*4],width=pos[ix*4+2]-a;
   if(width<=0)return false;
   for(int k=0;k<8;k+=2)offsets[k]=pp[j*4]+(offsets[k]-a)/width*(pp[j*4+2]-pp[j*4]);
   glyph.GetType().GetField("Code",All).SetValue(glyph,symbols[j]);glyph.GetType().GetField("Pos",All).SetValue(glyph,offsets);
   next.Add(glyph);
  }
  foreach(var x in rows)SwapFields(swaps,x.Obj,new[]{x.C,x.T},new object[]{x==r?codes:new List<int>(),x==r?next:Activator.CreateInstance(x.T.FieldType)});
  spriteWrites++;return true;
 }
 static bool Native(object msg,List<Row> rows,List<Swap> swaps,string src,string output){
  var r=rows[0];var pos=rows.SelectMany(z=>z.Pos).ToList();var colors=rows.SelectMany(z=>z.Color).ToList();
  var face=ResolveFace(msg,r.Font);
  if(!Typeset(face,src,output,pos,colors,out var nc,out var np,out var nv)){
   TraceShape(face==null?"Sin fuente":"Conservado",src,pos.Count,colors.Count);return false;
  }
  adapted++;TraceShape("Compuesto",src,pos.Count,colors.Count);
  foreach(var x in rows)SwapFields(swaps,x.Obj,new[]{x.C,x.P,x.V},new object[]{x==r?nc:new List<int>(),x==r?np:new List<float>(),x==r?nv:new List<int>()});
  rowWrites++;return true;
 }
 static void Render(object msg,bool sprite,ref object state){
  var swaps=new List<Swap>();state=swaps;
  try{
   var raw=Field(msg,sprite?"Spritetexts":"Texts") as IList;if(raw==null||raw.Count>4096)return;
   var all=new List<Row>();
   foreach(object row in raw){var x=ParseRow(row,sprite);if(x==null)unreadableRows++;all.Add(x);}
   for(int k=0;k<all.Count;){
    var r=all[k];if(r==null){k++;continue;}
    int count=Join(all,k,out string src);int at=k;k+=count;
    if(count>1)grouped++;
    string plain=Canonical(Clean(src));
    if(!Valid(plain)||plain.Length<2){invalid++;continue;}
    if(!known.ContainsKey(plain)&&!TextPolicy.TryMarkup(src,out _)&&
       (plain.Length<4||System.Text.RegularExpressions.Regex.IsMatch(plain,@"^[A-Z][a-z]+(?: [A-Z][a-z]+)?$"))){invalid++;continue;}
    if(!sprite&&!known.ContainsKey(plain)&&IsRevealing(plain))continue;
    string request=sprite?src:Look.Replace(src,"");
    string output=Translate(request);if(output==request)continue;
    var rows=all.GetRange(at,count);
    if(sprite?Sprite(rows,swaps,output):Native(msg,rows,swaps,src,output))verified++;
    else {skipped++;applied--;}
   }
  }catch(Exception e){if(++errors<4)Report("Render "+e.GetType().Name);NativeRenderFinal(state,null);swaps.Clear();}
 }
 public static void NativeRenderPrefix(object __0,ref object __state){Render(__0,false,ref __state);}
 public static void SpriteRenderPrefix(object __0,ref object __state){Render(__0,true,ref __state);}
}
}

