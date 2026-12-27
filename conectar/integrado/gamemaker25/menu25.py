"""Add GAME MAKER page after the verified previous 24 overlays."""
from pathlib import Path
import shutil
HERE=Path(__file__).resolve().parent
def one(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b,1)
def apply(ui):
    ui=Path(ui);u=ui/'ui_windows.go';t=ui/'ui_theme_windows.go';p=ui/'conectar_windows.go';n=ui/'ui_nexas_windows.go'
    a=u.read_text('utf8')
    a=one(a,'cnBtns [7]uintptr','cnBtns [8]uintptr')
    a=one(a,'cnTab [8]cnTab','cnTab [9]cnTab')
    a=one(a,'"UNREAL ENGINE","LANCARSE","KIRIKIRI"}','"UNREAL ENGINE","LANCARSE","KIRIKIRI","GAME MAKER"}')
    a=one(a,'{Label:"KIRIKIRI",X:254,Y:617,Width:116,Height:54,Command:324},','{Label:"KIRIKIRI",X:254,Y:617,Width:116,Height:54,Command:324},\n        {Label:"GAME MAKER",X:10,Y:687,Width:116,Height:54,Command:325},')
    a=one(a,'case "KIRIKIRI":ui.cnBtns[6]=handle','case "KIRIKIRI":ui.cnBtns[6]=handle\n        case "GAME MAKER":ui.cnBtns[7]=handle')
    a=one(a,'case 324:if lparam==ui.cnBtns[6]{iaSwitchProgram(ui,23)}','case 324:if lparam==ui.cnBtns[6]{iaSwitchProgram(ui,23)}\n        case 325:if lparam==ui.cnBtns[7]{iaSwitchProgram(ui,24)}')
    a=one(a,'Motor 24 KIRIKIRI. Menú de tres columnas;','Motor 25 Game Maker. Menú de tres columnas;')
    b=t.read_text('utf8')
    for tail in ('return iaEngineMenuLabels[id-301],true','return ui.cnPage==id-301'):
        b=one(b,'case 318,319,320,321,322,323,324: '+tail,'case 318,319,320,321,322,323,324,325: '+tail)
    c=p.read_text('utf8')
    c=one(c,'22:"LANCARSE",23:"KIRIKIRI"}\nfunc cnHuella','22:"LANCARSE",23:"KIRIKIRI",24:"GAME MAKER"}\nfunc cnHuella')
    c=one(c,'func cnDescription(i int)string{','func cnDescription(i int)string{\n if i==24{return "[IA_GAME_MAKER] Motor 25 · Game Maker V0.3. Letras compatibles y mejor ancho de diálogo. Pixel Game Maker MV x86, detección TextData nativa. Instala Game Maker IA.exe. OPUS local, preparación en segundo plano y F10. Sin cuadros de texto externos; originales intactos."}')
    c=one(c,'info:=cnDetecta(p,ui.cnPage)','''if ui.cnPage==24{
 if info,e:=pgProbe(p);e!=nil{iaNEXASLog(ui,"[IA_GAME_MAKER_NO_VERIFICADO] "+iaSafeInstallCode(e.Error()));iaSet(ui.nexasStatus,"No se verificó Game Maker.");return}else{ui.nexasFile=p;ui.cnTab[8].status="Perfil GAME MAKER detectado. Instala Game Maker IA.exe.";iaNEXASLog(ui,"[IA_GAME_MAKER_DETECTADO] "+pgSummary(info));iaSet(ui.nexasStatus,ui.cnTab[8].status);return}
 }
 info:=cnDetecta(p,ui.cnPage)''')
    c=one(c,'func cnReport(ui *iaUI)string{','func cnReport(ui *iaUI)string{\n if ui.cnPage==24{if ui.nexasFile==""{return ui.nexasLogText};return ui.nexasLogText+pgReport(ui.nexasFile)}')
    c=one(c,'func cnStart(ui *iaUI){','func cnStart(ui *iaUI){\n if ui.cnPage==24{pgStart(ui);return}')
    d=n.read_text('utf8')
    d=one(d,'if r=="IA_NATIVA_INSTALADA"&&out!=""{','if ui.cnPage==24&&r=="IA_GAME_MAKER_ENTRADA_LISTA"&&out!=""{iaSet(ui.nexasStatus,"Abre Game Maker IA.exe. F10 muestra el estado del motor y los reemplazos.");iaNEXASStatus(ui);return}\n if r=="IA_NATIVA_INSTALADA"&&out!=""{')
    for path,data in ((u,a),(t,b),(p,c),(n,d)):path.write_text(data,encoding='utf8')
    shutil.copyfile(HERE/'gamemaker_integrated_windows.go',ui/'gamemaker_integrated_windows.go')
    print('GAME_MAKER25_MENU_OVERLAY_OK',25)

