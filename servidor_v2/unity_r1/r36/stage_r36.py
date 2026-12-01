"""Stage only Unity overlays and the exact R36 worker in a disposable tree."""
import argparse,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r32"))
from stage_r32 import stage as stage_r32,once
from source_audit import verify
def stage(source,dest,worker):
    stage_r32(source,dest,worker);folder=dest/"cmd/servidor"
    p=folder/"pilot_ui_windows.go";s=p.read_text(encoding="utf8")
    for old,new in (("ia-unity-r32-pilot-v1","ia-unity-r36-pilot-v1"),("--r32-pilot","--r36-pilot"),
        ("servidor-unity-r32-","servidor-unity-r36-"),("IA_UNITY_R32]","IA_UNITY_R36]")):
        s=s.replace(old,new)
    s=once(s,"r.Rows==42","(r.Rows==42||r.Rows==45)")
    s=once(s,"r.Rows==20","r.Rows==30")
    s=once(s,'  return result,errors.New("IA_UNITY_PILOT_OPERATION_HELD")',
       '''  for _,code:=range []string{"UNITY_R36_APPROVAL","UNITY_R36_SOURCE_HELD","UNITY_R36_PARSER_HELD","UNITY_R36_JOURNAL_HELD","UNITY_R36_RESTORE_LEGACY","UNITY_R36_OPERATION_HELD"}{
   if bytes.Equal(bytes.TrimSpace(stderr.buf.Bytes()),[]byte(code)){return result,errors.New(code)}
  }
  return result,errors.New("IA_UNITY_PILOT_OPERATION_HELD")''')
    s=s.replace("Muestra nativa, no traducción completa.","Perfil verificado; no traducción universal.")
    s=s.replace("Unity QA: preparando recursos del perfil con OPUS, juego cerrado...","Unity: preparando memoria OPUS verificada, juego cerrado...")
    s=s.replace("INSTALAR MUESTRA (QA)","INSTALAR PERFIL UNITY").replace("RESTAURAR MUESTRA","RESTAURAR UNITY")
    p.write_text(s,encoding="utf8")
    p=folder/"pilot_ui_windows_test.go"
    p.write_text(p.read_text(encoding="utf8").replace("ia-unity-r32-pilot-v1","ia-unity-r36-pilot-v1").replace("TestUnityR32","TestUnityR36"),encoding="utf8")
    p=folder/"unity_ui_windows.go";s=p.read_text(encoding="utf8")
    s=once(s,"   result=report.summary()","   result=report.summary()\n   if family,e:=unityFamilySummary(selected);e==nil{result+=\"\\r\\n\"+family}else{result+=\"\\r\\n[IA_UNITY_R36_FAMILIA_NO_VERIFICADA]\"}")
    p.write_text(s,encoding="utf8")
    p=folder/"ui_theme_windows.go";s=p.read_text(encoding="utf8")
    s=s.replace("INSTALAR MUESTRA (QA)","INSTALAR PERFIL UNITY").replace("RESTAURAR MUESTRA","RESTAURAR UNITY")
    p.write_text(s,encoding="utf8")
    (folder/"r32_cached_routes_test.go").unlink()
    (folder/"r32_mono_bridge_test.go").unlink()
    shutil.copyfile(HERE/"cached_routes_test.go.txt",folder/"r36_cached_routes_test.go")
    shutil.copyfile(HERE/"family_cli_windows.go.txt",folder/"r36_family_cli_windows.go")
    if verify(dest,staged=True)!=315 or verify(source)!=318:raise ValueError("R36_STABLE_SOURCE")
    print("UNITY_R36_STAGED_FIVE_MOTORS_318_STABLE_SOURCE",flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("source","dest","worker"):p.add_argument("--"+name,type=Path,required=True)
    v=p.parse_args();stage(v.source,v.dest,v.worker)
