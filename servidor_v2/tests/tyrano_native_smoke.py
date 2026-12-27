import hashlib,json,os,shutil,subprocess,sys,tempfile,time,zipfile
from pathlib import Path
from tyrano_native_runtime import CDP, free_port, ROOT
def fixture(d,profile,exe):
    page='''<!doctype html><html><head><script src="tyrano/tyrano.js"></script></head><body>fixture<div id="choice"></div><div class="message_inner"><p><span class="current_span"></span></p></div></body></html>'''
    js='''window.TYRANO={kag:{stat:{current_scenario:"first.ks"},ftag:{current_order_index:1,master_tag:{glink:{start:function(pm){document.getElementById("choice").textContent=pm.text;window.branch=pm.target;}},text:{start:function(pm){var k=TYRANO.kag;k.stat.current_message_str=pm.val;k.stat.is_adding_text=true;setTimeout(function(){document.querySelector(".current_span").textContent=pm.val;k.stat.is_adding_text=false;k.ftag.current_order_index+=1;},1000);}}}}}};''' 
    entries={"index.html":page,"tyrano/tyrano.js":js,"data/scenario/first.ks":"Hello.\n"}
    if profile=="nw-exe":
        entries["package.json"]=json.dumps({"name":"ia-tyrano-v7-fixture","main":"app://./index.html","window":{"toolbar":False,"width":640,"height":400}})
        app=d/"fixture.nw"
        with zipfile.ZipFile(app,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for n,b in entries.items():z.writestr(n,b)
        with app.open("rb") as i,exe.open("ab") as out:shutil.copyfileobj(i,out)
        app.unlink()
    else:
        from test_tyrano_native import make_asar
        entries["package.json"]=json.dumps({"name":"ia-tyrano-v7-fixture","version":"1.0.0","main":"main.js"})
        entries["main.js"]='''const {app,BrowserWindow}=require("electron");let win;app.on("ready",()=>{win=new BrowserWindow({width:640,height:400,webPreferences:{nodeIntegration:true}});win.loadURL("file://"+__dirname+"/index.html");});app.on("window-all-closed",()=>app.quit());'''
        (d/"resources").mkdir(exist_ok=True)
        make_asar(d/"resources/app.asar",{n:b.encode() for n,b in entries.items()})
def main():
    runtime=Path(sys.argv[1]).resolve();profile=sys.argv[2]
    exe=runtime/("nw.exe" if profile=="nw-exe" else "electron.exe")
    fixture(runtime,profile,exe);before=hashlib.sha256(exe.read_bytes()).digest()
    port=free_port();p=subprocess.Popen([str(exe),"--remote-debugging-address=127.0.0.1","--remote-debugging-port="+str(port)],cwd=runtime)
    cdp=CDP(port,p.pid,profile)
    try:
        end=time.monotonic()+40
        while time.monotonic()<end:
            if p.poll() is not None:raise RuntimeError("native fixture exited")
            if cdp.attach():break
            time.sleep(.25)
        else:raise RuntimeError("native CDP connection unavailable")
        # Native original application has its own storage origin, unlike WEB.
        assert cdp.evaluate("location.protocol") in ("app:","file:")
        assert cdp.evaluate("(function(){localStorage.setItem('ia_fixture','native');return localStorage.getItem('ia_fixture');})()")=="native"
        script=(ROOT/"tyrano_native_adapter.js").read_text("utf8");cdp.evaluate(script)
        end=time.monotonic()+10
        while time.monotonic()<end:
            r=cdp.evaluate("window.__iaNativeTyrano && window.__iaNativeTyrano.drain()")
            if r and r.get("hooks"):break
            time.sleep(.2)
        else:raise RuntimeError("no native tag hook")
        # Preloaded translation, real native renderer, unchanged branch.
        cdp.evaluate("window.__iaNativeTyrano.receive([['en','Continue','Continuar']]);true")
        result=cdp.evaluate("TYRANO.kag.ftag.master_tag.glink.start({text:'Continue',target:'*route'});[document.getElementById('choice').textContent,window.branch]")
        assert result==["Continuar","*route"],result
        badge="document.getElementById('ia-native-tyrano-f10')"
        assert cdp.evaluate(badge+".textContent")=="IA Traductora | TYRANO | F10"
        assert cdp.evaluate(badge+".style.display")=="block"
        toggle="(function(){var e=document.createEvent('Event');e.initEvent('keydown',true,true);Object.defineProperty(e,'keyCode',{value:121});window.dispatchEvent(e);return "+badge+".textContent;})()"
        assert "V7" in cdp.evaluate(toggle)
        assert cdp.evaluate(toggle)=="IA Traductora | TYRANO | F10"
        cdp.evaluate("TYRANO.kag.ftag.master_tag.text.start({val:'A sentence arrives late.'});true")
        time.sleep(.8) # original text tag has begun, but typing is unfinished
        cdp.evaluate("window.__iaNativeTyrano.receive([['en','A sentence arrives late.','Una oración llega tarde.']]);true")
        end=time.monotonic()+5
        while time.monotonic()<end:
            if cdp.evaluate("document.querySelector('.current_span').textContent")=="Una oración llega tarde.":break
            time.sleep(.15)
        else:raise RuntimeError("late native message not refreshed")
        assert cdp.evaluate("TYRANO.kag.ftag.current_order_index")==2
        print("TYRANO_V7_BADGE_AND_LATE_REFRESH_OK",flush=True)
        assert hashlib.sha256(exe.read_bytes()).digest()==before
        print("TYRANO_NATIVE_REAL_RUNTIME_OK",profile,flush=True)
    finally:
        cdp.close()
        if p.poll() is None:
            p.terminate()
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill()
if __name__=="__main__":main()
