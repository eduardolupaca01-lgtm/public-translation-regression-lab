using System;
using System.IO;
using System.Diagnostics;
using System.IO.Compression;
namespace PruebaHost {
 public static class Lanzador {
  public static int Main(){
   // Misma relación lanzador -> reproductor; no variables APPDOMAIN_MANAGER ni IA_BAKIN_SESSION.
   Environment.SetEnvironmentVariable("APPDOMAIN_MANAGER_ASM",null);
   Environment.SetEnvironmentVariable("APPDOMAIN_MANAGER_TYPE",null);
   Environment.SetEnvironmentVariable("IA_BAKIN_SESSION",null);
   string data=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"data"),player=Path.Combine(data,"bakinplayer.exe");
   if(!File.Exists(player)){
     using(var z=ZipFile.OpenRead(Path.Combine(data,"bakinplayer.pak"))){
       var member=z.GetEntry("bakinplayer.exe");if(member==null)return 6;
       member.ExtractToFile(player);
     }
   }
   var p=Process.Start(player,"/Dic");
   p.WaitForExit();return p.ExitCode;
  }
 }
}
