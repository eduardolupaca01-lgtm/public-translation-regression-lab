using System;
using System.IO;
namespace UnityRA.Native
{
    public static class BootDiagnosis
    {
        public static string Category(Exception error)
        {
            for(int i=0;i<8&&error!=null;i++)
            {
                if(error is FileNotFoundException||error is FileLoadException)return "RA09_BOOT_DEPENDENCY_MISSING";
                if(error is TypeLoadException)return "RA09_BOOT_TYPE_UNAVAILABLE";
                if(error is MissingMethodException)return "RA09_BOOT_API_UNAVAILABLE";
                if(error is BadImageFormatException)return "RA09_BOOT_ASSEMBLY_INCOMPATIBLE";
                error=error.InnerException;
            }
            return "RA09_BOOT_STARTUP_FAILED";
        }
    }
}
