from pathlib import Path
import shutil
HERE=Path(__file__).resolve().parent
def apply(ui):
    ui=Path(ui);p=ui/'conectar_windows.go';s=p.read_text('utf8')
    def one(old,new):
        nonlocal s
        assert s.count(old)==1,(old,s.count(old));s=s.replace(old,new,1)
    one('DOM NW.js y JSON externos compatibles en copia jugable.','Electron nativo (JSON tipado de diálogos, menús, inventario y galería; EXE original sin copia). DOM NW.js y JSON externos compatibles en copia jugable.')
    one('info:=cnDetecta(p,ui.cnPage)','if ui.cnPage==19{if title,se:=jsSetupProbe(p);se==nil{if actual,e:=jsSetupLocate(p,title);e==nil{p=actual;iaNEXASLog(ui,"[IA_JAVASCRIPT_PAQUETE] Aplicación original localizada.")}else{ui.nexasFile=p;iaNEXASLog(ui,"[IA_JAVASCRIPT_PAQUETE] NSIS/7z verificado · "+iaSafeInstallCode(e.Error()));iaSet(ui.nexasStatus,"Paquete ejecutable reconocido. Pulsa Instalar IA Traductora para localizar o preparar la aplicación original.");return}};if js,e:=jsTypedProbe(p);e==nil{ui.nexasFile=p;iaNEXASLog(ui,"[IA_JAVASCRIPT_DETECTADO] "+jsTypedSummary(js));iaSet(ui.nexasStatus,"Perfil Electron nativo reconocido. Cierra el juego antes de instalar.");return}else if jsPixiCandidate(p){iaNEXASLog(ui,"[IA_JAVASCRIPT_ASAR] "+iaSafeInstallCode(e.Error()));}}\n info:=cnDetecta(p,ui.cnPage)')
    one('func cnReport(ui *iaUI)string{','func cnReport(ui *iaUI)string{\n if ui.cnPage==19&&ui.nexasFile!=""{if _,e:=jsSetupProbe(ui.nexasFile);e==nil{return ui.nexasLogText+jsSetupReport(ui.nexasFile)};if _,e:=jsTypedProbe(ui.nexasFile);e==nil{return ui.nexasLogText+jsTypedReport(ui.nexasFile)}}')
    one('func cnStart(ui *iaUI){','func cnStart(ui *iaUI)string_PLACEHOLDER{')
    s=s.replace('func cnStart(ui *iaUI)string_PLACEHOLDER{','func cnStart(ui *iaUI){\n if ui.cnPage==19&&ui.nexasFile!=""{if title,e:=jsSetupProbe(ui.nexasFile);e==nil{jsSetupStart(ui,title);return};if _,e:=jsTypedProbe(ui.nexasFile);e==nil{jsTypedStart(ui);return}}')
    p.write_text(s,'utf8')
    shutil.copyfile(HERE/'javascript_native_windows.go',ui/'javascript_native_windows.go')



    shutil.copyfile(HERE/'setup_windows.go',ui/'javascript_setup_windows.go')
    shutil.copyfile(HERE/'setup_windows_test.go',ui/'javascript_setup_windows_test.go')
