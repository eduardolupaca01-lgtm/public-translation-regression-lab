// Independent local entry. Only signed-in user's DPAPI-bound registrations.
using System;
using System.IO;
using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;
using System.Windows.Forms;
using System.Linq;
class Entry {
    static void Check(bool ok) { if(!ok) throw new InvalidDataException(); }
    static string Hash(string file) {
        for(string dir=file; dir!=null; dir=Path.GetDirectoryName(dir))
            Check((File.GetAttributes(dir)&FileAttributes.ReparsePoint)==0);
        using(var f=File.OpenRead(file))
        using(var h=SHA256.Create())
            return BitConverter.ToString(h.ComputeHash(f)).Replace("-","").ToLowerInvariant();
    }
    [STAThread] static int Main() {
        try {
            string exe=Path.GetFullPath(Application.ExecutablePath);
            Check(new[]{"RenPy IA.exe","RPG IA.exe","Godot IA.exe","Unity IA.exe"}.Contains(Path.GetFileName(exe)));
            string local=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ConectarPiloto","entradas");
            string name=Path.GetFileNameWithoutExtension(exe);
            string rec=Path.Combine(local,Directory.GetParent(exe).Name+".cnr");
            Check(new FileInfo(rec).Length<1048576);
            string[] lines=Encoding.UTF8.GetString(ProtectedData.Unprotect(File.ReadAllBytes(rec),null,DataProtectionScope.CurrentUser)).Split('\n');
            Check(lines.Length>=4 && lines[0]=="CONECTAR-ENTRY-1");
            for(int i=1;i<lines.Length;i++){
                string[] field=lines[i].Split('\t');
                Check(field.Length==2 && Path.IsPathRooted(field[0]) && !field[0].StartsWith(@"\\"));
                Check(Hash(field[0])==field[1]);
            }
            Check(lines[1].Split('\t')[0]==exe);
            string target=lines[2].Split('\t')[0];
            Check(Path.GetExtension(target).ToLowerInvariant()==".exe" && target!=exe);
            var si=new ProcessStartInfo(target);
            si.UseShellExecute=false;
            si.WorkingDirectory=Path.GetDirectoryName(target);
            using(var child=Process.Start(si)){child.WaitForExit();return child.ExitCode;}
        } catch {
            MessageBox.Show("Revisa el juego y su instalación de IA en el Servidor. La entrada local ya no coincide con el registro.","Conectar",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            return 2;
        }
    }
}
