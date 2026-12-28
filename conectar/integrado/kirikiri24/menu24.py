"""Add KIRIKIRI page after the verified previous 23 overlays."""
from pathlib import Path
import shutil
HERE=Path(__file__).resolve().parent
def one(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b,1)
def apply(ui):
    ui=Path(ui);u=ui/'ui_windows.go';t=ui/'ui_theme_windows.go';p=ui/'conectar_windows.go';n=ui/'ui_nexas_windows.go'
    a=u.read_text('utf8')
    a=one(a,'cnBtns [6]uintptr','cnBtns [7]uintptr')
    a=one(a,'cnTab [7]cnTab','cnTab [8]cnTab')
    a=one(a,'"UNREAL ENGINE","LANCARSE"}','"UNREAL ENGINE","LANCARSE","KIRIKIRI"}')
    a=one(a,'{Label:"LANCARSE",X:132,Y:617,Width:116,Height:54,Command:323},','{Label:"LANCARSE",X:132,Y:617,Width:116,Height:54,Command:323},\n        {Label:"KIRIKIRI",X:254,Y:617,Width:116,Height:54,Command:324},')
    a=one(a,'case "LANCARSE":ui.cnBtns[5]=handle','case "LANCARSE":ui.cnBtns[5]=handle\n        case "KIRIKIRI":ui.cnBtns[6]=handle')
    a=one(a,'case 323:if lparam==ui.cnBtns[5]{iaSwitchProgram(ui,22)}','case 323:if lparam==ui.cnBtns[5]{iaSwitchProgram(ui,22)}\n        case 324:if lparam==ui.cnBtns[6]{iaSwitchProgram(ui,23)}')
    a=one(a,'Motor 23 Lancarse. Menú de tres columnas;','Motor 24 KIRIKIRI. Menú de tres columnas;')
    b=t.read_text('utf8')
    for tail in ('return iaEngineMenuLabels[id-301],true','return ui.cnPage==id-301'):
        b=one(b,'case 318,319,320,321,322,323: '+tail,'case 318,319,320,321,322,323,324: '+tail)
    c=p.read_text('utf8')
    c=one(c,'22:"LANCARSE"}\nfunc cnHuella','22:"LANCARSE",23:"KIRIKIRI"}\nfunc cnHuella')
    c=one(c,'func cnDescription(i int)string{','func cnDescription(i int)string{\n if i==23{return "[IA_KIRIKIRI] Motor 24 · KiriKiri 2/Z · V0.17 experimental. Arranque original, puente KAG nativo con caché de escenas y avance rápido, OPUS local, memoria por juego, F10 aislado del juego muestra conexión y reemplazos. El texto se entrega al juego sin cuadros de traducción externos. Instala KiriKiri IA.exe. Las firmas y originales no se modifican. Shift inicia sin puente. Ctrl usa el idioma del sistema."}')
    c=one(c,'info:=cnDetecta(p,ui.cnPage)','''if ui.cnPage==23{
 if info,e:=kiriProbe(p);e!=nil{iaNEXASLog(ui,"[IA_KIRIKIRI_NO_VERIFICADO] "+iaSafeInstallCode(e.Error()));iaSet(ui.nexasStatus,"No se verificó KiriKiri.");return}else{ui.nexasFile=p;ui.cnTab[7].status="Perfil KIRIKIRI detectado. Instala KiriKiri IA.exe.";iaNEXASLog(ui,"[IA_KIRIKIRI_DETECTADO] "+kiriSummary(info));iaSet(ui.nexasStatus,ui.cnTab[7].status);return}
 }
 info:=cnDetecta(p,ui.cnPage)''')
    c=one(c,'func cnReport(ui *iaUI)string{','func cnReport(ui *iaUI)string{\n if ui.cnPage==23{if ui.nexasFile==""{return ui.nexasLogText};return ui.nexasLogText+kiriReport(ui.nexasFile)}')
    c=one(c,'func cnStart(ui *iaUI){','func cnStart(ui *iaUI){\n if ui.cnPage==23{kiriStart(ui);return}')
    d=n.read_text('utf8')
    d=one(d,'if r=="IA_NATIVA_INSTALADA"&&out!=""{','if ui.cnPage==23&&r=="IA_KIRIKIRI_ENTRADA_LISTA"&&out!=""{iaSet(ui.nexasStatus,"Abre KiriKiri IA.exe. F10 muestra el estado del motor y los reemplazos.");iaNEXASStatus(ui);return}\n if r=="IA_NATIVA_INSTALADA"&&out!=""{')
    for path,data in ((u,a),(t,b),(p,c),(n,d)):path.write_text(data,encoding='utf8')
    shutil.copyfile(HERE/'kirikiri_integrated_windows.go',ui/'kirikiri_integrated_windows.go')
    print('KIRIKIRI24_MENU_OVERLAY_OK',24)

