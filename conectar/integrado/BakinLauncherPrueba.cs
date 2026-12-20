using System;
using System.IO;
using System.Diagnostics;
namespace PruebaHost {
 public static class Lanzador {
  public static int Main(){
   // Misma relación lanzador -> reproductor; no variables APPDOMAIN_MANAGER ni IA_BAKIN_SESSION.
   Environment.SetEnvironmentVariable("APPDOMAIN_MANAGER_ASM",null);
   Environment.SetEnvironmentVariable("APPDOMAIN_MANAGER_TYPE",null);
   Environment.SetEnvironmentVariable("IA_BAKIN_SESSION",null);
   var p=Process.Start(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"data","bakinplayer.exe"),"/Dic");
   p.WaitForExit();return p.ExitCode;
  }
 }
}
