"""Add one new button and isolated installer routes after the existing 28."""
from pathlib import Path
import shutil
HERE=Path(__file__).resolve().parent
def one(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b,1)
def apply(ui):
    ui=Path(ui);u=ui/'ui_windows.go';t=ui/'ui_theme_windows.go';p=ui/'conectar_windows.go';n=ui/'ui_nexas_windows.go'
    a=u.read_text('utf8')
    a=one(a,'cnBtns [11]uintptr','cnBtns [12]uintptr')
    a=one(a,'cnTab [12]cnTab','cnTab [13]cnTab')
    a=one(a,'"UNREAL ENGINE","LANCARSE","KIRIKIRI","GAME MAKER","GUST ENGINE","ANIM","CONSTRUCT"}','"UNREAL ENGINE","LANCARSE","KIRIKIRI","GAME MAKER","GUST ENGINE","ANIM","CONSTRUCT","DXLIB"}')
    a=one(a,'{Label:"CONSTRUCT",X:10,Y:757,Width:116,Height:54,Command:328},','{Label:"CONSTRUCT",X:10,Y:757,Width:116,Height:54,Command:328},\n        {Label:"DXLIB",X:132,Y:757,Width:116,Height:54,Command:329},')
    a=one(a,'case "CONSTRUCT":ui.cnBtns[10]=handle','case "CONSTRUCT":ui.cnBtns[10]=handle\n        case "DXLIB":ui.cnBtns[11]=handle')
    a=one(a,'case 328:if lparam==ui.cnBtns[10]{iaSwitchProgram(ui,27)}','case 328:if lparam==ui.cnBtns[10]{iaSwitchProgram(ui,27)}\n        case 329:if lparam==ui.cnBtns[11]{iaSwitchProgram(ui,28)}')
    b=t.read_text('utf8')
    for tail in ('return iaEngineMenuLabels[id-301],true','return ui.cnPage==id-301'):
        b=one(b,'case 318,319,320,321,322,323,324,325,326,327,328: '+tail,'case 318,319,320,321,322,323,324,325,326,327,328,329: '+tail)
    c=p.read_text('utf8')
    c=one(c,'24:"GAME MAKER",25:"GUST ENGINE",26:"ANIM",27:"CONSTRUCT"}\nfunc cnHuella','24:"GAME MAKER",25:"GUST ENGINE",26:"ANIM",27:"CONSTRUCT",28:"DXLIB"}\nfunc cnHuella')
    c=one(c,'func cnDescription(i int)string{','func cnDescription(i int)string{\n if i==28{return "[IA_DXLIB] Motor 29 · DXLIB V0.2. DxLib x86, DXA v4 en data/data.dxa, perfil verificado, OPUS local, render nativo y preparación inicial máxima 15 s. DxLib IA.exe · F10 · EXE original, sin cuadros externos."}')
    c=one(c,'if ui.cnPage==27{\n if info,e:=constructProbe(p);','if ui.cnPage==28{\n if info,e:=dxlibProbe(p);e!=nil{iaNEXASLog(ui,"[IA_DXLIB_NO_VERIFICADO] "+iaSafeInstallCode(e.Error()));iaSet(ui.nexasStatus,"No se verificó el perfil DxLib x86. Revisa el código de diagnóstico y selecciona Juuyoku-No-Jousai.exe.");return}else{ui.nexasFile=p;ui.cnTab[12].status="Perfil DXLIB detectado. Instala DxLib IA.exe.";iaNEXASLog(ui,"[IA_DXLIB_DETECTADO] "+dxlibSummary(info));iaSet(ui.nexasStatus,ui.cnTab[12].status);return}\n }\n if ui.cnPage==27{\n if info,e:=constructProbe(p);')
    c=one(c,'func cnReport(ui *iaUI)string{','func cnReport(ui *iaUI)string{\n if ui.cnPage==28{if ui.nexasFile==""{return ui.nexasLogText};return ui.nexasLogText+dxlibReport(ui.nexasFile)}')
    c=one(c,'func cnStart(ui *iaUI){','func cnStart(ui *iaUI){\n if ui.cnPage==28{dxlibStart(ui);return}')
    d=n.read_text('utf8')
    d=one(d,'if ui.cnPage==27&&r=="IA_CONSTRUCT_ENTRADA_LISTA"&&out!=""{','if ui.cnPage==28&&r=="IA_DXLIB_ENTRADA_LISTA"&&out!=""{iaSet(ui.nexasStatus,"Abre DxLib IA.exe. F10 muestra la cobertura nativa.");iaNEXASStatus(ui);return}\n if ui.cnPage==27&&r=="IA_CONSTRUCT_ENTRADA_LISTA"&&out!=""{')
    for path,data in ((u,a),(t,b),(p,c),(n,d)):path.write_text(data,encoding='utf8')
    shutil.copyfile(HERE/'dxlib_integrated_windows.go',ui/'dxlib_integrated_windows.go')
    shutil.copyfile(HERE/'dxlib_profile_windows_test.go',ui/'dxlib_profile_windows_test.go')
    print('DXLIB29_MENU_OVERLAY_OK',29)
