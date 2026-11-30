"""Stage R29 only in the disposable Servidor preview source tree."""
import argparse,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r22"))
from stage_integrated import stage as stage_r22

def once(s,a,b):
    if s.count(a)!=1:raise ValueError("r29-stage-marker:"+a[:80])
    return s.replace(a,b)

def stage(source,dest,worker):
    stage_r22(source,dest,worker)
    folder=dest/"cmd/servidor"
    path=folder/"pilot_ui_windows.go"
    s=path.read_text(encoding="utf8")
    for old,new in (("ia-unity-r22-pilot-v1","ia-unity-r29-pilot-v1"),
                    ("--r22-pilot","--r29-pilot"),
                    ("servidor-unity-r22-","servidor-unity-r29-"),
                    ("IA_UNITY_R22]","IA_UNITY_R29]"),
                    ("10*time.Minute","15*time.Minute")):
        if old not in s:raise ValueError("r29-stage-marker:"+old)
        s=s.replace(old,new)
    s=once(s,'r.Profile!="dfu-2019.4.40f1-cve2025"||r.Rows!=42',
       '!(r.Profile=="dfu-2019.4.40f1-cve2025"&&r.Rows==42||r.Profile=="chopchop-2020.3.12f1-08alpha-x64"&&r.Rows==11)')
    start=s.index("func pilotSummary(");end=s.index("func iaCreatePilotControls(",start)
    s=s[:start]+'''func pilotSummary(r pilotReport)string{
 if r.State=="unsupported"{return "[IA_UNITY_R29] Perfil no admitido; diagnóstico únicamente."}
 return fmt.Sprintf("[IA_UNITY_R29] Perfil=%s; %d unidades; estado=%s. Muestra nativa, no traducción completa.",r.Profile,r.Rows,r.State)
}
'''+s[end:]
    s=s.replace("Piloto QA: preparando catálogo, menú y tutorial con OPUS, juego cerrado...",
                "Unity QA: preparando recursos del perfil con OPUS, juego cerrado...")
    path.write_text(s,encoding="utf8")
    path=folder/"pilot_ui_windows_test.go"
    s=path.read_text(encoding="utf8").replace("ia-unity-r22-pilot-v1","ia-unity-r29-pilot-v1").replace("TestUnityR22","TestUnityR29")
    path.write_text(s,encoding="utf8")
    path=folder/"unity_ui_windows.go"
    s=path.read_text(encoding="utf8")
    s=s.replace("Unity 05 · diagnóstico. Validación nativa pendiente.","Unity 05 · análisis e instalación de perfiles QA.")
    s=s.replace("Diagnóstico finalizado. Instalación pendiente de pruebas nativas.","Diagnóstico finalizado. Instala solo si el perfil admite la muestra QA.")
    s=s.replace("Instalación aún bloqueada; no certificación nativa.","Instalación universal bloqueada; consulta el perfil QA específico.")
    path.write_text(s,encoding="utf8")
    shutil.copyfile(HERE/"cached_routes_test.go.txt",folder/"r29_cached_routes_test.go")
    print("UNITY_R29_STAGED_DUAL_PROFILE_UI")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("source","dest","worker"):p.add_argument("--"+name,type=Path,required=True)
    v=p.parse_args();stage(v.source,v.dest,v.worker)
