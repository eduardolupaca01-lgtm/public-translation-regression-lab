"""Synthetic, non-game fixture: check native Electron DOM rendering only."""
import json,subprocess,sys,time,socket
from pathlib import Path
from runtime import CDP
def main():
    exe=Path(sys.argv[1]).resolve();root=exe.parent;app=root/'resources'/'app';app.mkdir(parents=True,exist_ok=True)
    (app/'package.json').write_text(json.dumps({'name':'ia-native-smoke','version':'1.0.0','main':'main.js'}))
    (app/'main.js').write_text("const {app,BrowserWindow}=require('electron');app.whenReady().then(()=>{const w=new BrowserWindow({width:800,height:600});w.loadFile('wrka.html');});app.on('window-all-closed',()=>app.quit());")
    page=app/'wrka.html';original=b'<html><body><div class="dialog"><div class="name">Alex</div><div class="text">Welcome to the library!</div></div><div class="choices"><button>Choose a book.</button></div><video></video></body></html>';page.write_bytes(original)
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    p=subprocess.Popen([str(exe),'--remote-debugging-address=127.0.0.1','--remote-debugging-port='+str(port)],cwd=root)
    c=CDP(port,p.pid,app)
    try:
        until=time.monotonic()+30
        while time.monotonic()<until:
            if c.attach():
                if c.eval('document.readyState') in ('complete','interactive'):break
                c.close()
            time.sleep(.4)
        else:raise RuntimeError('NATIVE_ATTACH')
        c.eval((Path(__file__).parent/'native_adapter.js').read_text('utf8'))
        c.eval('window.__iaJavascriptNative.receive([["Welcome to the library!","Bienvenido a la biblioteca"],["Choose a book.","Elige un libro."]])')
        assert c.eval('document.querySelector(".dialog .text").textContent')=='Bienvenido a la biblioteca'
        assert c.eval('document.querySelector(".choices button").textContent')=='Elige un libro.'
        assert c.eval('document.querySelector(".dialog .name").textContent')=='Alex'
        assert c.eval('document.querySelectorAll("video").length')==1
        assert c.eval('document.getElementById("ia-javascript-native-status").textContent.includes("JAVASCRIPT")')
        c.eval('document.querySelector(".dialog .text").textContent="A new page."')
        c.eval('window.__iaJavascriptNative.receive([["A new page.","Una página nueva."]])')
        assert c.eval('document.querySelector(".dialog .text").textContent')=='Una página nueva.'
        assert page.read_bytes()==original
        print('JS_NATIVE_ELECTRON_DIALOG_OPTIONS_NAME_MEDIA_ORIGINAL_OK',flush=True)
    finally:
        c.close()
        if p.poll() is None:p.terminate();p.wait(timeout=10)
if __name__=='__main__':main()
