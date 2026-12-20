using System;
using System.Drawing;
using System.Windows.Forms;
using System.Diagnostics;
using System.IO;
class Neutral {
    [STAThread] static int Main() {
        string child=Path.Combine(Application.StartupPath,"Sample.exe");
        if (File.Exists(child) && Path.GetFileName(Application.ExecutablePath)!="Sample.exe") {
            using(var p=Process.Start(child)){p.WaitForExit();return p.ExitCode;}
        }
        var w=new Form{Text="Prueba de registro",BackColor=Color.Navy,Size=new Size(540,320)};
        w.Controls.Add(new Label{Text="Conectar",ForeColor=Color.White,Left=25,Top=20});
        w.KeyPreview=true;
        w.KeyDown+=(s,e)=>{if(e.KeyCode==Keys.F10)w.Text="Diagnostic";};
        w.Shown+=(s,e)=>{w.Activate();};
        Application.Run(w);
        return 0;
    }
}
