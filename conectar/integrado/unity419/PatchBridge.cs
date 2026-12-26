using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;
class PatchBridge {
 static void Main(string[] args) {
  using var asm=AssemblyDefinition.ReadAssembly(args[0]);
  var t=asm.MainModule.Types.Single(x=>x.FullName=="UnityRA.Native.LocalBridge");
  var budget=asm.MainModule.Types.Single(x=>x.FullName=="UnityRA.Native.RecoveryBudget");
  void Exact(MethodDefinition m,int old,int next){
   var i=m.Body.Instructions.Single(x=>x.OpCode==OpCodes.Ldc_I4&&x.Operand is int v&&v==old);
   i.Operand=next;
  }
  // Only when the supervised worker exited and the original code classified
  // the failure as transient. No lock bypass, no process killing.
  var retry=budget.Methods.Single(x=>x.Name=="NextDelay");
  var cap=retry.Body.Instructions.Single(x=>x.OpCode==OpCodes.Ldc_I4_2);cap.OpCode=OpCodes.Ldc_I4_8;
  Exact(retry,1000,1500);
  Exact(t.Methods.Single(x=>x.Name=="Prepare"),7680,70000);
  Exact(t.Methods.Single(x=>x.Name=="Enqueue"),8192,72000);
  asm.Write(args[1]);
  Console.WriteLine("R19_RETRY_AND_BOUNDED_JOB_CAP_PATCH_OK");
 }
}
