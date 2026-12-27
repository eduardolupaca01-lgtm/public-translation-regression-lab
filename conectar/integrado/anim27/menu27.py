"""Only the previously empty ninth row, third column, and new dispatch."""
from pathlib import Path
import shutil
HERE=Path(__file__).resolve().parent
def one(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b,1)
def apply(ui):
    ui=Path(ui);u=ui/'ui_windows.go';t=ui/'ui_theme_windows.go';p=ui/'conectar_windows.go';n=ui/'ui_nexas_windows.go'
    a=u.read_text('utf8')
    a=one(a,'cnBtns [9]uintptr','cnBtns [10]uintptr')
    a=one(a,'cnTab [10]cnTab','cnTab [11]cnTab')
    a=one(a,'"UNREAL ENGINE","LANCARSE","KIRIKIRI","GAME MAKER","GUST ENGINE"}','"UNREAL ENGINE","LANCARSE","KIRIKIRI","GAME MAKER","GUST ENGINE","ANIM"}')
    a=one(a,'{Label:"GUST ENGINE",X:132,Y:687,Width:116,Height:54,Command:326},','{Label:"GUST ENGINE",X:132,Y:687,Width:116,Height:54,Command:326},\n        {Label:"ANIM",X:254,Y:687,Width:116,Height:54,Command:327},')
    a=one(a,'case "GUST ENGINE":ui.cnBtns[8]=handle','case "GUST ENGINE":ui.cnBtns[8]=handle\n        case "ANIM":ui.cnBtns[9]=handle')
    a=one(a,'case 326:if lparam==ui.cnBtns[8]{iaSwitchProgram(ui,25)}','case 326:if lparam==ui.cnBtns[8]{iaSwitchProgram(ui,25)}\n        case 327:if lparam==ui.cnBtns[9]{iaSwitchProgram(ui,26)}')
    b=t.read_text('utf8')
    for tail in ('return iaEngineMenuLabels[id-301],true','return ui.cnPage==id-301'):
        b=one(b,'case 318,319,320,321,322,323,324,325,326: '+tail,'case 318,319,320,321,322,323,324,325,326,327: '+tail)
    c=p.read_text('utf8')
    c=one(c,'22:"LANCARSE",23:"KIRIKIRI",24:"GAME MAKER",25:"GUST ENGINE"}\nfunc cnHuella','22:"LANCARSE",23:"KIRIKIRI",24:"GAME MAKER",25:"GUST ENGINE",26:"ANIM"}\nfunc cnHuella')
    c=one(c,'func cnDescription(i int)string{','func cnDescription(i int)string{\n if i==26{return "[IA_ANIM] Motor 27 · ANIM V0.2. Escenarios cifrados x86, OPUS local, opciones nativas y graficos de interfaz validados. Anim IA.exe · F10 · inicio de 15 s una sola vez, recursos nativos verificados. Sin cuadros externos."}')
    c=one(c,'info:=cnDetecta(p,ui.cnPage)','''if ui.cnPage==26{
 if info,e:=animProbe(p);e!=nil{iaNEXASLog(ui,"[IA_ANIM_NO_VERIFICADO] "+iaSafeInstallCode(e.Error()));iaSet(ui.nexasStatus,"No se verificó el perfil ANIM.");return}else{ui.nexasFile=p;ui.cnTab[10].status="Perfil ANIM detectado. Instala Anim IA.exe.";iaNEXASLog(ui,"[IA_ANIM_DETECTADO] "+animSummary(info));iaSet(ui.nexasStatus,ui.cnTab[10].status);return}
 }
 info:=cnDetecta(p,ui.cnPage)''')
    c=one(c,'func cnReport(ui *iaUI)string{','func cnReport(ui *iaUI)string{\n if ui.cnPage==26{if ui.nexasFile==""{return ui.nexasLogText};return ui.nexasLogText+animReport(ui.nexasFile)}')
    c=one(c,'func cnStart(ui *iaUI){','func cnStart(ui *iaUI){\n if ui.cnPage==26{animStart(ui);return}')
    d=n.read_text('utf8')
    d=one(d,'if ui.cnPage==25&&r=="IA_GUST_ENTRADA_LISTA"&&out!=""{','if ui.cnPage==26&&r=="IA_ANIM_ENTRADA_LISTA"&&out!=""{iaSet(ui.nexasStatus,"Abre Anim IA.exe. F10 muestra cobertura de recursos nativos.");iaNEXASStatus(ui);return}\n if ui.cnPage==25&&r=="IA_GUST_ENTRADA_LISTA"&&out!=""{')
    for path,data in ((u,a),(t,b),(p,c),(n,d)):path.write_text(data,encoding='utf8')
    shutil.copyfile(HERE/'anim_integrated_windows.go',ui/'anim_integrated_windows.go')
    print('ANIM27_MENU_OVERLAY_OK',27)
