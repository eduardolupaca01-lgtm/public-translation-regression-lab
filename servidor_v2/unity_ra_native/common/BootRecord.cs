using System;
using System.Diagnostics;
using System.IO;
using System.Text;
namespace UnityRA.Native
{
    // Small, text-free milestones; usable before the translation worker exists.
    public static class BootRecord
    {
        static readonly object Sync=new object();
        public static void Mark(string phase)
        {
            if(string.IsNullOrEmpty(phase)||phase.Length>96)return;
            foreach(char c in phase)if(!(c>='A'&&c<='Z'||c>='a'&&c<='z'||c>='0'&&c<='9'||c=='_'||c=='-'))return;
            try
            {
                lock(Sync)
                {
                    using(var self=Process.GetCurrentProcess())
                    {
                        var side=Path.Combine(Path.GetDirectoryName(self.MainModule.FileName),"IA Traductora");
                        if(!Directory.Exists(side))return;
                        for(var p=side;!string.IsNullOrEmpty(p);p=Path.GetDirectoryName(p))
                        {
                            if((File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0)return;
                            if(Path.GetDirectoryName(p)==p)break;
                        }
                        var owner=Path.Combine(side,"translation-owner-v1.json");
                        if(!File.Exists(owner)||(File.GetAttributes(owner)&FileAttributes.ReparsePoint)!=0)return;
                        var path=Path.Combine(side,"native-boot-v1.json");
                        if(File.Exists(path)&&(File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0)return;
                        var raw="{\"schema\":\"unity-ra-boot-v1\",\"revision\":\"0.8.10\",\"pid\":"+self.Id+
                            ",\"utc_ticks\":"+DateTime.UtcNow.Ticks+",\"phase\":\""+phase+"\"}";
                        var tmp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
                        try
                        {
                            using(var f=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                            {var b=Encoding.UTF8.GetBytes(raw);f.Write(b,0,b.Length);}
                            if(File.Exists(path))File.Replace(tmp,path,null);else File.Move(tmp,path);
                        }
                        finally{if(File.Exists(tmp))File.Delete(tmp);}
                    }
                }
            }catch(Exception){} // Telemetry must never prevent the game from starting.
        }
    }
}
