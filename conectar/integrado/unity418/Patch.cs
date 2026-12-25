using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;
class Patch {
 static void Main(string[] args){
  using var asm=AssemblyDefinition.ReadAssembly(args[0]);
  using var extension=AssemblyDefinition.ReadAssembly(args[1]);
  var mod=asm.MainModule;
  var type=mod.Types.Single(x=>x.FullName=="UnityRA.Native."+args[3]);
  var bridge=type.Fields.Single(x=>x.Name=="bridge"&&x.FieldType.FullName=="UnityRA.Native.LocalBridge");
  var helper=extension.MainModule.Types.Single(x=>x.FullName=="UnityRA.R18.Specialized");
  MethodReference Ref(string n)=>mod.ImportReference(helper.Methods.Single(x=>x.Name==n));
  var tick=type.Methods.Single(x=>x.Name=="Tick"&&x.Parameters.Count==0);
  var ctor=type.Methods.Single(x=>x.IsConstructor&&!x.IsStatic);
  var draw=type.Methods.Single(x=>x.Name==args[4]&&x.Parameters.Count==0);
  var dispose=type.Methods.Single(x=>x.Name=="Dispose"&&x.Parameters.Count==0);
  if(tick.ReturnType.FullName!="System.Void"||dispose.ReturnType.FullName!="System.Void"||draw.ReturnType.FullName!="System.Void")throw new Exception("adapter signature");
  var first=tick.Body.Instructions[0];var il=tick.Body.GetILProcessor();
  il.InsertBefore(first,il.Create(OpCodes.Ldarg_0));il.InsertBefore(first,il.Create(OpCodes.Ldfld,bridge));il.InsertBefore(first,il.Create(OpCodes.Call,Ref("Tick")));
  // Constructor early hook; insert before returns, retarget any branches to the new instructions.
  var ci=ctor.Body.GetILProcessor();
  foreach(var ret in ctor.Body.Instructions.Where(i=>i.OpCode==OpCodes.Ret).ToArray()){
    var load=ci.Create(OpCodes.Ldarg_0);ci.InsertBefore(ret,load);ci.InsertBefore(ret,ci.Create(OpCodes.Ldfld,bridge));ci.InsertBefore(ret,ci.Create(OpCodes.Call,Ref("Tick")));
    foreach(var ins in ctor.Body.Instructions){if(ins.Operand==ret)ins.Operand=load;}
  }
  // Use native HUD when the independent marker has not successfully created its window.
  var di=draw.Body.GetILProcessor();var orig=draw.Body.Instructions[0];
  di.InsertBefore(orig,di.Create(OpCodes.Call,Ref("UseHud")));di.InsertBefore(orig,di.Create(OpCodes.Brfalse,orig));di.InsertBefore(orig,di.Create(OpCodes.Ret));
  var dd=dispose.Body.GetILProcessor();dd.InsertBefore(dispose.Body.Instructions[0],dd.Create(OpCodes.Call,Ref("Stop")));
  asm.Write(args[2]);
  using var check=AssemblyDefinition.ReadAssembly(args[2]);
  var session=check.MainModule.Types.Single(x=>x.FullName==type.FullName);
  if(session.Methods.Single(x=>x.Name=="Tick").Body.Instructions.Count(i=>i.Operand is MethodReference mr&&mr.FullName.Contains("UnityRA.R18.Specialized::Tick"))!=1)throw new Exception("patch verify");
  Console.WriteLine("RA18_EXACT_ADAPTER_EXTENDED "+type.FullName);
 }
}
