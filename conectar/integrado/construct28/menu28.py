"""Add one new button and isolated installer routes after the existing 27."""
from pathlib import Path
import shutil
HERE=Path(__file__).resolve().parent
def one(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b,1)
def apply(ui):
    ui=Path(ui);u=ui/'ui_windows.go';t=ui/'ui_theme_windows.go';p=ui/'conectar_windows.go';n=ui/'ui_nexas_windows.go'
    a=u.read_text('utf8')
    a=one(a,'cnBtns [10]uintptr','cnBtns [11]uintptr')
    a=one(a,'cnTab [11]cnTab','cnTab [12]cnTab')
    a=one(a,'"UNREAL ENGINE","LANCARSE","KIRIKIRI","GAME MAKER","GUST ENGINE","ANIM"}','"UNREAL ENGINE","LANCARSE","KIRIKIRI","GAME MAKER","GUST ENGINE","ANIM","CONSTRUCT"}')
    a=one(a,'{Label:"ANIM",X:254,Y:687,Width:116,Height:54,Command:327},','{Label:"ANIM",X:254,Y:687,Width:116,Height:54,Command:327},\n        {Label:"CONSTRUCT",X:10,Y:757,Width:116,Height:54,Command:328},')
    a=one(a,'case "ANIM":ui.cnBtns[9]=handle','case "ANIM":ui.cnBtns[9]=handle\n        case "CONSTRUCT":ui.cnBtns[10]=handle')
    a=one(a,'case 327:if lparam==ui.cnBtns[9]{iaSwitchProgram(ui,26)}','case 327:if lparam==ui.cnBtns[9]{iaSwitchProgram(ui,26)}\n        case 328:if lparam==ui.cnBtns[10]{iaSwitchProgram(ui,27)}')
    b=t.read_text('utf8')
    for tail in ('return iaEngineMenuLabels[id-301],true','return ui.cnPage==id-301'):
        b=one(b,'case 318,319,320,321,322,323,324,325,326,327: '+tail,'case 318,319,320,321,322,323,324,325,326,327,328: '+tail)
    c=p.read_text('utf8')
    c=one(c,'24:"GAME MAKER",25:"GUST ENGINE",26:"ANIM"}\nfunc cnHuella','24:"GAME MAKER",25:"GUST ENGINE",26:"ANIM",27:"CONSTRUCT"}\nfunc cnHuella')
    c=one(c,'func cnDescription(i int)string{','func cnDescription(i int)string{\n if i==27{return "[IA_CONSTRUCT] Motor 28 · CONSTRUCT V0.2. Construct 3 conservado + Classic x86, render Text nativo, OPUS local, memoria y preparación inicial máxima 15 s. Construct IA.exe · F10 · EXE original, sin cuadros de traducción externos."}')
    c=one(c,'info:=cnDetecta(p,ui.cnPage)','''if ui.cnPage==27{
 if info,e:=constructProbe(p);e!=nil{iaNEXASLog(ui,"[IA_CONSTRUCT_NO_VERIFICADO] "+iaSafeInstallCode(e.Error()));iaSet(ui.nexasStatus,"No se verificó el perfil Construct 3 o Classic.");return}else{ui.nexasFile=p;ui.cnTab[11].status="Perfil CONSTRUCT detectado. Instala Construct IA.exe.";iaNEXASLog(ui,"[IA_CONSTRUCT_DETECTADO] "+constructSummary(info));iaSet(ui.nexasStatus,ui.cnTab[11].status);return}
 }
 info:=cnDetecta(p,ui.cnPage)''')
    c=one(c,'func cnReport(ui *iaUI)string{','func cnReport(ui *iaUI)string{\n if ui.cnPage==27{if ui.nexasFile==""{return ui.nexasLogText};return ui.nexasLogText+constructReport(ui.nexasFile)}')
    c=one(c,'func cnStart(ui *iaUI){','func cnStart(ui *iaUI){\n if ui.cnPage==27{constructStart(ui);return}')
    d=n.read_text('utf8')
    d=one(d,'if ui.cnPage==26&&r=="IA_ANIM_ENTRADA_LISTA"&&out!=""{','if ui.cnPage==27&&r=="IA_CONSTRUCT_ENTRADA_LISTA"&&out!=""{iaSet(ui.nexasStatus,"Abre Construct IA.exe. F10 muestra la cobertura nativa.");iaNEXASStatus(ui);return}\n if ui.cnPage==26&&r=="IA_ANIM_ENTRADA_LISTA"&&out!=""{')
    for path,data in ((u,a),(t,b),(p,c),(n,d)):path.write_text(data,encoding='utf8')
    shutil.copyfile(HERE/'construct_integrated_windows.go',ui/'construct_integrated_windows.go')
    print('CONSTRUCT28_MENU_OVERLAY_OK',28)
