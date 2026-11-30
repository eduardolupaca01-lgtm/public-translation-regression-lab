// Owner-integrated worker lifetime. No injection, no game launching, no global process scan.
// The game's developer supplies the independently trusted approval and package-manifest pins.
using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text.RegularExpressions;

namespace Servidor.UnityR8 {
    public sealed class OwnedRuntime : IDisposable {
        readonly object gate=new object();
        static readonly Regex Pin=new Regex("^[a-f0-9]{64}$",RegexOptions.CultureInvariant);
        static readonly Regex Ready=new Regex("^\\{\"schema\":\"ia-unity-mailbox-v1\",\"port\":([0-9]{1,5}),\"token\":\"([a-f0-9]{64})\"\\}$",RegexOptions.CultureInvariant);
        Process child;int port;string token;bool closed,failed;
        public bool Failed {get{lock(gate)return failed;}}
        public bool TrySession(out int loopbackPort,out string sessionToken){
            lock(gate){loopbackPort=0;sessionToken=null;
                if(closed||failed||child==null||child.HasExited||port==0||token==null)return false;
                loopbackPort=port;sessionToken=token;return true;
            }
        }
        static bool SafeDirectory(string path) {
            if(!Directory.Exists(path))return false;
            var attrs=File.GetAttributes(path);return (attrs&FileAttributes.ReparsePoint)==0&&(attrs&FileAttributes.Directory)!=0;
        }
        static bool SafeFile(string path) {
            if(!File.Exists(path))return false;
            var attrs=File.GetAttributes(path);return (attrs&FileAttributes.ReparsePoint)==0&&(attrs&FileAttributes.Directory)==0;
        }
        public void Start(string gameExe,string approvalSha,string manifestSha){
            if(String.IsNullOrEmpty(gameExe)||gameExe.IndexOfAny(new char[]{'"','\r','\n','\0'})>=0||!Pin.IsMatch(approvalSha??"")||!Pin.IsMatch(manifestSha??""))throw new ArgumentException("owner session");
            string exe=Path.GetFullPath(gameExe);if(!SafeFile(exe)||!exe.EndsWith(".exe",StringComparison.OrdinalIgnoreCase))throw new IOException("game-exe");
            string root=Path.GetDirectoryName(exe);
            string side=Path.Combine(root,"IA Traductora");
            string local=Path.Combine(side,".local");
            string unity=Path.Combine(local,"Unity");
            string runtime=Path.Combine(unity,"r8-runtime");
            string worker=Path.Combine(runtime,"UnityRuntime.exe");
            foreach(string path in new string[]{root,side,local,unity,runtime})if(!SafeDirectory(path))throw new IOException("owned-runtime-path");
            if(!SafeFile(worker))throw new IOException("owned-runtime");
            // PyInstaller transient extraction stays under the game folder.
            string temp=Path.Combine(unity,"r8-temp");
            if(!Directory.Exists(temp))Directory.CreateDirectory(temp);
            if(!SafeDirectory(temp))throw new IOException("owned-temp");
            var start=new ProcessStartInfo();
            start.FileName=worker;start.WorkingDirectory=runtime;
            start.Arguments="--exe \""+exe+"\" --approval-sha "+approvalSha+" --manifest-sha "+manifestSha;
            start.UseShellExecute=false;start.CreateNoWindow=true;
            start.RedirectStandardInput=true;start.RedirectStandardOutput=true;start.RedirectStandardError=true;
            start.EnvironmentVariables["TEMP"]=temp;start.EnvironmentVariables["TMP"]=temp;
            lock(gate){
                if(closed||child!=null)throw new InvalidOperationException("session already used");
                child=new Process();child.StartInfo=start;
                child.OutputDataReceived+=Output;child.ErrorDataReceived+=Drain;
                try {
                    if(!child.Start())throw new IOException("runtime-start");
                    child.BeginOutputReadLine();child.BeginErrorReadLine();
                    child.StandardInput.WriteLine("IA_UNITY_START_V1");child.StandardInput.Flush();
                } catch {failed=true;try{if(child!=null&&!child.HasExited)child.StandardInput.Close();}catch{}throw;}
            }
        }
        void Drain(object sender,DataReceivedEventArgs e){ /* never echo diagnostics or token */ }
        void Output(object sender,DataReceivedEventArgs e){
            if(e.Data==null)return;
            lock(gate){
                if(closed||failed)return;
                if(e.Data.Length>256||port!=0){failed=true;return;}
                Match m=Ready.Match(e.Data);int number;
                if(!m.Success||!Int32.TryParse(m.Groups[1].Value,NumberStyles.None,CultureInfo.InvariantCulture,out number)||number<1024||number>65535){failed=true;return;}
                port=number;token=m.Groups[2].Value;
            }
        }
        // Closing the pipe is the graceful shutdown signal. Do not terminate other
        // processes or search by PID. A surviving child is reported, not hidden.
        public bool Close(int waitMilliseconds){
            if(waitMilliseconds<0||waitMilliseconds>120000)throw new ArgumentException("wait");
            Process p;
            lock(gate){closed=true;token=null;port=0;p=child;}
            if(p==null)return true;
            try{p.StandardInput.Close();}catch(InvalidOperationException){}
            bool exited=p.WaitForExit(waitMilliseconds);
            if(exited){lock(gate){if(child==p){child=null;p.Dispose();}}}
            return exited;
        }
        public void Dispose(){Close(3000);}
    }
}
