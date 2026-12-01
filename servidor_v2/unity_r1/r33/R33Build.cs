#if UNITY_EDITOR
using System;
using System.IO;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;
using Servidor.UnityR33;
#if UNITY_2021_2_OR_NEWER
using UnityEditor.Build;
#endif
public static class R33Build {
    static string Get(string key){
        string[] args=Environment.GetCommandLineArgs();
        for(int i=0;i+1<args.Length;i++)if(args[i]==key)return args[i+1];
        throw new ArgumentException("R33_BUILD_ARG");
    }
    public static void Run(){
        if(Application.unityVersion!=Get("--r33-version"))throw new InvalidOperationException("R33_EDITOR_VERSION");
        string backend=Get("--r33-backend"),output=Get("--r33-output");
        if((backend!="mono"&&backend!="il2cpp")||File.Exists(output))throw new ArgumentException("R33_BUILD_SCOPE");
        var mode=backend=="mono"?ScriptingImplementation.Mono2x:ScriptingImplementation.IL2CPP;
#if UNITY_2021_2_OR_NEWER
        PlayerSettings.SetScriptingBackend(NamedBuildTarget.Standalone,mode);
#else
        PlayerSettings.SetScriptingBackend(BuildTargetGroup.Standalone,mode);
#endif
        PlayerSettings.companyName="Servidor QA";
        PlayerSettings.productName="R33 Owned Fixture";
        var scene=EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
        new GameObject("R33 owner").AddComponent<R33Player>();
        const string name="Assets/R33Fixture.unity";
        EditorSceneManager.SaveScene(scene,name);
        var result=BuildPipeline.BuildPlayer(new BuildPlayerOptions{
            scenes=new[]{name},locationPathName=output,target=BuildTarget.StandaloneWindows64,options=BuildOptions.None});
        if(result.summary.result!=BuildResult.Succeeded)throw new InvalidOperationException("R33_PLAYER_BUILD");
        Debug.Log("UNITY_R33_PLAYER_BUILD_PASS");
    }
}
#endif
