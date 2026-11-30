using System;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using Servidor.UnityR8;
class OwnerPinProbe {
    static string Hash(byte[] bytes){
        using(var sha=SHA256.Create())return BitConverter.ToString(sha.ComputeHash(bytes)).Replace("-","").ToLowerInvariant();
    }
    static void Main(){
        string dir=Path.Combine(Path.GetTempPath(),"unity-pin-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(dir);
        try{
            byte[] worker=Encoding.UTF8.GetBytes("owned fixture only; not executed");
            File.WriteAllBytes(Path.Combine(dir,"UnityRuntime.exe"),worker);
            string manifest="{\"files\":{\"UnityRuntime.exe\":{\"sha256\":\""+Hash(worker)+"\",\"size\":"+worker.Length+"}},\"schema\":\"ia-unity-runtime-package-v1\"}\n";
            byte[] raw=Encoding.UTF8.GetBytes(manifest);File.WriteAllBytes(Path.Combine(dir,"manifest.json"),raw);
            string pin=Hash(raw);
            OwnedRuntime.VerifyWorker(dir,pin);Console.WriteLine("PASS exact-worker-pin-before-launch");
            File.AppendAllText(Path.Combine(dir,"UnityRuntime.exe"),"modified");
            bool rejected=false;try{OwnedRuntime.VerifyWorker(dir,pin);}catch(IOException){rejected=true;}
            if(!rejected)throw new Exception("modified binary accepted");
            Console.WriteLine("PASS changed-worker-rejected-before-launch");
            File.WriteAllBytes(Path.Combine(dir,"UnityRuntime.exe"),worker);
            rejected=false;try{OwnedRuntime.VerifyWorker(dir,new string('0',64));}catch(IOException){rejected=true;}
            if(!rejected)throw new Exception("wrong pin accepted");
            Console.WriteLine("PASS forged-manifest-rejected-before-launch");
        }finally{Directory.Delete(dir,true);}
    }
}
