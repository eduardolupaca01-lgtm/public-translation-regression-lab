using System;
using System.Text;
using UnityRA.Native;
static class Fix11Contracts
{
 static void Need(bool v,string code){if(!v)throw new Exception("RA11_"+code);}
 static byte[] B(string v){return Encoding.UTF8.GetBytes(v);}
 public static void Run()
 {
  string code="IA_UNITY_RA_DEPLOYMENT_FILES";
  Need(StartupFailure.Parse(B("{\"schema\":\"ia-traductora-startup-v1\",\"code\":\""+code+"\"}"))==code,"startup_category");
  foreach(var raw in new[]{
   "{\"schema\":\"wrong\",\"code\":\""+code+"\"}",
   "{\"schema\":\"ia-traductora-startup-v1\",\"code\":\""+code+"\",\"code\":\"OTHER\"}",
   "{\"schema\":\"ia-traductora-startup-v1\",\"code\":\"C:\\\\private\\\\game\"}",
   "{\"schema\":\"ia-traductora-startup-v1\",\"code\":\"IA_SECRET\ntext\"}",
   "{\"schema\":\"ia-traductora-startup-v1\",\"code\":\""+code+"\",\"path\":\"private\"}",
   "[]","{}","null"})
   Need(StartupFailure.Parse(B(raw))=="IA_UNITY_RA_STARTUP_REPORT_INVALID","private_or_invalid_report");
  Need(StartupFailure.Parse(new byte[1025])=="IA_UNITY_RA_STARTUP_REPORT_INVALID","bounded_report");
  Need(StartupFailure.Permanent(code)&&!StartupFailure.Permanent("IA_UNITY_RA_WORKER_EXITED"),"restart_policy");
  var gate=new UsefulPreparation();
  var view=new HudView{Elapsed=2,Worker=new WorkerView{Connected=false,State="Error de inicio/conexion: "+code}};
  Need(!gate.Visible(view),"failure_is_not_loading");
  Console.WriteLine("RA11_EXACT_STARTUP_CODE_AND_FAILURE_WINDOW_PASS");
 }
}
