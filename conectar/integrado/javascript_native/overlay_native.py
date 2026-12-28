from pathlib import Path
import shutil
HERE=Path(__file__).resolve().parent
def apply(ui):
    ui=Path(ui);p=ui/'conectar_windows.go';s=p.read_text('utf8')
    def one(old,new):
        nonlocal s
        assert s.count(old)==1,(old,s.count(old));s=s.replace(old,new,1)
    one('DOM NW.js y JSON externos compatibles en copia jugable.','Electron nativo (JSON tipado de diálogos, menús, inventario y galería; EXE original sin copia). DOM NW.js y JSON externos compatibles en copia jugable.')
    one('info:=cnDetecta(p,ui.cnPage)','if ui.cnPage==19{if js,e:=jsTypedProbe(p);e==nil{ui.nexasFile=p;iaNEXASLog(ui,"[IA_JAVASCRIPT_DETECTADO] "+jsTypedSummary(js));iaSet(ui.nexasStatus,"Perfil Electron nativo reconocido. Cierra el juego antes de instalar.");return}else if jsPixiCandidate(p){iaNEXASLog(ui,"[IA_JAVASCRIPT_ASAR] "+iaSafeInstallCode(e.Error()));}}\n info:=cnDetecta(p,ui.cnPage)')
    one('func cnReport(ui *iaUI)string{','func cnReport(ui *iaUI)string{\n if ui.cnPage==19&&ui.nexasFile!=""{if _,e:=jsTypedProbe(ui.nexasFile);e==nil{return ui.nexasLogText+jsTypedReport(ui.nexasFile)}}')
    one('func cnStart(ui *iaUI){','func cnStart(ui *iaUI)string_PLACEHOLDER{')
    s=s.replace('func cnStart(ui *iaUI)string_PLACEHOLDER{','func cnStart(ui *iaUI){\n if ui.cnPage==19&&ui.nexasFile!=""{if _,e:=jsTypedProbe(ui.nexasFile);e==nil{jsTypedStart(ui);return}}')
    p.write_text(s,'utf8')
    shutil.copyfile(HERE/'javascript_native_windows.go',ui/'javascript_native_windows.go')

