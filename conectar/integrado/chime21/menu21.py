"""Apply Motor 21 to a disposable copy AFTER the proven 20-engine overlay.

Never modify the old adapters or their payload. Installation of the dedicated
Chime entry is gated on the exact verified game profile.
"""
from pathlib import Path
import re
import shutil
import sys

HERE=Path(__file__).resolve().parent
ROWS=[
 [("SIGLUS","iaCmdMenuSiglus"),("CHIME CFSI","321"),("REN'PY","iaCmdMenuRenpy")],
 [("VISUAL NOVEL","iaCmdMenuVisualNovel"),("RPG","iaCmdMenuRPG"),("WEB","iaCmdMenuWEB")],
 [("BGI","iaCmdMenuBGI"),("GODOT","iaCmdMenuGodot"),("UNITY","iaCmdMenuUnity")],
 [("SOFTPAL","iaCmdMenuSoftpal"),("FLASH","iaCmdMenuFlash"),("SRPG","iaCmdMenuSRPG")],
 [("CATSYSTEM2","iaCmdMenuCat"),("WOLF RPG","318"),("RPG BAKIN","319")],
 [("QLIE","iaCmdMenuQLIE"),("MAGES","iaCmdMenuMAGES"),("REALLIVE","iaCmdMenuREALLIVE")],
 [("TYRANO","iaCmdMenuTYRANO"),("NEXAS","iaCmdMenuNEXAS"),("JAVASCRIPT","320")],
]
def one(s,a,b):
    if s.count(a)!=1:raise ValueError(f"CHIME21_PRECONDITION: {a[:120]} ({s.count(a)})")
    return s.replace(a,b)

def apply(ui):
    ui=Path(ui)
    u=ui/"ui_windows.go";t=ui/"ui_theme_windows.go";p=ui/"conectar_windows.go";n=ui/"ui_nexas_windows.go"
    # Calculate edits first; no writing until all exact preconditions pass.
    a=u.read_text("utf8")
    a=one(a,"cnBtns [3]uintptr","cnBtns [4]uintptr")
    a=one(a,"cnTab [4]cnTab","cnTab [5]cnTab")
    a=one(a,'"NEXAS","WOLF RPG","RPG BAKIN","JAVASCRIPT"}','"NEXAS","WOLF RPG","RPG BAKIN","JAVASCRIPT","CHIME CFSI"}')
    match=re.search(r"func iaEngineMenuLayout\(\) \[\]iaEngineMenuItem \{.*?\n\}",a,re.S)
    if match is None: raise ValueError("CHIME21_MENU_LAYOUT")
    old=match.group()
    existing=re.findall(r'Label:"([^"]+)"',old)
    new=[name for row in ROWS for name,_ in row]
    if len(existing)!=20 or set(existing)|{"CHIME CFSI"}!=set(new):raise ValueError("CHIME21_MENU_BASE")
    entries=[]
    for row,items in enumerate(ROWS):
        for col,(name,command) in enumerate(items):
            entries.append(f'        {{Label:"{name}",X:{10+122*col},Y:{127+70*row},Width:116,Height:54,Command:{command}}},')
    a=one(a,old,"func iaEngineMenuLayout() []iaEngineMenuItem {\n    return []iaEngineMenuItem{\n"+"\n".join(entries)+"\n    }\n}")
    a=one(a,'case "JAVASCRIPT":ui.cnBtns[2]=handle','case "JAVASCRIPT":ui.cnBtns[2]=handle\n        case "CHIME CFSI":ui.cnBtns[3]=handle')
    a=one(a,'case 320:if lparam==ui.cnBtns[2]{iaSwitchProgram(ui,19)}','case 320:if lparam==ui.cnBtns[2]{iaSwitchProgram(ui,19)}\n        case 321:if lparam==ui.cnBtns[3]{iaSwitchProgram(ui,20)}')
    a=one(a,"if x>=230{x+=iaContentOffset}","if x>=230{if _,nav:=iaNavigationCaption(id);!nav{x+=iaContentOffset}}")
    a=one(a,"Menú de dos columnas;","Motor 21 Chime CFSI. Menú de tres columnas;")
    b=t.read_text("utf8")
    b=one(b,"case 318,319,320: return iaEngineMenuLabels[id-301],true","case 318,319,320,321: return iaEngineMenuLabels[id-301],true")
    b=one(b,"case 318,319,320: return ui.cnPage==id-301","case 318,319,320,321: return ui.cnPage==id-301")
    b=one(b,"iaThemeFontButton uintptr","iaThemeFontButton uintptr\n    iaThemeFontNav uintptr")
    b=one(b,"iaThemeFontButton=iaFont(18,700)","iaThemeFontButton=iaFont(18,700)\n    iaThemeFontNav=iaFont(14,700)")
    b=one(b,"iaThemeFontButton,iaThemeFontSection,","iaThemeFontButton,iaThemeFontSection,iaThemeFontNav,")
    b=one(b,'if klass=="STATIC"&&font!=0{','if _,nav:=iaNavigationCaption(id);nav{font=iaThemeFontNav}\n    if klass=="STATIC"&&font!=0{')
    b=one(b,'if iaIsVisualNovelButton(id)||iaIsSoftpalButton(id)||iaIsCatButton(id)||iaIsQLIEButton(id)||iaIsMAGESButton(id)||iaIsREALLIVEButton(id)||iaIsTYRANOButton(id)||iaIsNEXASButton(id){previousFont,_,_=iaGdi.NewProc("SelectObject").Call(data.Device,iaThemeFontButton)}',
          'if _,nav:=iaNavigationCaption(id);nav{previousFont,_,_=iaGdi.NewProc("SelectObject").Call(data.Device,iaThemeFontNav)}else if iaIsVisualNovelButton(id)||iaIsSoftpalButton(id)||iaIsCatButton(id)||iaIsQLIEButton(id)||iaIsMAGESButton(id)||iaIsREALLIVEButton(id)||iaIsTYRANOButton(id)||iaIsNEXASButton(id){previousFont,_,_=iaGdi.NewProc("SelectObject").Call(data.Device,iaThemeFontButton)}')
    c=p.read_text("utf8")
    c=one(c,'19:"JavaScript"}\nfunc cnHuella','19:"JavaScript",20:"Chime CFSI"}\nfunc cnHuella')
    c=one(c,'func cnDescription(i int)string{','func cnDescription(i int)string{\n if i==20{return "[IA_CHIME] Motor 21 · Chime CFSI · V0.11 · catálogo indexado, inventario de recursos, OPUS local, memoria por juego y panel F10. Instala y abre Chime IA.exe. Arranque breve; Mayús para preparar todo. Insignia morada superior derecha; F10 despliega y recoge el panel en ventana o sin bordes; modo exclusivo se cambia temporalmente y se restaura al cerrar. Ctrl al abrir: ventana normal. Catálogo dinámico y recibo de instalación."}')
    c=one(c,'info:=cnDetecta(p,ui.cnPage)','''if ui.cnPage==20{
  if e:=chimeProbeCheckExe(p);e!=nil{iaNEXASLog(ui,"[IA_CHIME_PERFIL_NO_VERIFICADO] "+iaSafeInstallCode(e.Error()));iaSet(ui.nexasStatus,"Perfil exacto no verificado.");return}
  result,e:=chimeInspect(p)
  if e!=nil{iaNEXASLog(ui,"[IA_CHIME_NO_VERIFICADO] "+iaSafeInstallCode(e.Error()));iaSet(ui.nexasStatus,"No se verificaron los recursos.");return}
  v,e:=chimeVariants(filepath.Dir(p))
  if e!=nil{iaNEXASLog(ui,"[IA_CHIME_CATALOGO_NO_VERIFICADO] "+iaSafeInstallCode(e.Error()));iaSet(ui.nexasStatus,"Catálogo no verificado.");return}
  if _,e:=chimeOwnedPack(filepath.Dir(p),v);e!=nil{iaNEXASLog(ui,"[IA_CHIME_PAQUETE_AJENO] "+iaSafeInstallCode(e.Error()));iaSet(ui.nexasStatus,"Paquete externo conservado.");return}
  ui.nexasFile=p;iaNEXASLog(ui,"[IA_CHIME_RECURSOS] "+result);iaNEXASLog(ui,fmt.Sprintf("[IA_CHIME_CANDIDATOS] %d entradas del catálogo; lectura consecutiva verificada.",v.Entries));ui.cnTab[4].status="Recursos verificados. Instala Chime IA.exe con el juego cerrado.";iaSet(ui.nexasStatus,ui.cnTab[4].status);return
 }
 info:=cnDetecta(p,ui.cnPage)''')
    c=one(c,'func cnReport(ui *iaUI)string{','func cnReport(ui *iaUI)string{\n if ui.cnPage==20{if ui.nexasFile==""{return ui.nexasLogText};return ui.nexasLogText+chimeServerReport(ui.nexasFile)}')
    c=one(c,'func cnStart(ui *iaUI){','func cnStart(ui *iaUI){\n if ui.cnPage==20{chimeServerStart(ui);return}') # independent, not the WOLF worker
    d=n.read_text("utf8")
    d=one(d,'if r=="IA_NATIVA_INSTALADA"&&out!=""{','if ui.cnPage==20&&r=="IA_CHIME_ENTRADA_LISTA"&&out!=""{iaSet(ui.nexasStatus,"Abre Chime IA.exe. F10 diagnóstico; Mayús prepara todo.");iaNEXASStatus(ui);return}\n if r=="IA_NATIVA_INSTALADA"&&out!=""{')
    for path,data in ((u,a),(t,b),(p,c),(n,d)):path.write_text(data,encoding="utf8")
    for name in ("chime_inspect.go","chime_probe.go","chime_safe.go","chime_ordered.go","chime_locale.go","chime_payload.go","chime_receipt.go","chime_windows_common.go","chime_integrated_windows.go"):
        shutil.copyfile(HERE/name,ui/name)
    print("CHIME21_MENU_OVERLAY_OK",len(new))
if __name__=="__main__":apply(Path(sys.argv[1]) if len(sys.argv)>1 else Path("cmd/servidor"))
