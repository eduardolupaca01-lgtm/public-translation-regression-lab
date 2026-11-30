"""Stage R22 into a disposable build tree; do not edit stable Servidor sources."""
import argparse,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r20"))
from stage_unified import stage as stage_r20

def once(text,old,new):
    if text.count(old)!=1:raise ValueError("r22-stage-marker:"+old)
    return text.replace(old,new)

def stage(source,dest,worker):
    stage_r20(source,dest,worker)
    folder=dest/"cmd/servidor"
    path=folder/"pilot_ui_windows.go";s=path.read_text(encoding="utf8")
    for old,new in (("ia-unity-r20-pilot-v1","ia-unity-r22-pilot-v1"),("r.Rows!=36","r.Rows!=42"),
        ("--r20-pilot","--r22-pilot"),("servidor-unity-r20-","servidor-unity-r22-"),
        ("IA_UNITY_R20]","IA_UNITY_R22]"),("Piloto de 36 textos","Piloto de 36 textos y 6 bloques"),
        ("34 entradas de catálogo y 2 controles de menú; no traducción completa.","Catálogo, menú y tutorial; no traducción completa."),
        ("preparando 36 textos con OPUS","preparando catálogo, menú y tutorial con OPUS"),
        ("5*time.Minute","10*time.Minute")):
        if old not in s:raise ValueError("r22-stage-marker:"+old)
        s=s.replace(old,new)
    path.write_text(s,encoding="utf8")
    path=folder/"pilot_ui_windows_test.go";s=path.read_text(encoding="utf8")
    for old,new in (("TestUnityR20","TestUnityR22"),("ia-unity-r20-pilot-v1","ia-unity-r22-pilot-v1"),
        ("UNITY_R20_","UNITY_R22_"),('"rows":36','"rows":42'),(r'\"rows\":36',r'\"rows\":42')):
        if old not in s:raise ValueError("r22-test-marker:"+old)
        s=s.replace(old,new)
    s=once(s,' original,e:=os.ReadFile(menu);if e!=nil{t.Fatal(e)}',''' original,e:=os.ReadFile(menu);if e!=nil{t.Fatal(e)}
 quest:=filepath.Join(filepath.Dir(target),"Quests","_TUTOR__-LOC.txt")''')
    s=once(s,' assert("status","installed","")',''' qfirst,e:=os.ReadFile(quest);if e!=nil||!strings.Contains(string(qfirst),"QRC:")||strings.Contains(string(qfirst),"QBN:"){t.Fatal("quest locale not installed",e)}
 assert("status","installed","")''')
    s=once(s,' if _,e=os.Stat(target);!os.IsNotExist(e){t.Fatal("restore retained patch")}',''' if _,e=os.Stat(target);!os.IsNotExist(e){t.Fatal("restore retained patch")}
 if _,e=os.Stat(quest);!os.IsNotExist(e){t.Fatal("restore retained quest")}''')
    s=once(s,' if e!=nil||string(again)!=string(data){t.Fatal("reinstall drift",e)}',''' if e!=nil||string(again)!=string(data){t.Fatal("reinstall drift",e)}
 qagain,e:=os.ReadFile(quest);if e!=nil||string(qagain)!=string(qfirst){t.Fatal("quest reinstall drift",e)}''') if ' if e!=nil||string(again)!=string(data){t.Fatal("reinstall drift",e)}' in s else once(s,' again,e:=os.ReadFile(target);if e!=nil||string(again)!=string(data){t.Fatal("reinstall drift",e)}',''' again,e:=os.ReadFile(target);if e!=nil||string(again)!=string(data){t.Fatal("reinstall drift",e)}
 qagain,e:=os.ReadFile(quest);if e!=nil||string(qagain)!=string(qfirst){t.Fatal("quest reinstall drift",e)}''')
    s=once(s,'FROZEN_36_TEXT_INSTALL_RESTORE_REOPEN_PASS','FROZEN_36_TEXT_6_QUEST_INSTALL_RESTORE_REOPEN_PASS')
    path.write_text(s,encoding="utf8")
    print("UNITY_R22_STAGED_CATALOG_MENU_QUEST_UI")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("source","dest","worker"):p.add_argument("--"+name,required=True,type=Path)
    a=p.parse_args();stage(a.source,a.dest,a.worker)
