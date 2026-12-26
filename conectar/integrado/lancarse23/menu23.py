"""Apply only after R22, Chime and Unreal overlays."""
from pathlib import Path
import shutil,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"chime21"))
from menu21 import one
def apply(ui):
    ui=Path(ui);u=ui/"ui_windows.go";t=ui/"ui_theme_windows.go";p=ui/"conectar_windows.go";n=ui/"ui_nexas_windows.go"
    a=u.read_text("utf8")
    a=one(a,"cnBtns [5]uintptr","cnBtns [6]uintptr")
    a=one(a,"cnTab [6]cnTab","cnTab [7]cnTab")
    a=one(a,'"CHIME CFSI","UNREAL ENGINE"}','"CHIME CFSI","UNREAL ENGINE","LANCARSE"}')
    a=one(a,'{Label:"UNREAL ENGINE",X:10,Y:617,Width:116,Height:54,Command:322},','{Label:"UNREAL ENGINE",X:10,Y:617,Width:116,Height:54,Command:322},\n        {Label:"LANCARSE",X:132,Y:617,Width:116,Height:54,Command:323},')
    a=one(a,'case "UNREAL ENGINE":ui.cnBtns[4]=handle','case "UNREAL ENGINE":ui.cnBtns[4]=handle\n        case "LANCARSE":ui.cnBtns[5]=handle')
    a=one(a,'case 322:if lparam==ui.cnBtns[4]{iaSwitchProgram(ui,21)}','case 322:if lparam==ui.cnBtns[4]{iaSwitchProgram(ui,21)}\n        case 323:if lparam==ui.cnBtns[5]{iaSwitchProgram(ui,22)}')
    a=one(a,"Motor 22 Unreal Engine. Menú de tres columnas;","Motor 23 Lancarse. Menú de tres columnas;")
    b=t.read_text("utf8")
    for suffix in ("return iaEngineMenuLabels[id-301],true","return ui.cnPage==id-301"):
        b=one(b,"case 318,319,320,321,322: "+suffix,"case 318,319,320,321,322,323: "+suffix)
    c=p.read_text("utf8")
    c=one(c,'21:"Unreal Engine"}\nfunc cnHuella','21:"Unreal Engine",22:"LANCARSE"}\nfunc cnHuella')
    c=one(c,'func cnDescription(i int)string{','func cnDescription(i int)string{\n if i==22{return "[IA_LANCARSE] Motor 23 · LANCARSE V0.4.1 · perfil MT x64 v1.05. Inventario LPKG, tablas MTBL en UTF-16, OPUS local, memoria por juego, preparación de 15 segundos, prioridad de introducción, tutoriales, interfaz y nombres de objetos y cuatro rutas nativas durante la partida, paquetes originales intactos y F10. Instala y abre Lancarse IA.exe. Usa el idioma inglés del juego. Fase experimental: F10 por capas y cobertura en partida pendientes de validar."}')
    c=one(c,'info:=cnDetecta(p,ui.cnPage)','''if ui.cnPage==22{
  if _,e:=lancarseProfile(p);e!=nil{iaNEXASLog(ui,"[IA_LANCARSE_PERFIL_NO_VERIFICADO] "+iaSafeInstallCode(e.Error()));iaSet(ui.nexasStatus,"Perfil exacto no verificado; cierra el juego.");return}
  ui.nexasFile=p;ui.cnTab[6].status="Perfil Lancarse MT v1.05 verificado. Instala Lancarse IA.exe."
  iaNEXASLog(ui,"[IA_LANCARSE_PROFILE] MT x64 · 21 paquetes · 8219 entradas LCAC · tablas MTBL UTF-16 · OPUS local")
  iaSet(ui.nexasStatus,ui.cnTab[6].status);return
 }
 info:=cnDetecta(p,ui.cnPage)''')
    c=one(c,'func cnReport(ui *iaUI)string{','func cnReport(ui *iaUI)string{\n if ui.cnPage==22{if ui.nexasFile==""{return ui.nexasLogText};return ui.nexasLogText+lancarseServerReport(ui.nexasFile)}')
    c=one(c,'func cnStart(ui *iaUI){','func cnStart(ui *iaUI){\n if ui.cnPage==22{lancarseServerStart(ui);return}')
    d=n.read_text("utf8")
    d=one(d,'if r=="IA_NATIVA_INSTALADA"&&out!=""{','if ui.cnPage==22&&r=="IA_LANCARSE_ENTRADA_LISTA"&&out!=""{iaSet(ui.nexasStatus,"Abre Lancarse IA.exe. Selecciona inglés. F10 diagnóstico.");iaNEXASStatus(ui);return}\n if r=="IA_NATIVA_INSTALADA"&&out!=""{')
    for path,data in ((u,a),(t,b),(p,c),(n,d)):path.write_text(data,encoding="utf8")
    shutil.copyfile(HERE/"lancarse_integrated_windows.go",ui/"lancarse_integrated_windows.go")
    print("LANCARSE23_MENU_OVERLAY_OK",23)
