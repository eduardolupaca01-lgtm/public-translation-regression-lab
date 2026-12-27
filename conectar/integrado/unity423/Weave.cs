using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;
class Weave {
 static void Main(string[] a){
  if(a.Length!=3)throw new Exception("args core helper output");
  using var core=ModuleDefinition.ReadModule(a[0]);using var helper=ModuleDefinition.ReadModule(a[1]);
  var ext=helper.Types.Single(x=>x.FullName=="UnityRA.R23.Native");
  MethodReference M(string n)=>core.ImportReference(ext.Methods.Single(x=>x.Name==n&&x.IsPublic));
  TypeDefinition T(string n)=>core.Types.Single(x=>x.FullName=="UnityRA.Native."+n);
  var session=T("Il2CppSession");var bridge=session.Fields.Single(x=>x.Name=="bridge");
  var tick=session.Methods.Single(x=>x.Name=="Tick");var il=tick.Body.GetILProcessor();var first=tick.Body.Instructions[0];
  il.InsertBefore(first,il.Create(OpCodes.Ldarg_0));il.InsertBefore(first,il.Create(OpCodes.Ldfld,bridge));il.InsertBefore(first,il.Create(OpCodes.Call,M("Tick")));
  var stop=session.Methods.Single(x=>x.Name=="Dispose");il=stop.Body.GetILProcessor();il.InsertBefore(stop.Body.Instructions[0],il.Create(OpCodes.Call,M("Stop")));
  var hud=T("HudView").Methods.Single(x=>x.Name=="Summary");il=hud.Body.GetILProcessor();
  foreach(var ret in hud.Body.Instructions.Where(x=>x.OpCode==OpCodes.Ret).ToArray()){ret.OpCode=OpCodes.Call;ret.Operand=M("Augment");il.InsertAfter(ret,il.Create(OpCodes.Ret));}
  var report=T("LocalBridge").Methods.Single(x=>x.Name=="Report"&&x.Parameters.Count==1);il=report.Body.GetILProcessor();first=report.Body.Instructions[0];il.InsertBefore(first,il.Create(OpCodes.Ldarg_1));il.InsertBefore(first,il.Create(OpCodes.Call,M("Stats")));
  int boot=0,title=0;
  foreach(var t in core.Types)foreach(var m in t.Methods.Where(m=>m.HasBody))foreach(var ins in m.Body.Instructions)
   if(ins.OpCode==OpCodes.Ldstr&&ins.Operand is string s){if(s.Contains("\"revision\":\"0.8.17\"")){ins.Operand=s.Replace("0.8.17","0.8.23");boot++;}else if(s.Contains("Unity R17 | F10")){ins.Operand=s.Replace("Unity R17 | F10","Unity R23 | F10");title++;}}
  if(boot!=1||title!=1)throw new Exception("R17 IL revision anchor "+boot+" "+title);
  core.Write(a[2]);using var verify=ModuleDefinition.ReadModule(a[2]);if(!verify.AssemblyReferences.Any(x=>x.Name=="UnityRA.R23"))throw new Exception("helper reference");
  Console.WriteLine("R23_CORE_WEAVE_OK");
 }
}
