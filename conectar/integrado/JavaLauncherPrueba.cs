using System;
using System.IO;
using System.Diagnostics;
namespace NeutralJavaFixture {
  public class Launch {
    public static int Main(){
      string root=AppDomain.CurrentDomain.BaseDirectory;
      string java=Path.Combine(Environment.GetEnvironmentVariable("JAVA_HOME"),"bin","javaw.exe");
      var s=new ProcessStartInfo(java,"-jar \""+Path.Combine(root,"NeutralJava.jar")+"\" --window");
      s.UseShellExecute=false;s.WorkingDirectory=root;
      var p=Process.Start(s);p.WaitForExit();return p.ExitCode;
    }
  }
}
