using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using UnityRA.R18;
partial class TestRuntime {
 class Metric {
  public float width{get;set;}public float height{get;set;}
  public float horizontalBearingX=>0;
  public float horizontalBearingY{get;set;}
  public float horizontalAdvance=>width+.12f;
 }
 class GlyphData{public Metric metrics{get;set;}}
 class Letter {public GlyphData glyph{get;set;}}
 class Asset {
  public Dictionary<uint,Letter> characterLookupTable{get;}=new Dictionary<uint,Letter>();
  public List<Asset> fallbackFontAssetTable{get;set;}
  public void Fill(string alphabet,float factor){
   foreach(char c in alphabet){
    float width="il!.,í".IndexOf(c)>=0? 0.18f:"MW".IndexOf(c)>=0? 0.98f:.62f;
    float height=c=='.'? 0.13f:char.IsUpper(c)||"íáéóúñ".Contains(c)?1f:.74f;
    characterLookupTable[c]=new Letter{glyph=new GlyphData{metrics=new Metric{width=factor*width,height=factor*height,horizontalBearingY=factor*height}}};
   }
  }
 }
 class Data {public Asset fontAsset;}
 class Fonts {
  public Dictionary<string,Data> proFont_=new Dictionary<string,Data>();
  public Data GetFontData(int group,int number)=>proFont_["primary"];
 }
 const string Spanish="áéíóúüñÁÉÍÓÚÜÑ¿¡";
 static void SetupFaces(){
  var original=new Asset();var other=new Asset();var fonts=new Fonts();
  string basic=string.Concat(Enumerable.Range(32,95).Select(i=>(char)i));
  original.Fill(basic,1);other.Fill(basic+Spanish,3);
  fonts.proFont_["primary"]=new Data{fontAsset=original};
  fonts.proFont_["backup"]=new Data{fontAsset=other};
  Specialized.FontsPost(fonts);
  Check(original.fallbackFontAssetTable?.Single()==other&&other.fallbackFontAssetTable==null,"link missing glyphs");
  Check(!(bool)Call("LinkFont",original,other),"duplicate fallback");
  Check(TextPolicy.Flat(Spanish.Normalize(NormalizationForm.FormD))==Spanish,"accent round trip");
 }
 static void TestAdaptive(Worker bridge){
  for(int i=0;i<160;i++){
   string line="We should leave "+i+" soon.\nCan you see the tower?";
   string tag=i%2==0?"<CLT=12>":"",end=tag.Length==0?"":"<CLT=1>";
   string dest="Mi. ¿Cuándo saldremos de aquí? ¡Mañana será un día magnífico! "+i;
   string key=TextPolicy.Flat(line);Call("Record",(object)new[]{line});
   var row=new NativeRow("",0);row.Codes=(tag+line+end).Select(c=>(int)c).ToList();
   float x=0,y=645;int sign=i%2==0?1:-1;
   foreach(char c in line){
    if(c=='\n'){y+=65;x=0;continue;}
    float height=c=='.'?3:char.IsUpper(c)?25:18.5f;
    row.Pos.AddRange(new float[]{x,y-height*sign,x+17,y});x+=18;
    row.Vcolor.Add(1);row.Vcolor.Add(2);
   }
   var frame=new Msg();frame.Texts.Add(row);object state=null;
   var prior=row.Codes;var pos=row.Pos;var tint=row.Vcolor;
   Specialized.NativeRenderPrefix(frame,ref state);Specialized.NativeRenderFinal(state,null);
   Call("Pump");bridge.answers[key]=dest.Normalize(NormalizationForm.FormD);
   Specialized.NativeRenderPrefix(frame,ref state);
   string value=string.Concat(row.Codes.Select(c=>(char)c));
   Check(value.StartsWith(tag)&&value.EndsWith(end)&&value.Contains("\n"),"tag or break");
   string plain=value.Substring(tag.Length,value.Length-tag.Length-end.Length);
   int n=plain.Count(c=>c!='\n');
   Check(plain.Replace("\n","")==dest.Replace(" ","")&&row.Pos.Count==n*4&&row.Vcolor.Count==n*2,"multiline geometry "+i);
   var p=row.Pos;
   Check(p.All(float.IsFinite)&&p.Min()>=0&&p.Max()<800,"line bounds");
   Check(p[2]-p[0]>4*(p[6]-p[4])&&Math.Abs(p[11]-p[9])<.18f*Math.Abs(p[3]-p[1]),"letter width and period height");
   Check(Math.Abs(p[3]-p[7])<.001f&&Math.Abs(p[3]-p[11])<.001f,"common baseline");
   Check(p[12]-p[10]>p[6]-p[4],"space advances without visible block");
   Specialized.NativeRenderFinal(state,null);
   Check(row.Codes==prior&&row.Pos==pos&&row.Vcolor==tint,"restore after render");
  }
  var bare=new Asset();bare.Fill(string.Concat(Enumerable.Range(32,95).Select(i=>(char)i)),1);
  var faceType=T.GetNestedType("Face",System.Reflection.BindingFlags.NonPublic);
  var plainFace=Activator.CreateInstance(faceType,new object[]{bare});
  foreach(char c in Spanish){
   Array stamps=(Array)Call("Shape",plainFace,c);
   Check(stamps!=null&&stamps.Length>=((c=='¿'||c=='¡')?1:2),"missing accent composition "+c);
  }
  Console.WriteLine("R22_SPANISH_COMPOSITION_WITH_ASCII_ONLY_OK");
  var raw="Long sentence with a final word";
  Call("Record",(object)new[]{raw});
  Check((bool)Call("IsRevealing",raw.Substring(0,17))&&!(bool)Call("IsRevealing",raw),"progressive capture");
  var face=Call("ResolveFace",new Msg(),0);
  object[] invalid={face,"Do not change.","No modificar.",new List<float>{0,1,float.NaN,3},new List<int>{1,2},null,null,null};
  Check(!(bool)Call("Typeset",invalid),"non-finite position");
  invalid[1]="<unknown>Continue";invalid[3]=new List<float>{1,2,3,4};
  Check(!(bool)Call("Typeset",invalid),"unknown control");
  Console.WriteLine("R22_160_NATIVE_FONT_METRICS_BASELINES_SPACES_NFC_OK");
 }
}
