using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;

namespace UnityRA.R18 {
public static partial class Specialized {
 static int adapted,fontLinks;
 static readonly HashSet<string> reportedShapes=new HashSet<string>();
 static readonly Regex Look=new Regex(@"<CLT=(?:[0-9]{1,3}|font[A-Za-z]+|clt[A-Za-z]+|type[A-Za-z]+|size[0-9]+(?:\.[0-9]+)?)>",RegexOptions.CultureInvariant);
 static void TraceShape(string reason,string src,int p,int v){
  if(reportedShapes.Count>=24)return;
  string shape=reason+" letras="+src.Length+" lf="+src.Count(c=>c=='\n')+" pos="+p+" colores="+v;
  if(reportedShapes.Add(shape))Report(shape);
 }
 // All units below are normalized to the cap height of the actual TMP font.
 // Bearings are relative to the baseline, not the previous character's box.
 sealed class Ink {
  public float W,H,X,Y,Advance;
  public Ink(float w,float h,float x,float y,float a){W=w;H=h;X=x;Y=y;Advance=a;}
  public Ink Scale(float f){return new Ink(W*f,H*f,X*f,Y*f,Advance*f);}
 }
 static Ink ReadInk(object asset,char c){
  var dict=Prop(asset,"characterLookupTable") as IDictionary;
  if(dict==null||!dict.Contains((uint)c))return null;
  object character=dict[(uint)c];
  var glyph=Prop(character,"glyph")??Field(character,"m_Glyph");
  var m=Prop(glyph,"metrics")??Field(glyph,"m_Metrics");
  if(m==null)return null;
  float w=Convert.ToSingle(Prop(m,"width")),h=Convert.ToSingle(Prop(m,"height"));
  float x=Convert.ToSingle(Prop(m,"horizontalBearingX")),y=Convert.ToSingle(Prop(m,"horizontalBearingY"));
  float a=Convert.ToSingle(Prop(m,"horizontalAdvance"));
  if(!Finite(w)||!Finite(h)||!Finite(x)||!Finite(y)||!Finite(a)||a<0)return null;
  if(!char.IsWhiteSpace(c)&&(w<=0||h<=0))return null;
  return new Ink(w,h,x,y,a);
 }
 sealed class Face {
  public object Asset; public float Unit;
  public Dictionary<char,Ink> Memo=new Dictionary<char,Ink>();
  public Face(object a){
   Asset=a;Unit=Cap(a);
  }
  static float Cap(object asset){
   foreach(char c in "HMATEx"){
    var m=ReadInk(asset,c);if(m!=null&&m.H>0)return m.H;
   }
   return 0;
  }
  public Ink Get(char c){
   if(Memo.TryGetValue(c,out var found))return found;
   var glyph=ReadInk(Asset,c);float unit=Unit;
   if(glyph==null&&Prop(Asset,"fallbackFontAssetTable") is IList more){
    foreach(object f in more){
     if(f==null)continue;glyph=ReadInk(f,c);
     if(glyph!=null){unit=Cap(f);break;}
    }
   }
   if(glyph!=null&&unit>.001f)return Memo[c]=glyph.Scale(1f/unit);
   if(c==' ')return new Ink(0,0,0,0,.38f);
   return null;
  }
 }
 static object fontManager;
 static readonly Dictionary<object,Face> faces=new Dictionary<object,Face>();
 static Face ResolveFace(object msg,int number){
  object fm=fontManager;
  if(fm==null)return null;
  var fonts=Field(msg,"Fonts") as IList;
  var items=Field(fm,"proFont_") as IDictionary;
  object asset=null;
  if(fonts!=null&&number>=0&&number<fonts.Count&&items!=null){
   var codes=Field(fonts[number],"FontName") as IList;
   if(codes!=null&&codes.Count<=512){
    var n=new StringBuilder();foreach(object c in codes)n.Append(Convert.ToChar(c));
    string key=n.ToString();
    if(items.Contains(key))asset=Field(items[key],"fontAsset");
   }
  }
  if(asset==null){
   var get=fm.GetType().GetMethods(All).FirstOrDefault(m=>m.Name=="GetFontData"&&m.GetParameters().Length==2);
   if(get!=null){
    Type group=get.GetParameters()[0].ParameterType;
    asset=Field(get.Invoke(fm,new object[]{Activator.CreateInstance(group),number}),"fontAsset");
   }
  }
  if(asset==null)return null;
  if(faces.TryGetValue(asset,out var face))return face;
  if(faces.Count>64)faces.Clear();
  return faces[asset]=new Face(asset);
 }
 sealed class Line {
  public int First,Count;
  public float Left,Right,Base,Cap,Sign;
 }
 static float Median(List<float> x,float fallback){
  if(x.Count==0)return fallback;
  x.Sort();return x[x.Count/2];
 }
 static Line Measure(string s,int start,List<float> p,Face face){
  var sizes=new List<float>();var origins=new List<float>();var bases=new List<float>();
  float left=float.MaxValue,right=float.MinValue;int sign=0;
  for(int j=0;j<s.Length;j++){
   if(char.IsWhiteSpace(s[j]))continue;
   int i=(start+j)*4;
   float h=p[i+3]-p[i+1];
   if(Math.Abs(h)<.0001f||p[i+2]<=p[i])continue;
   sign+=Math.Sign(h);left=Math.Min(left,p[i]);right=Math.Max(right,p[i+2]);
   var ink=face.Get(s[j]);
   if(ink==null||ink.H<.34f)continue;
   sizes.Add(Math.Abs(h)/ink.H);
  }
  if(right<=left)return null;
  float unit=Median(sizes,0);if(unit<=0)return null;
  int dir=sign<0?-1:1;
  float x=0;
  for(int j=0;j<s.Length;j++){
   int i=(start+j)*4;var m=face.Get(s[j]);
   if(m==null)continue;
   if(!char.IsWhiteSpace(s[j])&&m.H>=.34f&&Math.Abs(p[i+3]-p[i+1])>.001f){
    bases.Add(p[i+1]+dir*m.Y*unit);
    origins.Add(p[i]-(x+m.X)*unit);
   }
   x+=m.Advance;
  }
  float preferred=Median(origins,left);
  return new Line{First=start,Count=s.Length,Base=Median(bases,0),Cap=unit,Sign=dir,
   Left=preferred>=left&&preferred-left<unit*.28f?preferred:left,Right=right};
 }
 sealed class Stamp {
  public char C;public Ink Box;
  public Stamp(char c,Ink b){C=c;Box=b;}
 }
 // When a build has stripped the extra font, compose marks in the same
 // native mesh using the existing alphabet. Leave unrecognized glyphs alone.
 static Stamp[] Shape(Face face,char c){
  var direct=face.Get(c);
  if(direct!=null)return new[]{new Stamp(c,direct)};
  if(c=='•'&&face.Get('.')!=null)return new[]{new Stamp('.',new Ink(.20f,.20f,.1f,.54f,.4f))};
  if(c=='¡'||c=='¿'){
   char symbol=c=='¡'?'!':'?';var m=face.Get(symbol);
   if(m==null)return null;
   return new[]{new Stamp(symbol,new Ink(-m.W,-m.H,m.X+m.W,.78f-m.H,m.Advance))};
  }
  if("áéíóúñüÁÉÍÓÚÑÜ".IndexOf(c)<0)return null;
  string decomp=c.ToString().Normalize(NormalizationForm.FormD);
  if(decomp.Length!=2)return null;
  char stem=decomp[0];
  if(stem=='i'&&face.Get('ı')!=null)stem='ı';
  var b=face.Get(stem);if(b==null)return null;
  float mid=b.X+b.W/2f,y=b.Y+.08f;
  var parts=new List<Stamp>{new Stamp(stem,b)};
  if(decomp[1]=='\u0308'){
   if(face.Get('.')==null)return null;
   foreach(float d in new[]{-.135f,.135f})parts.Add(new Stamp('.',new Ink(.11f,.11f,mid+d-.055f,y+.11f,0)));
  }else{
   string opts=decomp[1]=='\u0303'?"~":"´/'";
   char mark=opts.FirstOrDefault(k=>face.Get(k)!=null);
   if(mark==0&&decomp[1]=='\u0303'&&face.Get('-')!=null){
    parts.Add(new Stamp('-',new Ink(.24f,.075f,mid-.215f,y+.15f,0)));
    parts.Add(new Stamp('-',new Ink(.24f,.075f,mid-.025f,y+.10f,0)));
    return parts.ToArray();
   }
   if(mark==0)return null;
   float w=mark=='~'? 0.5f:.20f;
   parts.Add(new Stamp(mark,new Ink(w,.16f,mid-w/2f,y+.16f,0)));
  }
  return parts.ToArray();
 }
 static bool Typeset(Face face,string src,string value,List<float> pos,List<int> colors,
                 out List<int> codes,out List<float> dest,out List<int> tint){
  codes=new List<int>();dest=new List<float>();tint=new List<int>();
  string raw=Look.Replace(src,"").Replace("\r","");
  if(face==null||!TextPolicy.Natural(raw)||!TextPolicy.Natural(value)||value.Any(char.IsSurrogate)||
     pos.Count<4||pos.Count%4!=0||raw.Length>1800||!pos.All(Finite))return false;
  string[] from=raw.Split('\n');
  int n=raw.Length-from.Length+1;
  if(n<1||from.Length>32||pos.Count<4*n||colors.Count<2*n)return false;
  int at=0;
  var lines=new List<Line>();
  foreach(string s in from){
   var line=Measure(s,at,pos,face);
   if(line!=null)lines.Add(line);
   at+=s.Length;
  }
  if(lines.Count==0)return false;
  string[] output=TextPolicy.Reflow(value,lines.Count).Split('\n');
  if(output.Length>lines.Count)return false;
  var glyphs=new Dictionary<char,Stamp[]>();
  foreach(char c in output.SelectMany(x=>x).Distinct()){
   var parts=Shape(face,c);if(parts==null)return false;glyphs[c]=parts;
  }
  // One scale for the complete paragraph. Preserve the font aspect ratio.
  float cap=Median(lines.Select(l=>l.Cap).ToList(),0);
  float right=lines.Max(l=>l.Right);
  for(int i=0;i<output.Length;i++){
   var line=lines[i];string t=output[i];if(t.Length==0)return false;
   float width=0,edge=0;
   foreach(char c in t){
    var ink=glyphs[c][0].Box;
    edge=Math.Max(edge,width+ink.X+Math.Max(ink.W,0));width+=ink.Advance;
   }
   float limit=right;
   if(line.Left>=280&&line.Left<=440&&line.Base>760&&line.Base<1060&&right<1560&&cap>=14)
    limit=Math.Max(limit,1500);
   if(Math.Max(edge,width)<=0)return false;
   cap=Math.Min(cap,(limit-line.Left)/Math.Max(edge,width));
   if(i>0)cap=Math.Min(cap,Math.Abs(lines[i-1].Base-line.Base)/1.5f);
  }
  if(!Finite(cap)||cap<=0)return false;
  int charCount=output.Sum(s=>s.Length),placed=0,removed=0,tag=0;
  var marks=new List<KeyValuePair<int,string>>();
  foreach(Match m in Look.Matches(src)){
   int index=src.Substring(0,m.Index).Count(c=>c!='\n'&&c!='\r')-removed;
   marks.Add(new KeyValuePair<int,string>((index*charCount+n/2)/n,m.Value));removed+=m.Length;
  }
  for(int i=0;i<output.Length;i++){
   if(i>0)codes.Add(10);
   var line=lines[i];float pen=line.Left;string t=output[i];
   for(int j=0;j<t.Length;j++,placed++){
    while(tag<marks.Count&&marks[tag].Key<=placed)codes.AddRange(marks[tag++].Value.Select(c=>(int)c));
    var cluster=glyphs[t[j]];
    if(!char.IsWhiteSpace(t[j]))foreach(var g in cluster){
     var m=g.Box;float x=pen+m.X*cap,y=line.Base-line.Sign*m.Y*cap;
     float x1=x+m.W*cap,y1=y+line.Sign*m.H*cap;
     if(!Finite(x)||!Finite(x1)||!Finite(y)||!Finite(y1)||x==x1||y==y1)return false;
     int ix=2*(line.First+j*line.Count/t.Length);
     codes.Add(g.C);dest.Add(x);dest.Add(y);dest.Add(x1);dest.Add(y1);
     tint.Add(colors[ix]);tint.Add(colors[ix+1]);
    }
    pen+=cluster[0].Box.Advance*cap;
   }
  }
  while(tag<marks.Count)codes.AddRange(marks[tag++].Value.Select(c=>(int)c));
  return dest.Count>0&&dest.Count==2*tint.Count;
 }
 const string Spanish="áéíóúüñÁÉÍÓÚÜÑ¿¡";
 static object latin;
 static long nextFontCheck,nextFontBuild;
 static int lastFontCount=-1,fontsFailures;
 static bool Covers(object asset){
  var glyphs=Prop(asset,"characterLookupTable") as IDictionary;
  return glyphs!=null&&Spanish.All(c=>glyphs.Contains((uint)c));
 }
 static Type UnityType(string name){
  foreach(var assembly in AppDomain.CurrentDomain.GetAssemblies()){
   var type=assembly.GetType(name,false);if(type!=null)return type;
  }
  return null;
 }
 static void Retain(object obj){
  if(obj==null)return;
  var p=obj.GetType().GetProperty("hideFlags",All);
  if(p!=null&&p.CanWrite)p.SetValue(obj,Enum.Parse(p.PropertyType,"HideAndDontSave"),null);
 }
 static object MakeLatin(){
  var font=UnityType("UnityEngine.Font");var tmp=UnityType("TMPro.TMP_FontAsset");
  if(font==null||tmp==null)return null;
  var load=Method(font,"CreateDynamicFontFromOSFont",font,typeof(string[]),typeof(int));
  var build=Method(tmp,"CreateFontAsset",tmp,font);
  var add=Method(tmp,"TryAddCharacters",typeof(bool),typeof(string),typeof(bool));
  if(load==null||build==null||add==null)return null;
  var os=load.Invoke(null,new object[]{new[]{"Arial","Segoe UI","Tahoma"},64});
  if(os==null)return null;
  var asset=build.Invoke(null,new[]{os});if(asset==null)return null;
  add.Invoke(asset,new object[]{Spanish,false});
  var mat=Field(asset,"material")??Prop(asset,"material");
  var tex=Prop(asset,"atlasTexture");
  if(!Covers(asset)||mat==null||tex==null)return null;
  Retain(os);Retain(asset);Retain(mat);Retain(tex);
  return asset;
 }
 static bool LinkFont(object target,object extra){
  if(target==null||extra==null||ReferenceEquals(target,extra)||Covers(target)||!Covers(extra))return false;
  var p=target.GetType().GetProperty("fallbackFontAssetTable",All);if(p==null)return false;
  var list=p.GetValue(target,null) as IList;
  if(list==null){
   if(!p.CanWrite)return false;
   list=(IList)Activator.CreateInstance(p.PropertyType);p.SetValue(target,list,null);
  }
  if(list.Contains(extra)||list.Cast<object>().Any(f=>f!=null&&Covers(f)))return false;
  list.Add(extra);return true;
 }
 static object FindSpanish(){
  var tmp=UnityType("TMPro.TMP_FontAsset");
  if(tmp==null)return null;
  var candidates=new List<object>();
  try{
   var def=UnityType("TMPro.TMP_Settings")?.GetProperty("defaultFontAsset",All)?.GetValue(null,null);
   if(def!=null)candidates.Add(def);
  }catch{}
  var resources=UnityType("UnityEngine.Resources");
  try{
   var find=resources?.GetMethods(All).FirstOrDefault(m=>m.Name=="FindObjectsOfTypeAll"&&!m.IsGenericMethod&&m.GetParameters().Length==1&&m.GetParameters()[0].ParameterType==typeof(Type));
   if(find?.Invoke(null,new object[]{tmp}) is IEnumerable loaded)foreach(var item in loaded)if(item!=null)candidates.Add(item);
  }catch{}
  try{
   var load=resources?.GetMethods(All).FirstOrDefault(m=>m.Name=="Load"&&!m.IsGenericMethod&&m.GetParameters().Length==2&&m.GetParameters()[1].ParameterType==typeof(Type));
   var baked=load?.Invoke(null,new object[]{"Fonts & Materials/LiberationSans SDF",tmp});
   if(baked!=null)candidates.Add(baked);
  }catch{}
  foreach(var asset in candidates){
   try{
    if(Covers(asset)&&Prop(asset,"atlasTexture")!=null&&ReadInk(asset,'ñ')!=null){
     Report("Fuente ES del juego disponible");return asset;
    }
   }catch{}
  }
  return null;
 }
 public static void FontsPost(object __instance){
  if(disposed||__instance==null)return;
  try{
   fontManager=__instance;
   var dict=Field(__instance,"proFont_") as IDictionary;
   if(dict==null||dict.Count==0)return;
   long now=clock.ElapsedMilliseconds;
   if(lastFontCount==dict.Count&&now<nextFontCheck)return;
   lastFontCount=dict.Count;nextFontCheck=now+1200;
   var assets=new List<object>();
   foreach(object item in dict.Values){
    var font=Field(item,"fontAsset");if(font!=null&&!assets.Contains(font))assets.Add(font);
   }
   var dummy=Prop(Field(__instance,"DummyTextMeshPro"),"font");
   if(dummy!=null&&!assets.Contains(dummy))assets.Add(dummy);
   if(assets.Count==0)return;
   if(latin!=null&&!Covers(latin))latin=null;
   var full=assets.FirstOrDefault(Covers);
   if(full==null&&latin==null&&now>=nextFontBuild){
    nextFontBuild=now+12000;fontsFailures++;
    latin=FindSpanish();if(latin==null&&fontsFailures<=2)latin=MakeLatin();
    Report(latin!=null?"Fuente ES verificada":"ES por composicion de signos");
   }
   var extra=full??latin;
   if(extra==null)return;
   int links=0;
   foreach(object asset in assets)if(LinkFont(asset,extra)){fontLinks++;links++;}
   int available=assets.Count(a=>Covers(a)||(Prop(a,"fallbackFontAssetTable") as IList)?.Cast<object>().Any(f=>f!=null&&Covers(f))==true);
   if(links!=0)faces.Clear();
   if(links!=0||available!=fontCoverage)Report("Fuentes ES "+available+"/"+assets.Count+" enlaces "+links);
   fontCoverage=available;
  }catch(Exception e){if(fontsFailures<=4&&++fontWarnings<4)Report("Fuente ES "+e.GetType().Name);}
 }
 static int fontCoverage,fontWarnings;
}
}

