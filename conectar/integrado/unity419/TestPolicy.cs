using System;
using System.Linq;
using System.Collections.Generic;
using UnityRA.R18;
public static class TestPolicy {
 public static void Run(){
  if(TextPolicy.Flat("A test\r\n sentence.")!="A test sentence.")throw new Exception("normalization");
  if(TextPolicy.Reflow("Esta es una prueba para la escena de hoy.",2).Count(x=>x=='\n')!=1)throw new Exception("reflow");
  if(TextPolicy.Natural("file_name/path")||TextPolicy.Natural("<color>Test</color>"))throw new Exception("technical");
  var source="A sample line";var codes=source.Select(c=>(int)c).ToList();var pos=new List<float>();var colors=new List<int>();
  for(int n=0;n<source.Length;n++){pos.Add(n*100);pos.Add(200);pos.Add(n*100+100);pos.Add(300);colors.Add(1);colors.Add(2);}
  string dest="Una frase de muestra";
  if(!TextPolicy.Rebuild(codes,pos,colors,dest,out var cc,out var pp,out var cv)||new string(cc.Select(x=>(char)x).ToArray())!=dest||pp.Count!=cc.Count*4||cv.Count!=cc.Count*2||pp.Max()>pos.Max()||codes.Count!=source.Length)throw new Exception("native geometry");
  colors[2]=99;if(TextPolicy.Rebuild(codes,pos,colors,dest,out _,out _,out _))throw new Exception("color control must be protected");
  colors[2]=1;pos.RemoveAt(0);if(TextPolicy.Rebuild(codes,pos,colors,dest,out _,out _,out _))throw new Exception("malformed geometry");
  Console.WriteLine("R19_NORMALIZATION_NATIVE_GEOMETRY_TESTS_OK");
 }
}
