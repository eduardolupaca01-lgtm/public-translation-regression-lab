"""Extend the already pinned R10 ephemeral UI only. Never edit tracked base code."""
import argparse,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r10"))
from stage_preview import stage as stage_r10,once
def stage(source,dest,worker):
    stage_r10(source,dest,worker)
    target=dest/"cmd/servidor"
    path=target/"ui_windows.go";s=path.read_text(encoding="utf8")
    s=once(s,"    unityFile,unityLogText,unityResult string","    unityFile,unityLogText,unityResult string\n    unityPilot,unityRestore uintptr\n    unityPilotState,unityPendingPilot,unityPilotResult string")
    s=once(s,"        case iaCmdUnityInstall:\n","        case iaCmdUnityPilot:\n            if lparam!=0&&lparam==ui.unityPilot{iaPilotStart(ui,\"install\")}\n        case iaCmdUnityPilotRestore:\n            if lparam!=0&&lparam==ui.unityRestore{iaPilotStart(ui,\"restore\")}\n        case iaCmdUnityInstall:\n")
    s=once(s,"    case iaWMUnityDone:\n","    case iaWMPilotDone:\n        iaPilotFinish(ui);return 0\n    case iaWMUnityDone:\n")
    path.write_text(s,encoding="utf8")
    path=target/"ui_theme_windows.go";s=path.read_text(encoding="utf8")
    s=s.replace("id==iaCmdUnityBrowse||","id==iaCmdUnityPilot||id==iaCmdUnityPilotRestore||id==iaCmdUnityBrowse||")
    s=once(s,'    case iaCmdUnityInstall: text="INSTALAR (PENDIENTE)"','    case iaCmdUnityInstall: text="INSTALAR (PENDIENTE)"\n    case iaCmdUnityPilot: text="INSTALAR MUESTRA (QA)"\n    case iaCmdUnityPilotRestore: text="RESTAURAR MUESTRA"')
    path.write_text(s,encoding="utf8")
    path=target/"unity_ui_windows.go";s=path.read_text(encoding="utf8")
    s=once(s,' iaUnityLog(ui,"[IA_UNITY_R10]',' iaCreatePilotControls(ui)\n iaUnityLog(ui,"[IA_UNITY_R10]')
    s=once(s,"}\nfunc iaUnitySelect(ui *iaUI){"," iaRefreshPilot(ui)\n}\nfunc iaUnitySelect(ui *iaUI){")
    s=once(s,' ui.unityFile="";iaSet(ui.unityInput,"")',' ui.unityPilotState="";ui.unityFile="";iaSet(ui.unityInput,"")')
    s=once(s,'  result:="[IA_UNITY_DIAGNOSTICO_NO_VERIFICADO]"','  pilotState:=""\n  result:="[IA_UNITY_DIAGNOSTICO_NO_VERIFICADO]"')
    s=once(s,'ui.mu.Lock();ui.unityResult=result;ui.mu.Unlock()','ui.mu.Lock();ui.unityResult=result;ui.unityPendingPilot=pilotState;ui.mu.Unlock()')
    s=once(s,'  if err==nil{result=report.summary()}','  if err==nil{\n   result=report.summary()\n   if p,e:=iaUnityPilotAction("status",selected,"");e==nil{pilotState=p.State;result+="\\r\\n"+pilotSummary(p)}\n  }')
    s=once(s,'ui.mu.Lock();result:=ui.unityResult;ui.unityResult="";ui.mu.Unlock()','ui.mu.Lock();result:=ui.unityResult;state:=ui.unityPendingPilot;ui.unityResult="";ui.unityPendingPilot="";ui.mu.Unlock()')
    s=once(s,' ui.busy=false;iaRefreshUnity(ui);iaUnityLog(ui,result)',' ui.busy=false;ui.unityPilotState=state;iaRefreshUnity(ui);iaUnityLog(ui,result)')
    path.write_text(s,encoding="utf8")
    for name in ("pilot_ui_windows.go","pilot_ui_windows_test.go"):shutil.copyfile(HERE/name,target/name)
    print("UNITY_R15_STAGED_PILOT_UI")
if __name__=="__main__":
    a=argparse.ArgumentParser()
    for name in ("source","dest","worker"):a.add_argument("--"+name,required=True,type=Path)
    v=a.parse_args();stage(v.source,v.dest,v.worker)
