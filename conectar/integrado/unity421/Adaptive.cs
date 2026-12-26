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
 // Native rows count LF and style directives in Codes but not as vertices.
 // A shorter colour stream can occur when the original font missed a glyph.
 // Keep only real quads, ignore padding and partition by hard breaks or X reset.
 static bool Fit(string src,string value,List<float> pos,List<int> colors,
                 out List<int> codes,out List<float> dest,out List<int> tint){
  codes=new List<int>();dest=new List<float>();tint=new List<int>();
  string raw=Look.Replace(src,"").Replace("\r","");
  if(!TextPolicy.Natural(raw)||!TextPolicy.Natural(value)||value.Any(char.IsSurrogate)||
     pos.Count<4||pos.Count%4!=0||colors.Count==0||raw.Length>1800||!pos.All(Finite))return false;
  var words=raw.Split('\n');
  int glyphs=raw.Length-words.Length+1;
  if(glyphs<1||words.Length>32)return false;
  int total=pos.Count/4;
  bool blankLF=words.Length>1&&total>=raw.Length;
  if(blankLF){
   int at=0;
   for(int i=0;i<words.Length-1;i++){
    at+=words[i].Length;
    if(pos[4*at+2]!=pos[4*at]&&pos[4*at+1]!=pos[4*at+3]){blankLF=false;break;}
    at++;
   }
  }
  var lines=new List<List<int>>();int start=0,consumed=0;
  foreach(var word in words){
   int n=word.Length;
   int stop=total>=glyphs?Math.Min(total,start+n):(consumed+n)*total/glyphs;
   var line=new List<int>();
   for(int j=start;j<stop;j++){
    int a=j*4;
    if(pos[a]==pos[a+2]||pos[a+1]==pos[a+3])continue;
    if(line.Count>0){
     int q=line[line.Count-1]*4;
     float h=Math.Abs(pos[q+3]-pos[q+1]);
     float dy=Math.Abs((pos[a+1]+pos[a+3]-pos[q+1]-pos[q+3])*.5f);
     if(pos[a]<pos[q]-h*.35f&&dy>h*.35f){lines.Add(line);line=new List<int>();}
    }
    line.Add(j);
   }
   if(line.Count>0)lines.Add(line);
   consumed+=n;start=stop+(blankLF?1:0);
  }
  if(lines.Count==0||lines.Count>32)return false;
  string[] output=TextPolicy.Reflow(value,lines.Count).Split('\n');
  if(output.Length>lines.Count)return false;
  // Preserve native look changes. Map them to visible glyph indices without
  // inserting a vertex for a formatting command or sending it to the model.
  int count=output.Sum(x=>x.Length),placed=0,tag=0,removed=0;
  if(count==0)return false;
  var marks=new List<KeyValuePair<int,string>>();
  foreach(Match m in Look.Matches(src)){
   int index=src.Substring(0,m.Index).Count(c=>c!='\n'&&c!='\r')-removed;
   marks.Add(new KeyValuePair<int,string>((index*count+glyphs/2)/glyphs,m.Value));
   removed+=m.Length;
  }
  for(int i=0;i<output.Length;i++){
   var line=lines[i];string phrase=output[i];
   if(phrase.Length==0)return false;
   float x0=line.Min(k=>Math.Min(pos[4*k],pos[4*k+2]));
   float x1=line.Max(k=>Math.Max(pos[4*k],pos[4*k+2]));
   if(x1-x0<=0)return false;
   float step=(x1-x0)/Math.Max(line.Count,phrase.Length);
   if(i!=0)codes.Add(10);
   for(int j=0;j<phrase.Length;j++){
    while(tag<marks.Count&&marks[tag].Key<=placed)codes.AddRange(marks[tag++].Value.Select(c=>(int)c));
    int q=line[j*line.Count/phrase.Length];float x=x0+j*step;
    bool flip=pos[4*q+2]<pos[4*q];
    dest.Add(flip?x+step:x);dest.Add(pos[4*q+1]);dest.Add(flip?x:x+step);dest.Add(pos[4*q+3]);
    int k=colors.Count==total?q:Math.Min(2*q,Math.Max(0,colors.Count-2));
    tint.Add(colors[k]);tint.Add(colors.Count==total?colors[k]:colors[Math.Min(k+1,colors.Count-1)]);
    codes.Add(phrase[j]);placed++;
   }
  }
  while(tag<marks.Count)codes.AddRange(marks[tag++].Value.Select(c=>(int)c));
  return placed==count&&dest.Count==4*count&&tint.Count==2*count&&dest.All(Finite);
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
 public static void FontsPost(object __instance){
  if(disposed||__instance==null)return;
  try{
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
   var full=assets.FirstOrDefault(Covers);
   if(full==null&&latin==null&&now>=nextFontBuild&&fontsFailures<4){
    nextFontBuild=now+12000;fontsFailures++;
    latin=MakeLatin();
    Report(latin!=null?"Fuente dinamica ES verificada":"Fuente dinamica ES no disponible");
   }
   var extra=full??latin;
   if(extra==null)return;
   int links=0;
   foreach(object asset in assets)if(LinkFont(asset,extra)){fontLinks++;links++;}
   int available=assets.Count(a=>Covers(a)||(Prop(a,"fallbackFontAssetTable") as IList)?.Cast<object>().Any(f=>f!=null&&Covers(f))==true);
   if(links!=0||available!=fontCoverage)Report("Fuentes ES "+available+"/"+assets.Count+" enlaces "+links);
   fontCoverage=available;
  }catch(Exception e){if(fontsFailures<=4&&++fontWarnings<4)Report("Fuente ES "+e.GetType().Name);}
 }
 static int fontCoverage,fontWarnings;
}
}
