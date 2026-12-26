using System;
using System.Linq;
using System.Collections.Generic;
using UnityRA.R18;
public static class TestPolicy {
 public static void Run(){
  if(TextPolicy.Flat("A test\r\n sentence.")!="A test sentence.")throw new Exception("normalization");
  if(TextPolicy.Reflow("Esta es una prueba para la escena de hoy.",2).Count(x=>x=='\n')!=1)throw new Exception("reflow");
  if(TextPolicy.Natural("file_name/path")||TextPolicy.Natural("<color>Test</color>"))throw new Exception("technical");
  if(!TextPolicy.Natural("At 30% the door opens.")||!TextPolicy.Natural("Al 30 % se abre la puerta.")||TextPolicy.Natural("Rate %d")||TextPolicy.Natural("Code %0")||TextPolicy.Natural("Value %s")||TextPolicy.SameRates("Gain 40%.","Ganas 45 %.")||!TextPolicy.SameRates("Gain 40%.","Ganas 40 %."))throw new Exception("percent and command policy");
  var source="A sample line";var codes=source.Select(c=>(int)c).ToList();var pos=new List<float>();var colors=new List<int>();
  for(int n=0;n<source.Length;n++){pos.Add(n*100);pos.Add(200);pos.Add(n*100+100);pos.Add(300);colors.Add(1);colors.Add(2);}
  string dest="Una frase de muestra";
  if(!TextPolicy.Rebuild(codes,pos,colors,dest,out var cc,out var pp,out var cv)||new string(cc.Select(x=>(char)x).ToArray())!=dest||pp.Count!=cc.Count*4||cv.Count!=cc.Count*2||pp.Max()>pos.Max()||codes.Count!=source.Length)throw new Exception("native geometry");
  colors[2]=99;if(TextPolicy.Rebuild(codes,pos,colors,dest,out _,out _,out _))throw new Exception("color control must be protected");
  colors[2]=1;pos.RemoveAt(0);if(TextPolicy.Rebuild(codes,pos,colors,dest,out _,out _,out _))throw new Exception("malformed geometry");
  pos.Insert(0,0f);
  var tags=("<CLT=cltMIND>"+source+"<CLT=cltNORMAL>").Select(c=>(int)c).ToList();
  if(!TextPolicy.TryMarkup("<CLT=cltMIND>Example<CLT=cltNORMAL>",out var parts)||parts.Length!=5||TextPolicy.TryMarkup("<unknown>Example",out _))throw new Exception("tag schema");
  if(!TextPolicy.RebuildSafe(tags,pos,colors,"<CLT=cltMIND>"+dest+"<CLT=cltNORMAL>",out var tagged,out _,out _)||new string(tagged.Select(c=>(char)c).ToArray())!="<CLT=cltMIND>"+dest+"<CLT=cltNORMAL>")throw new Exception("tag preservation");
  if(TextPolicy.RebuildSafe(tags,pos,colors,"<CLT=cltNORMAL>"+dest+"<CLT=cltNORMAL>",out _,out _,out _))throw new Exception("changed tag");
  Console.WriteLine("R21_NORMALIZATION_NATIVE_GEOMETRY_TESTS_OK");
 }
}

