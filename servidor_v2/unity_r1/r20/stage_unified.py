"""Extend the R18 disposable UI. The stable tracked Servidor source is untouched."""
import argparse,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r18"))
from stage_combined import stage as stage_r18,once

def stage(source,dest,worker):
    stage_r18(source,dest,worker)
    target=dest/"cmd/servidor"
    path=target/"pilot_ui_windows.go";s=path.read_text(encoding="utf8")
    for old,new in (("ia-unity-r18-pilot-v1","ia-unity-r20-pilot-v1"),("r.Rows!=8","r.Rows!=36"),("--r18-pilot","--r20-pilot"),
                    ("servidor-unity-r18-","servidor-unity-r20-"),("IA_UNITY_R18]","IA_UNITY_R20]"),
                    ("Piloto de 8 textos","Piloto de 36 textos"),("Dos controles comprobados visualmente en R17; no traducción completa.","34 entradas de catálogo y 2 controles de menú; no traducción completa."),
                    ("Piloto QA: procesando archivos de idioma con el juego cerrado...","Piloto QA: preparando 36 textos con OPUS, juego cerrado...")):
        if old not in s:raise ValueError("r20-ui-marker:"+old)
        s=s.replace(old,new)
    path.write_text(s,encoding="utf8")
    path=target/"pilot_ui_windows_test.go";s=path.read_text(encoding="utf8").replace("TestUnityR18","TestUnityR20").replace("ia-unity-r18-pilot-v1","ia-unity-r20-pilot-v1").replace("UNITY_R18_","UNITY_R20_")
    s=once(s,'"rows":8','"rows":36')
    s=once(s,r'\"rows\":8"',r'\"rows\":36"')
    s=once(s,'import("crypto/sha256";','import("encoding/csv";"bytes";"crypto/sha256";')
    s=once(s,' assert("status","available","")',''' initial,e:=unityCatalogCommand("status",game,"");if e!=nil||!unityOneOf(initial.State,"available","restored"){t.Fatalf("initial state: %+v %v",initial,e)}''')
    s=once(s,' if out:=os.Getenv("UNITY_R20_EVIDENCE");out!=""{',''' rows,e:=csv.NewReader(bytesPkg(bytes)).ReadAll()
 if e!=nil||len(rows)!=35{t.Fatalf("34 catalogue rows expected: %d %v",len(rows),e)}
 found:=false
 for _,row:=range rows{
  if row[0]=="guildClosed"{
   if !strings.Contains(row[1],"%d1:00")||!strings.Contains(row[1],"%d2:00")||!strings.Contains(row[1],"apertura"){t.Fatal("missing protected schedule")}
   found=true
  }
 }
 if !found{t.Fatal("missing expanded catalogue")}
 if out:=os.Getenv("UNITY_R20_EVIDENCE");out!=""{'''.replace("bytesPkg(bytes)","bytes.NewReader(data)").replace("bytes.NewReader(data)","bytes.NewReader(data)"))
    # The earlier test used a local variable called bytes. Rename it before
    # compiling with the actual encoding/csv and bytes packages.
    s=once(s," bytes,e:=os.ReadFile(target);if e!=nil||!strings.Contains(string(bytes),"," data,e:=os.ReadFile(target);if e!=nil||!strings.Contains(string(data),")
    s=once(s,"string(again)!=string(bytes)","string(again)!=string(data)")
    s=once(s,"FROZEN_EIGHT_TEXT_INSTALL_RESTORE_REOPEN_PASS","FROZEN_36_TEXT_INSTALL_RESTORE_REOPEN_PASS")
    path.write_text(s,encoding="utf8")
    print("UNITY_R20_STAGED_36_TEXT_UI")
if __name__=="__main__":
    a=argparse.ArgumentParser()
    for name in ("source","dest","worker"):a.add_argument("--"+name,required=True,type=Path)
    v=a.parse_args();stage(v.source,v.dest,v.worker)
