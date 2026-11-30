// Minimal original project smoke: the editor must actually execute this method.
// No license files or credentials accessed; no game or external content loaded.
#if UNITY_EDITOR
using System;
using System.IO;
using System.Text;
using UnityEngine;

public static class R13ActivationProbe {
    public static void Run(){
        string[] args=Environment.GetCommandLineArgs();
        string result=null;
        for(int i=0;i+1<args.Length;i++)if(args[i]=="--ia-activation-result"){result=args[i+1];break;}
        if(String.IsNullOrEmpty(result)||File.Exists(result))throw new InvalidOperationException("UNITY_R13_ACTIVATION_RECEIPT_PATH");
        using(var stream=new FileStream(result,FileMode.CreateNew,FileAccess.Write,FileShare.None))
        using(var writer=new StreamWriter(stream,new UTF8Encoding(false))){
            writer.WriteLine("IA_UNITY_EDITOR_ACTIVE_V1");
            writer.WriteLine(Application.unityVersion);
        }
        Debug.Log("UNITY_R13_ACTUAL_EDITOR_METHOD_EXECUTED");
    }
}
#endif
