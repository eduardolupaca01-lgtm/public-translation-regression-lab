//go:build windows
package main
import("os";"path/filepath";"strings";"testing";"time")
const pilotSample=`{"schema":"ia-unity-r15-pilot-v1","profile":"dfu-2019.4.40f1-cve2025","state":"available","rows":6,"native_certified":false,"full_install":false}`
func TestUnityR15DecodeAndGate(t *testing.T){
 r,e:=pilotDecode([]byte(pilotSample));if e!=nil||r.State!="available"{t.Fatal(e)}
 for _,raw:=range []string{strings.Replace(pilotSample,"\"full_install\":false","\"full_install\":true",1),strings.Replace(pilotSample,"\"native_certified\":false","\"native_certified\":true",1),strings.Replace(pilotSample,"\"rows\":6","\"rows\":6000",1),pilotSample+"{}"}{
  if _,e=pilotDecode([]byte(raw));e==nil{t.Fatal("forged evidence")}
 }
 if pilotAllowed("conflict","install")||pilotAllowed("unsupported","install")||pilotAllowed("installed","install")||!pilotAllowed("restored","install")||!pilotAllowed("installed","restore"){t.Fatal("pilot state gate")}
}
func TestUnityR15IndependentDispatch(t *testing.T){
 ui:=&iaUI{unityActive:true,unityFile:"fixture.exe",unityPilotState:"available",logText:"RPG",godotFile:"godot.exe"}
 old:=iaUnityPilotAction;defer func(){iaUnityPilotAction=old}()
 calls:=0
 iaUnityPilotAction=func(action,game,source string)(pilotReport,error){calls++;if action!="install"{t.Fatal("unexpected action")};return pilotDecode([]byte(strings.Replace(pilotSample,"available","installed",1)))}
 iaPilotStart(ui,"restore");if ui.busy{t.Fatal("restore without receipt")}
 iaPilotStart(ui,"install")
 deadline:=time.Now().Add(3*time.Second)
 for{ui.mu.Lock();ready:=ui.unityPilotResult!="";ui.mu.Unlock();if ready{break};if time.Now().After(deadline){t.Fatal("timeout")};time.Sleep(10*time.Millisecond)}
 iaPilotFinish(ui)
 if ui.busy||ui.unityPilotState!="installed"||ui.logText!="RPG"||ui.godotFile!="godot.exe"||calls!=1{t.Fatal("isolated completion failed")}
}
func TestUnityR15ActualFrozenPilot(t *testing.T){
 game,source:=os.Getenv("UNITY_R15_GAME"),os.Getenv("UNITY_R15_SERVIDOR")
 if game==""||source==""{t.Skip("requires publisher-pinned CI fixture and complete QA EXE")}
 target:=filepath.Join(filepath.Dir(game),"DaggerfallUnity_Data","StreamingAssets","Text","Internal_Strings.csv")
 assert:=func(action,want string,src string){t.Helper();r,e:=unityCatalogCommand(action,game,src);if e!=nil||r.State!=want{t.Fatalf("%s want %s got %+v / %v",action,want,r,e)}}
 assert("status","available","")
 assert("install","installed",source)
 bytes,e:=os.ReadFile(target);if e!=nil||!strings.Contains(string(bytes),"saveGame,"){t.Fatal("missing native file",e)}
 assert("status","installed","")
 // Reopening the command with no model payload proves the saved plan is sufficient.
 assert("restore","restored","")
 if _,e=os.Stat(target);!os.IsNotExist(e){t.Fatal("restore retained patch")}
 assert("install","installed",source)
 again,e:=os.ReadFile(target);if e!=nil||string(again)!=string(bytes){t.Fatal("reinstall drift",e)}
 assert("restore","restored","")
 t.Log("UNITY_R15_FROZEN_PILOT_INSTALL_RESTORE_REOPEN_PASS")
}
