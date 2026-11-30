//go:build windows

package main
import("os";"path/filepath";"strings";"testing";"time")
func TestUnityR10NavigationIsolation(t *testing.T){
 ui:=&iaUI{gameFile:"RPG.exe",webFile:"WEB.exe",renpyFile:"Renpy.exe",godotFile:"Godot.exe",logText:"rpg",godotLogText:"godot"}
 iaSwitchProgram(ui,4)
 if !ui.unityActive||ui.webActive||ui.godotActive||ui.renpyActive||iaRPGActionAllowed(ui,iaCmdInstall){t.Fatal("UNITY state or RPG guard")}
 ui.busy=true;iaSwitchProgram(ui,2);if !ui.unityActive{t.Fatal("busy navigation")}
 ui.busy=false
 for i:=0;i<4;i++{iaSwitchProgram(ui,i);if ui.unityActive{t.Fatal("UNITY leaked")}}
 if ui.gameFile!="RPG.exe"||ui.webFile!="WEB.exe"||ui.renpyFile!="Renpy.exe"||ui.godotFile!="Godot.exe"||ui.logText!="rpg"||ui.godotLogText!="godot"{t.Fatal("other engines changed")}
}
func TestUnityR10SelectionAndClipboard(t *testing.T){
 ui:=&iaCurrentUI
 prior:=iaSelectUnityFile;oldCopy:=iaCopyDiagnostics
 oldActive,oldBusy,oldFile,oldLog,oldBrowse,oldCopyBtn:=ui.unityActive,ui.busy,ui.unityFile,ui.unityLogText,ui.unityBrowse,ui.copyBtn
 defer func(){iaSelectUnityFile=prior;iaCopyDiagnostics=oldCopy;ui.unityActive=oldActive;ui.busy=oldBusy;ui.unityFile=oldFile;ui.unityLogText=oldLog;ui.unityBrowse=oldBrowse;ui.copyBtn=oldCopyBtn}()
 p:=filepath.Join(t.TempDir(),"Game.exe");if err:=os.WriteFile(p,[]byte("fixture"),0600);err!=nil{t.Fatal(err)}
 ui.unityActive=true;ui.busy=false;ui.unityBrowse=981;ui.copyBtn=982
 iaSelectUnityFile=func(uintptr)(string,error){return p,nil}
 iaWinProc(0,iaWMCommand,iaCmdUnityBrowse,999);if ui.unityFile==p{t.Fatal("wrong HWND dispatch")}
 iaWinProc(0,iaWMCommand,iaCmdUnityBrowse,981);if ui.unityFile!=p{t.Fatal("selection")}
 iaSelectUnityFile=func(uintptr)(string,error){return "",nil};iaUnitySelect(ui);if ui.unityFile!=p{t.Fatal("cancel lost selection")}
 iaSelectUnityFile=func(uintptr)(string,error){return "invalid.txt",nil};iaUnitySelect(ui);if ui.unityFile!=""{t.Fatal("invalid new file armed old path")}
 ui.unityLogText="UNITY only";got:="";iaCopyDiagnostics=func(_ uintptr,s string)error{got=s;return nil}
 iaWinProc(0,iaWMCommand,iaCmdCopy,982);if got!="UNITY only"{t.Fatal("mixed engine diagnostic")}
}
const sampleUnity=`{"schema":"ia-unity-r10-diagnostic-v1","slot":5,"arch":"x64","backend":"mono","version":"2022.3.62f1","steam":false,"route":"owner-adapter-required","reasons":[],"owner_receipt":true,"runtime":"present-unverified","cache_present":true,"native_certified":false,"install_enabled":false,"release_hold":"IA_UNITY_R9_NATIVE_CERTIFICATION_PENDING"}`
func TestUnityR10NeverUnlocksFromReceipt(t *testing.T){
 r,e:=unityDecode([]byte(sampleUnity));if e!=nil||r.InstallEnabled||r.NativeCertified{t.Fatal("valid held diagnostic",e)}
 for _,s:=range []string{strings.Replace(sampleUnity,"\"install_enabled\":false","\"install_enabled\":true",1),strings.Replace(sampleUnity,"\"native_certified\":false","\"native_certified\":true",1),sampleUnity+"{}",
 strings.Replace(sampleUnity,"\"version\":\"2022.3.62f1\"","\"version\":\"C:/private/path\"",1)}{if _,e:=unityDecode([]byte(s));e==nil{t.Fatal("unsafe response accepted")}}
}
func TestUnityR10ActualEmbeddedWorker(t *testing.T){
 p:=os.Getenv("UNITY_R10_FIXTURE_EXE");if p==""{t.Skip("requires owned CI fixture")}
 r,e:=unityInspect(p);if e!=nil{t.Fatal(e)}
 if r.Backend!="il2cpp"||r.Arch!="x64"||r.Version!="6000.0.62f1"||!r.Steam||r.InstallEnabled||r.NativeCertified{t.Fatalf("unexpected diagnostic: %+v",r)}
 if _,e=os.Stat(filepath.Join(filepath.Dir(p),"IA Traductora"));!os.IsNotExist(e){t.Fatal("read-only diagnostic wrote game data")}
}
func TestUnityR10AsyncResultIsolated(t *testing.T){
 ui:=&iaUI{unityActive:true,unityFile:"fixture.exe",gameFile:"rpg",logText:"old"}
 old:=iaUnityInspectAction;defer func(){iaUnityInspectAction=old}()
 iaUnityInspectAction=func(string)(unityReport,error){return unityDecode([]byte(sampleUnity))}
 iaUnityStart(ui)
 deadline:=time.Now().Add(2*time.Second)
 for{ui.mu.Lock();s:=ui.unityResult;ui.mu.Unlock();if s!=""{break};if time.Now().After(deadline){t.Fatal("result timeout")};time.Sleep(time.Millisecond*10)}
 iaUnityFinish(ui)
 if ui.busy||!strings.Contains(ui.unityLogText,unityHold)||ui.logText!="old"||ui.gameFile!="rpg"{t.Fatal("completion changed other engine")}
}
