"""R18 extends only the disposable Unity UI from R15, never tracked R46 code."""
import argparse,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r15"))
from stage_pilot import stage as stage_r15,once

def stage(source,dest,worker):
    stage_r15(source,dest,worker)
    target=dest/"cmd/servidor"
    path=target/"pilot_ui_windows.go";s=path.read_text(encoding="utf8")
    for a,b in (("ia-unity-r15-pilot-v1","ia-unity-r18-pilot-v1"),("r.Rows!=6","r.Rows!=8"),("--r15-pilot","--r18-pilot"),
                ("servidor-unity-r15-","servidor-unity-r18-"),("IA_UNITY_R15]","IA_UNITY_R18]"),
                ("Piloto de 6 textos","Piloto de 8 textos"),("No certifica renderizado ni traducción completa.","Dos controles comprobados visualmente en R17; no traducción completa."),
                ('if action=="restore"{return state=="installed"}','if action=="restore"{return unityOneOf(state,"installed","pending")}')):
        s=once(s,a,b) if s.count(a)==1 else s.replace(a,b)
    path.write_text(s,encoding="utf8")
    # The previous UI regression contract is rerun with the new wire schema.
    path=target/"pilot_ui_windows_test.go";s=path.read_text(encoding="utf8").replace("TestUnityR15","TestUnityR18").replace("ia-unity-r15-pilot-v1","ia-unity-r18-pilot-v1").replace('"rows":6','"rows":8')
    s=once(s, r'\"rows\":6"', r'\"rows\":8"')
    s=once(s,'!pilotAllowed("installed","restore")','!pilotAllowed("installed","restore")||!pilotAllowed("pending","restore")')
    s=once(s,'game,source:=os.Getenv("UNITY_R15_GAME"),os.Getenv("UNITY_R15_SERVIDOR")','game,source:=os.Getenv("UNITY_R18_GAME"),os.Getenv("UNITY_R18_SERVIDOR")')
    s=once(s,' assert("status","available","")', ''' menu:=filepath.Join(filepath.Dir(target),"MainMenu.txt")
 original,e:=os.ReadFile(menu);if e!=nil{t.Fatal(e)}
 assert("status","available","")''')
    s=once(s,' assert("status","installed","")',''' changed,e:=os.ReadFile(menu);if e!=nil||string(changed)==string(original)||!strings.Contains(string(changed),"Mostrar carpetas ocultas"){t.Fatal("native menu not installed",e)}
 assert("status","installed","")
 if out:=os.Getenv("UNITY_R18_EVIDENCE");out!=""{
  plan:=filepath.Join(filepath.Dir(game),"IA Traductora",".local","Unity","r18-mainmenu-plan.json")
  raw,e:=os.ReadFile(plan);if e!=nil{t.Fatal(e)}
  if e=os.WriteFile(filepath.Join(out,"menu-plan.json"),raw,0600);e!=nil{t.Fatal(e)}
  if e=os.WriteFile(filepath.Join(out,"menu-sha256.txt"),[]byte(fmt.Sprintf("%x",sha256.Sum256(changed))),0600);e!=nil{t.Fatal(e)}
 }''')
    s=s.replace('import("os";','import("crypto/sha256";"fmt";"os";')
    s=once(s,' if _,e=os.Stat(target);!os.IsNotExist(e){t.Fatal("restore retained patch")}',''' if _,e=os.Stat(target);!os.IsNotExist(e){t.Fatal("restore retained patch")}
 restored,e:=os.ReadFile(menu);if e!=nil||string(restored)!=string(original){t.Fatal("native menu restore drift",e)}''')
    s=once(s,' t.Log("UNITY_R15_FROZEN_PILOT_INSTALL_RESTORE_REOPEN_PASS")',''' restored,e=os.ReadFile(menu);if e!=nil||string(restored)!=string(original){t.Fatal("final menu restore drift",e)}
 t.Log("UNITY_R18_FROZEN_EIGHT_TEXT_INSTALL_RESTORE_REOPEN_PASS")''')
    path.write_text(s,encoding="utf8")
    print("UNITY_R18_STAGED_COMBINED_UI")
if __name__=="__main__":
    a=argparse.ArgumentParser()
    for name in ("source","dest","worker"):a.add_argument("--"+name,required=True,type=Path)
    v=a.parse_args();stage(v.source,v.dest,v.worker)
