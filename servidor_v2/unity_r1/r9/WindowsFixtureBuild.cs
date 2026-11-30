#if UNITY_EDITOR
using System;
using System.IO;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;
using Servidor.UnityFixture;

public static class WindowsFixtureBuild {
    static string Get(string key){
        string[] args=Environment.GetCommandLineArgs();
        for(int i=0;i+1<args.Length;i++)if(args[i]==key)return args[i+1];
        throw new ArgumentException("fixture-argument");
    }
    public static void Build(){
        string backend=Get("--ia-backend"),output=Get("--ia-output");
        if(backend!="mono"&&backend!="il2cpp")throw new ArgumentException("backend");
        if(File.Exists(output)||Directory.Exists(output))throw new IOException("fixture-output-exists");
        PlayerSettings.SetScriptingBackend(NamedBuildTarget.Standalone,backend=="mono"?ScriptingImplementation.Mono2x:ScriptingImplementation.IL2CPP);
        var scene=EditorSceneManager.NewScene(NewSceneSetup.EmptyScene,NewSceneMode.Single);
        new GameObject("owned-fixture").AddComponent<WindowsPlayerFixture>();
        const string asset="Assets/R9Fixture.unity";
        EditorSceneManager.SaveScene(scene,asset);
        var report=BuildPipeline.BuildPlayer(new BuildPlayerOptions{
            scenes=new[]{asset},locationPathName=output,target=BuildTarget.StandaloneWindows64,options=BuildOptions.None});
        if(report.summary.result!=BuildResult.Succeeded)throw new InvalidOperationException("UNITY_R9_WINDOWS_BUILD_FAILED");
        Debug.Log("UNITY_R9_WINDOWS_BUILD_SUCCESS");
    }
}
#endif
