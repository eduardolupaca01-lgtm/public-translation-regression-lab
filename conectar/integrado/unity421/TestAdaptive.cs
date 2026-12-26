using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using UnityRA.R18;
partial class TestRuntime {
 class Asset {
  public Dictionary<uint,string> characterLookupTable{get;}=new Dictionary<uint,string>();
  public List<Asset> fallbackFontAssetTable{get;set;}
 }
 class Data {public Asset fontAsset;}
 class Fonts {public Dictionary<string,Data> proFont_=new Dictionary<string,Data>();}
 static void TestAdaptive(Worker bridge){
  string letters="áéíóúüñÁÉÍÓÚÜÑ¿¡";
  var original=new Asset();var other=new Asset();var fonts=new Fonts();
  foreach(var c in letters)other.characterLookupTable[(uint)c]=c.ToString();
  fonts.proFont_["primary"]=new Data{fontAsset=original};
  fonts.proFont_["backup"]=new Data{fontAsset=other};
  Specialized.FontsPost(fonts);
  Check(original.fallbackFontAssetTable?.Single()==other&&other.fallbackFontAssetTable==null,"link missing glyphs");
  Check(!(bool)Call("LinkFont",original,other),"duplicate fallback");
  Check(TextPolicy.Flat(letters.Normalize(NormalizationForm.FormD))==letters,"accent round trip");
  for(int i=0;i<160;i++){
   string line="We should leave "+i+" soon.\nCan you see the tower?";
   string tag=i%2==0?"<CLT=12>":"",end=tag.Length==0?"":"<CLT=1>";
   string dest="¿Cuándo saldremos de aquí? ¡Mañana será un día magnífico! "+i;
   string key=TextPolicy.Flat(line);Call("Record",(object)new[]{line});
   var row=new NativeRow("",0);row.Codes=(tag+line+end).Select(c=>(int)c).ToList();
   int x=0,y=700;
   foreach(char c in line){
    if(c=='\n'){y-=50;x=0;if(i%3==0)row.Pos.AddRange(new float[]{0,0,0,0});continue;}
    int top=y+(x%3)*5;
    row.Pos.AddRange(new float[]{x,top,x+17,top-36});x+=18;
    row.Vcolor.Add(x);if(i%4!=0)row.Vcolor.Add(-1);
   }
   row.Pos.AddRange(new float[]{0,0,0,0});
   var frame=new Msg();frame.Texts.Add(row);object state=null;
   var prior=row.Codes;var pos=row.Pos;var tint=row.Vcolor;
   Specialized.NativeRenderPrefix(frame,ref state);Specialized.NativeRenderFinal(state,null);
   Call("Pump");bridge.answers[key]=dest.Normalize(NormalizationForm.FormD);
   Specialized.NativeRenderPrefix(frame,ref state);
   string value=string.Concat(row.Codes.Select(c=>(char)c));
   Check(value.StartsWith(tag)&&value.EndsWith(end)&&value.Contains("\n"),"tag or break");
   string plain=value.Substring(tag.Length,value.Length-tag.Length-end.Length);
   int n=plain.Count(c=>c!='\n');
   Check(TextPolicy.Flat(plain)==dest&&row.Pos.Count==n*4&&row.Vcolor.Count==n*2,"multiline geometry "+i);
   Check(row.Pos.All(float.IsFinite)&&row.Pos.Min()>=0&&row.Pos.Max()<800,"line bounds");
   Specialized.NativeRenderFinal(state,null);
   Check(row.Codes==prior&&row.Pos==pos&&row.Vcolor==tint,"restore after render");
  }
  object[] invalid={"Do not change.","No modificar.",new List<float>{0,1,float.NaN,3},new List<int>{1,2},null,null,null};
  Check(!(bool)Call("Fit",invalid),"non-finite position");
  invalid[0]="<unknown>Continue";invalid[2]=new List<float>{1,2,3,4};
  Check(!(bool)Call("Fit",invalid),"unknown control");
  Console.WriteLine("R21_160_ROWS_MULTILINE_CLT_COLOR_PADDING_NFC_FONT_CHAIN_OK");
 }
}
