using System;
using System.IO;
namespace UnityRA.Native
{
    public static class InstallFolder
    {
        public const string Current="IA Traductora";
        public const string Legacy="UnityRA";
        public static string Resolve(string root)
        {
            string found=null;
            foreach(var candidate in Directory.GetFileSystemEntries(root))
            {
                var n=Path.GetFileName(candidate);
                if(!string.Equals(n,Current,StringComparison.OrdinalIgnoreCase)&&!string.Equals(n,Legacy,StringComparison.OrdinalIgnoreCase))continue;
                if((n!=Current&&n!=Legacy)||found!=null||!Directory.Exists(candidate))throw new IOException("sidecar ambiguous");
                for(var item=Path.GetFullPath(candidate);!string.IsNullOrEmpty(item);item=Path.GetDirectoryName(item))
                {
                    if((File.GetAttributes(item)&FileAttributes.ReparsePoint)!=0)throw new IOException("sidecar unsafe");
                    if(Path.GetDirectoryName(item)==item)break;
                }
                found=candidate;
            }
            if(found==null)throw new IOException("sidecar missing");
            return found;
        }
    }
}
