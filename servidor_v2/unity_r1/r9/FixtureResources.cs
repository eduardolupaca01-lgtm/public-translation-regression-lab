// Disposable test project only; import resources already supplied by the SDK package.
// No third-party files or user assets.
#if UNITY_EDITOR
using UnityEditor;
using UnityEditor.PackageManager;
using System.IO;
[InitializeOnLoad]
public static class FixtureResources {
    static FixtureResources(){EditorApplication.delayCall+=Prepare;}
    static void Prepare(){
        if(AssetDatabase.LoadAssetAtPath<UnityEngine.Object>("Assets/TextMesh Pro/Resources/TMP Settings.asset")!=null)return;
        if(SessionState.GetBool("IA_R9_TMP_IMPORT_ATTEMPTED",false))return;
        SessionState.SetBool("IA_R9_TMP_IMPORT_ATTEMPTED",true);
        foreach(string name in new[]{"com.unity.textmeshpro","com.unity.ugui"}){
            var package=PackageInfo.FindForAssetPath("Packages/"+name);
            if(package==null)continue;
            string path=Path.Combine(package.resolvedPath,"Package Resources","TMP Essential Resources.unitypackage");
            if(File.Exists(path)){AssetDatabase.ImportPackage(path,false);return;}
        }
    }
}
#endif
