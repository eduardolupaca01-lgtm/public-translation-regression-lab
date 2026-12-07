"""Short diagnostic of the unchanged R51 Fix3 browser entry point.
No game files, secrets, model weights or third-party game code required."""
import argparse,json,re,secrets,subprocess,tempfile,time
from pathlib import Path
from probe_r51_nw_runtime import prepare_runtime,get_runtime,VERSION

BOOT=r"""
(function(){
 const fs=nw.require("fs"),path=nw.require("path"),url=nw.require("url");
 const root=path.dirname(process.execPath),manifest=JSON.parse(fs.readFileSync(path.join(root,"package.json"),"utf8"));
 let result={version:process.versions.nw,protocol:location.protocol,
   rootMatches:fs.existsSync(path.join(root,"www","index.html")),nativeRequire:typeof nw.require==="function",
   nativeProcess:!!process.versions.nw};
 try{
   const m=nw.App.manifest;
   result.nativeManifest=!!m;
   result.nameMatches=!!m&&m.name===manifest.name;
   const main=String(m&&m.main||"");
   result.mainForm=main==="www/index.html"?"relative":main.startsWith("file:")?"file":main.startsWith("chrome-extension:")?"extension":main?"other":"missing";
   if(main.startsWith("file:"))try{result.fileMainMatches=fs.realpathSync(url.fileURLToPath(main)).toLowerCase()===fs.realpathSync(path.join(root,"www","index.html")).toLowerCase();}catch(_){result.fileMainMatches=false;}
   result.chromeRuntime=typeof chrome!=="undefined"&&!!chrome.runtime;
   result.getURL=result.chromeRuntime&&typeof chrome.runtime.getURL==="function";
   result.runtimeIDMatches=result.chromeRuntime&&chrome.runtime.id===location.hostname;
   if(result.getURL)try{let v=new URL(chrome.runtime.getURL("www/index.html"));result.urlMatches=v.host===location.host&&v.pathname===location.pathname;}catch(_){result.urlMatches=false;}
 }catch(_){result.runtimeInspectionError=true;}
 setTimeout(()=>{
   window.dispatchEvent(new KeyboardEvent("keydown",{code:"F10"}));
   const badge=document.getElementById("ia-hybrid-badge"),panel=document.getElementById("ia-hybrid-startup");
   const code=(badge?badge.textContent:"")+" "+(panel?panel.textContent:"");
   result.errorCodes=Array.from(new Set(code.match(/IA_[A-Z0-9_]+/g)||[]));
   result.badge=!!badge;
   fs.writeFileSync(path.join(root,"qa-origin.json"),JSON.stringify(result),"utf8");
   nw.App.quit();
 },1500);
})();
"""
def run(archive):
    prepare_runtime(archive)
    with tempfile.TemporaryDirectory(prefix="r51-origin-") as tmp:
        root,_=get_runtime(Path(tmp),archive)
        files={"package.json":json.dumps({"name":"ia-origin-"+secrets.token_hex(5),"main":"www/index.html","window":{"width":800,"height":600},"chromium-args":"--disable-gpu"}).encode(),
          "www/index.html":b'<html><meta charset="utf-8"><body><div id="uiLayer"></div><script src="js/ia-hybrid-r51.js?v=51.3"></script><script src="js/boot.js"></script></body></html>',
          "www/js/ia-hybrid-r51.js":(Path(__file__).resolve().parents[1]/"cmd"/"servidor"/"hybrid_adapter.js").read_bytes(),
          "www/js/boot.js":BOOT.encode()}
        for rel,b in files.items():
            p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
        (root/"IA Traductora"/".local"/"Rpg").mkdir(parents=True)
        report=root/"qa-origin.json"
        proc=subprocess.Popen([str(root/"nw.exe"),"--user-data-dir="+str(Path(tmp)/"profile")],cwd=root)
        try:
            end=time.monotonic()+35
            while not report.is_file() and proc.poll() is None and time.monotonic()<end:time.sleep(.2)
            if not report.is_file():raise RuntimeError("R51_ORIGIN_NO_RECEIPT")
            data=json.loads(report.read_text("utf8"))
            print("R51_ORIGIN_ACTUAL "+json.dumps(data,ensure_ascii=True),flush=True)
            proc.wait(timeout=20)
        finally:
            if proc.poll() is None:
                subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True,timeout=20)
                proc.wait(timeout=20)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--runtime-archive",type=Path,required=True);run(p.parse_args().runtime_archive)
