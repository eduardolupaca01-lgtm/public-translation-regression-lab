from pathlib import Path
import shutil
HERE=Path(__file__).resolve().parent
def apply(ui):
    ui=Path(ui);p=ui/'conectar_windows.go';s=p.read_text('utf8')
    def one(old,new):
        nonlocal s
        assert s.count(old)==1,(old,s.count(old));s=s.replace(old,new,1)
    one('func cnDescription(i int)string{','func cnDescription(i int)string{\n if i==19{return "[IA_JAVASCRIPT] Motor 20 · Electron nativo (JSON tipado), NW.js y Java/libGDX. El perfil Electron nativo abre el EXE original, traduce sus textos y conserva sus recursos y partidas. OPUS local, F10 y memoria por juego. Los perfiles anteriores conservan su funcionamiento."}')
    one('info:=cnDetecta(p,ui.cnPage)','if ui.cnPage==19{if js,e:=jsTypedProbe(p);e==nil{ui.nexasFile=p;iaNEXASLog(ui,"[IA_JAVASCRIPT_DETECTADO] "+jsTypedSummary(js));iaSet(ui.nexasStatus,"Perfil Electron nativo reconocido. Cierra el juego antes de instalar.");return}}\n info:=cnDetecta(p,ui.cnPage)')
    one('func cnReport(ui *iaUI)string{','func cnReport(ui *iaUI)string{\n if ui.cnPage==19&&ui.nexasFile!=""{if _,e:=jsTypedProbe(ui.nexasFile);e==nil{return ui.nexasLogText+jsTypedReport(ui.nexasFile)}}')
    one('func cnStart(ui *iaUI){','func cnStart(ui *iaUI)string_PLACEHOLDER{')
    s=s.replace('func cnStart(ui *iaUI)string_PLACEHOLDER{','func cnStart(ui *iaUI){\n if ui.cnPage==19&&ui.nexasFile!=""{if _,e:=jsTypedProbe(ui.nexasFile);e==nil{jsTypedStart(ui);return}}')
    p.write_text(s,'utf8')
    shutil.copyfile(HERE/'javascript_native_windows.go',ui/'javascript_native_windows.go')
