"""Add a new page without changing any existing engine implementation."""
from pathlib import Path
import shutil,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"chime21"))
from menu21 import one
def apply(ui):
    ui=Path(ui);u=ui/"ui_windows.go";t=ui/"ui_theme_windows.go";p=ui/"conectar_windows.go";n=ui/"ui_nexas_windows.go"
    a=u.read_text("utf8")
    a=one(a,"cnBtns [4]uintptr","cnBtns [5]uintptr")
    a=one(a,"cnTab [5]cnTab","cnTab [6]cnTab")
    a=one(a,'"JAVASCRIPT","CHIME CFSI"}','"JAVASCRIPT","CHIME CFSI","UNREAL ENGINE"}')
    a=one(a,'{Label:"JAVASCRIPT",X:254,Y:547,Width:116,Height:54,Command:320},','{Label:"JAVASCRIPT",X:254,Y:547,Width:116,Height:54,Command:320},\n        {Label:"UNREAL ENGINE",X:10,Y:617,Width:116,Height:54,Command:322},')
    a=one(a,'case "CHIME CFSI":ui.cnBtns[3]=handle','case "CHIME CFSI":ui.cnBtns[3]=handle\n        case "UNREAL ENGINE":ui.cnBtns[4]=handle')
    a=one(a,'case 321:if lparam==ui.cnBtns[3]{iaSwitchProgram(ui,20)}','case 321:if lparam==ui.cnBtns[3]{iaSwitchProgram(ui,20)}\n        case 322:if lparam==ui.cnBtns[4]{iaSwitchProgram(ui,21)}')
    a=one(a,"Motor 21 Chime CFSI. Menú de tres columnas;","Motor 22 Unreal Engine. Menú de tres columnas;")
    b=t.read_text("utf8")
    for suffix in ("return iaEngineMenuLabels[id-301],true","return ui.cnPage==id-301"):
        b=one(b,"case 318,319,320,321: "+suffix,"case 318,319,320,321,322: "+suffix)
    c=p.read_text("utf8")
    c=one(c,'20:"Chime CFSI"}\nfunc cnHuella','20:"Chime CFSI",21:"Unreal Engine"}\nfunc cnHuella')
    c=one(c,'func cnDescription(i int)string{','func cnDescription(i int)string{\n if i==21{return "[IA_UNREAL] Motor 22 · Unreal Engine · V0.4 · perfil Dice UE5.2.1 x64. Catálogos, guiones completos, barrido ADV completo y anticipación de escenas, hooks de entrada y recuperación de fallos UE4SS; OPUS local, memoria, F10 y sustitución nativa experimental. Instala y abre Unreal IA.exe. Mantén Mayús para preparar más; Ctrl para modo estático. No modifica PAK/UCAS originales."}')
    c=one(c,'info:=cnDetecta(p,ui.cnPage)','''if ui.cnPage==21{
  if _,e:=unrealProfile(p);e!=nil{iaNEXASLog(ui,"[IA_UNREAL_PERFIL_NO_VERIFICADO] "+iaSafeInstallCode(e.Error()));iaSet(ui.nexasStatus,"Perfil exacto no verificado.");return}
  ui.nexasFile=p;ui.cnTab[5].status="Perfil UE5.2.1 Dice verificado. Instala Unreal IA.exe con el juego cerrado."
  iaNEXASLog(ui,"[IA_UNREAL_PROFILE] Dice UE5.2.1 x64 · PAK + IoStore · local OPUS · runtime experimental")
  iaSet(ui.nexasStatus,ui.cnTab[5].status);return
 }
 info:=cnDetecta(p,ui.cnPage)''')
    c=one(c,'func cnReport(ui *iaUI)string{','func cnReport(ui *iaUI)string{\n if ui.cnPage==21{if ui.nexasFile==""{return ui.nexasLogText};return ui.nexasLogText+unrealServerReport(ui.nexasFile)}')
    c=one(c,'func cnStart(ui *iaUI){','func cnStart(ui *iaUI){\n if ui.cnPage==21{unrealServerStart(ui);return}')
    d=n.read_text("utf8")
    d=one(d,'if r=="IA_NATIVA_INSTALADA"&&out!=""{','if ui.cnPage==21&&r=="IA_UNREAL_ENTRADA_LISTA"&&out!=""{iaSet(ui.nexasStatus,"Abre Unreal IA.exe. F10 diagnóstico; Mayús prepara más.");iaNEXASStatus(ui);return}\n if r=="IA_NATIVA_INSTALADA"&&out!=""{')
    for path,data in ((u,a),(t,b),(p,c),(n,d)):path.write_text(data,encoding="utf8")
    shutil.copyfile(HERE/"unreal_integrated_windows.go",ui/"unreal_integrated_windows.go")
    print("UNREAL22_MENU_OVERLAY_OK",22)
