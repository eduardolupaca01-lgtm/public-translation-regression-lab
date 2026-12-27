"""Add GUST ENGINE in the ninth row's second column."""
from pathlib import Path
import shutil
HERE=Path(__file__).resolve().parent
def one(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b,1)
def apply(ui):
    ui=Path(ui);u=ui/'ui_windows.go';t=ui/'ui_theme_windows.go';p=ui/'conectar_windows.go';n=ui/'ui_nexas_windows.go'
    a=u.read_text('utf8')
    a=one(a,'cnBtns [8]uintptr','cnBtns [9]uintptr')
    a=one(a,'cnTab [9]cnTab','cnTab [10]cnTab')
    a=one(a,'"UNREAL ENGINE","LANCARSE","KIRIKIRI","GAME MAKER"}','"UNREAL ENGINE","LANCARSE","KIRIKIRI","GAME MAKER","GUST ENGINE"}')
    a=one(a,'{Label:"GAME MAKER",X:10,Y:687,Width:116,Height:54,Command:325},','{Label:"GAME MAKER",X:10,Y:687,Width:116,Height:54,Command:325},\n        {Label:"GUST ENGINE",X:132,Y:687,Width:116,Height:54,Command:326},')
    a=one(a,'case "GAME MAKER":ui.cnBtns[7]=handle','case "GAME MAKER":ui.cnBtns[7]=handle\n        case "GUST ENGINE":ui.cnBtns[8]=handle')
    a=one(a,'case 325:if lparam==ui.cnBtns[7]{iaSwitchProgram(ui,24)}','case 325:if lparam==ui.cnBtns[7]{iaSwitchProgram(ui,24)}\n        case 326:if lparam==ui.cnBtns[8]{iaSwitchProgram(ui,25)}')
    a=one(a,'Motor 25 Game Maker. Menú de tres columnas;','Motor 26 GUST ENGINE. Menú de tres columnas;')
    b=t.read_text('utf8')
    for tail in ('return iaEngineMenuLabels[id-301],true','return ui.cnPage==id-301'):
        b=one(b,'case 318,319,320,321,322,323,324,325: '+tail,'case 318,319,320,321,322,323,324,325,326: '+tail)
    c=p.read_text('utf8')
    c=one(c,'22:"LANCARSE",23:"KIRIKIRI",24:"GAME MAKER"}\nfunc cnHuella','22:"LANCARSE",23:"KIRIKIRI",24:"GAME MAKER",25:"GUST ENGINE"}\nfunc cnHuella')
    c=one(c,'func cnDescription(i int)string{','func cnDescription(i int)string{\n if i==25{return "[IA_GUST] Motor 26 · GUST ENGINE V0.2. Perfil FT x64, tabla ENG XML.E. Diálogos, misiones, objetos, habilidades, menú y combate nativos. Gust Engine IA.exe · OPUS local · F10. Perfil FT verificado: preparación inicial de 15 segundos, traducción en vivo y refresco nativo sin cuadros externos. Otros perfiles: recursos preparados."}')
    c=one(c,'info:=cnDetecta(p,ui.cnPage)','''if ui.cnPage==25{
 if info,e:=gustProbe(p);e!=nil{iaNEXASLog(ui,"[IA_GUST_NO_VERIFICADO] "+iaSafeInstallCode(e.Error()));iaSet(ui.nexasStatus,"No se verificó el perfil GUST ENGINE.");return}else{ui.nexasFile=p;ui.cnTab[9].status="Perfil GUST ENGINE detectado. Instala Gust Engine IA.exe.";iaNEXASLog(ui,"[IA_GUST_DETECTADO] "+gustSummary(info));iaSet(ui.nexasStatus,ui.cnTab[9].status);return}
 }
 info:=cnDetecta(p,ui.cnPage)''')
    c=one(c,'func cnReport(ui *iaUI)string{','func cnReport(ui *iaUI)string{\n if ui.cnPage==25{if ui.nexasFile==""{return ui.nexasLogText};return ui.nexasLogText+gustReport(ui.nexasFile)}')
    c=one(c,'func cnStart(ui *iaUI){','func cnStart(ui *iaUI){\n if ui.cnPage==25{gustStart(ui);return}')
    d=n.read_text('utf8')
    d=one(d,'if r=="IA_NATIVA_INSTALADA"&&out!=""{','if ui.cnPage==25&&r=="IA_GUST_ENTRADA_LISTA"&&out!=""{iaSet(ui.nexasStatus,"Abre Gust Engine IA.exe. F10 muestra mensajes preparados y aplicados.");iaNEXASStatus(ui);return}\n if r=="IA_NATIVA_INSTALADA"&&out!=""{')
    for path,data in ((u,a),(t,b),(p,c),(n,d)):path.write_text(data,encoding='utf8')
    shutil.copyfile(HERE/'gust_integrated_windows.go',ui/'gust_integrated_windows.go')
    print('GUST26_MENU_OVERLAY_OK',26)
