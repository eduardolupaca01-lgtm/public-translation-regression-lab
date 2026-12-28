"""Isolated motor 30 route; previous 29 routes left in place."""
from pathlib import Path
import shutil
HERE=Path(__file__).resolve().parent
def one(s,a,b):
 assert s.count(a)==1,(a,s.count(a))
 return s.replace(a,b,1)
def apply(ui):
 ui=Path(ui);u=ui/'ui_windows.go';t=ui/'ui_theme_windows.go';p=ui/'conectar_windows.go';n=ui/'ui_nexas_windows.go'
 a=u.read_text('utf8')
 a=one(a,'cnBtns [12]uintptr','cnBtns [13]uintptr')
 a=one(a,'cnTab [13]cnTab','cnTab [14]cnTab')
 a=one(a,'"ANIM","CONSTRUCT","DXLIB"}','"ANIM","CONSTRUCT","DXLIB","GSWIN"}')
 a=one(a,'{Label:"DXLIB",X:132,Y:757,Width:116,Height:54,Command:329},','{Label:"DXLIB",X:132,Y:757,Width:116,Height:54,Command:329},\n        {Label:"GSWIN",X:254,Y:757,Width:116,Height:54,Command:330},')
 a=one(a,'case "DXLIB":ui.cnBtns[11]=handle','case "DXLIB":ui.cnBtns[11]=handle\n        case "GSWIN":ui.cnBtns[12]=handle')
 a=one(a,'case 329:if lparam==ui.cnBtns[11]{iaSwitchProgram(ui,28)}','case 329:if lparam==ui.cnBtns[11]{iaSwitchProgram(ui,28)}\n        case 330:if lparam==ui.cnBtns[12]{iaSwitchProgram(ui,29)}')
 b=t.read_text('utf8')
 for tail in ('return iaEngineMenuLabels[id-301],true','return ui.cnPage==id-301'):
  b=one(b,'case 318,319,320,321,322,323,324,325,326,327,328,329: '+tail,'case 318,319,320,321,322,323,324,325,326,327,328,329,330: '+tail)
 c=p.read_text('utf8')
 c=one(c,'28:"DXLIB"}\nfunc cnHuella','28:"DXLIB",29:"GSWIN"}\nfunc cnHuella')
 c=one(c,'func cnDescription(i int)string{','func cnDescription(i int)string{\n if i==29{return "[IA_GSWIN] Motor 30 · GSWIN V0.1. DataPack5, SCW5, x86, perfil verificado, OPUS local, diálogos con voz, elecciones y menús nativos. GsWin IA.exe · F10 · EXE original, sin cuadros externos."}')
 c=one(c,'if ui.cnPage==28{\n if info,e:=dxlibProbe(p);','if ui.cnPage==29{\n if info,e:=gswinProbe(p);e!=nil{iaNEXASLog(ui,"[IA_GSWIN_NO_VERIFICADO] "+iaSafeInstallCode(e.Error()));iaSet(ui.nexasStatus,"No se verificó el perfil GSWIN x86. Selecciona el EXE original de Nozokibeya.");return}else{ui.nexasFile=p;ui.cnTab[13].status="Perfil GSWIN detectado. Instala GsWin IA.exe.";iaNEXASLog(ui,"[IA_GSWIN_DETECTADO] "+gswinSummary(info));iaSet(ui.nexasStatus,ui.cnTab[13].status);return}\n }\n if ui.cnPage==28{\n if info,e:=dxlibProbe(p);')
 c=one(c,'func cnReport(ui *iaUI)string{','func cnReport(ui *iaUI)string{\n if ui.cnPage==29{if ui.nexasFile==""{return ui.nexasLogText};return ui.nexasLogText+gswinReport(ui.nexasFile)}')
 c=one(c,'func cnStart(ui *iaUI){','func cnStart(ui *iaUI){\n if ui.cnPage==29{gswinStart(ui);return}')
 d=n.read_text('utf8')
 d=one(d,'if ui.cnPage==28&&r=="IA_DXLIB_ENTRADA_LISTA"&&out!=""{','if ui.cnPage==29&&r=="IA_GSWIN_ENTRADA_LISTA"&&out!=""{iaSet(ui.nexasStatus,"Abre GsWin IA.exe. F10 muestra la cobertura nativa.");iaNEXASStatus(ui);return}\n if ui.cnPage==28&&r=="IA_DXLIB_ENTRADA_LISTA"&&out!=""{')
 for path,data in ((u,a),(t,b),(p,c),(n,d)):path.write_text(data,encoding='utf8')
 shutil.copyfile(HERE/'gswin_integrated_windows.go',ui/'gswin_integrated_windows.go')
 shutil.copyfile(HERE/'gswin_profile_windows_test.go',ui/'gswin_profile_windows_test.go')
 print('GSWIN30_MENU_OVERLAY_OK',30)
