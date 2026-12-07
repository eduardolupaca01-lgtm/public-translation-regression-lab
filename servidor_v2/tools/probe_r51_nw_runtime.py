"""Genuine NW.js 0.114.0 browser startup + packaged RPG OPUS.
Only neutral generated game resources, never the supplied commercial game.
Verify the official versioned distribution checksum before executing it.
"""
import argparse,hashlib,json,os,re,secrets,shutil,subprocess,tempfile,time,zipfile
from pathlib import Path,PurePosixPath
from urllib.request import urlopen
from probe_rpg_r49_package import check,invoke
VERSION="0.114.0"
BASE="https://dl.nwjs.io/v"+VERSION+"/"
ARCHIVE="nwjs-v"+VERSION+"-win-x64.zip"
SCRIPTS=("js/lib/phaser.min.js","js/lib/mv/Game_Message.js","js/lib/mv/Game_Interpreter.js","data/bundle.js","js/core/ui.js","js/core/storage.js","js/mv/bridge.js","js/boot.js")
BOOT=r"""
(function(){
 const fs=nw.require("fs"),path=nw.require("path");
 const root=path.dirname(process.execPath),file=path.join(root,"qa-nw-result.json");
 const node=document.getElementById("qaText"),second=document.getElementById("qaCount");
 const initialBadge=document.getElementById("ia-hybrid-badge");
 const initialPanel=document.getElementById("ia-hybrid-startup");
 const initial={badge:!!initialBadge,panel:!!initialPanel&&initialPanel.textContent.includes("25 s")&&!initialPanel.hidden,
                protocol:location.protocol,nw:process.versions.nw};
 const deadline=Date.now()+90000;let clicks=0;
 document.getElementById("qaButton").onclick=()=>clicks++;
 document.getElementById("qaButton").click();
 const timer=setInterval(()=>{
  const badge=document.getElementById("ia-hybrid-badge");
  const panel=document.getElementById("ia-hybrid-startup");
  const visible=badge&&badge.parentElement===document.body&&getComputedStyle(badge).display!=="none"&&badge.getBoundingClientRect().left<=20&&badge.getBoundingClientRect().top<=20;
  const translated=/buenos\s+d[ií]as|buen\s+d[ií]a|hola/i.test(node.textContent)&&/regal|obsequi|present|don/i.test(second.textContent)&&/\b2\b/.test(second.textContent)&&!/[ぁ-ゖァ-ヶ\u3400-\u9fff]/.test(node.textContent+second.textContent);
  const ready=badge&&badge.textContent.includes("OPUS activo");
  if((visible&&ready&&translated)||Date.now()>deadline){
   clearInterval(timer);
   const result={...initial,visible:!!visible,ready:!!ready,translated,input:document.getElementById("qaInput").value==="テスト",callback:clicks===1,
     badgeState:badge?badge.textContent.slice(0,160):"missing"};
   fs.writeFileSync(file,JSON.stringify(result),"utf8");
   nw.App.quit();
  }
 },100);
})();
"""
def download(url,file):
    with urlopen(url,timeout=90) as response,file.open("wb") as out:
        shutil.copyfileobj(response,out,1024*1024)
def get_runtime(tmp):
    with urlopen(BASE+"SHASUMS256.txt",timeout=45) as resp:
        manifest=resp.read(4*1024*1024).decode("utf8")
    matches=re.findall(r"(?m)^([a-fA-F0-9]{64})\s+\*?"+re.escape(ARCHIVE)+r"\s*$",manifest)
    check(len(matches)==1,"R51_NW_CHECKSUM_MISSING")
    zip_path=tmp/ARCHIVE;download(BASE+ARCHIVE,zip_path)
    with zip_path.open("rb") as stream:actual=hashlib.file_digest(stream,"sha256").hexdigest()
    check(actual.lower()==matches[0].lower(),"R51_NW_SHA_MISMATCH")
    dest=tmp/"runtime";dest.mkdir()
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            p=PurePosixPath(info.filename)
            check(not p.is_absolute() and ".." not in p.parts and "\\" not in info.filename and ":" not in info.filename and (info.external_attr>>16)&0o170000!=0o120000,"R51_NW_ARCHIVE_PATH")
        z.extractall(dest)
    root=dest/("nwjs-v"+VERSION+"-win-x64")
    check((root/"nw.exe").is_file() and (root/"nw.dll").is_file(),"R51_NW_FILES")
    return root,actual
def run(a):
    with tempfile.TemporaryDirectory(prefix="r51-nw-") as temp:
        tmp=Path(temp);root,runtime_sha=get_runtime(tmp)
        index='<html lang="ja"><meta charset="utf-8"><body><div id="uiLayer" style="position:absolute;inset:0;overflow:hidden"><div id="qaText">おはようございます。</div><div id="qaCount">2人に贈り物を渡します。</div><button id="qaButton">ニューゲーム</button><input id="qaInput" value="テスト"></div>'
        index+="".join('<script src="'+v+'?v=1.00"></script>' for v in SCRIPTS)+"</body></html>"
        files={"package.json":json.dumps({"name":"ia-r51-qa-"+secrets.token_hex(6),"main":"www/index.html","window":{"width":800,"height":600},"chromium-args":"--disable-gpu"}).encode(),
               "www/index.html":index.encode(),"www/data/mv/System.json":b"{}"}
        for rel in SCRIPTS:files["www/"+rel]=BOOT.encode("utf8") if rel=="js/boot.js" else b"// authored neutral fixture"
        for rel,b in files.items():
            p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
        out=invoke([a.audit,"--game",root/"nw.exe","--package",a.package])
        check("RPG-HYBRID-R51-FIX2-20261206" in out,"R51_NW_INSTALL_ID")
        report=root/"qa-nw-result.json";local=root/"IA Traductora"/".local"/"Rpg"
        proc=subprocess.Popen([str(root/"nw.exe"),"--user-data-dir="+str(tmp/"profile")],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            end=time.monotonic()+120
            while time.monotonic()<end and not report.is_file():
                if proc.poll() is not None:break
                time.sleep(.2)
            if not report.is_file():
                diagnostic=local/"hybrid-startup.json"
                if diagnostic.is_file():print("R51_NW_STARTUP_DIAGNOSTIC "+diagnostic.read_text("utf8")[:400],flush=True)
                raise RuntimeError("R51_NW_NO_BROWSER_RECEIPT")
            result=json.loads(report.read_text("utf8"))
            print("R51_NW_BROWSER_RECEIPT "+json.dumps(result,ensure_ascii=True),flush=True)
            check(result.get("protocol")=="chrome-extension:" and result.get("nw")==VERSION,"R51_NW_ACTUAL_ORIGIN")
            for field in ("badge","panel","visible","ready","translated","input","callback"):
                check(result.get(field) is True,"R51_NW_"+field.upper())
            proc.wait(timeout=30)
        finally:
            if proc.poll() is None:
                subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True,timeout=20)
                proc.wait(timeout=20)
        end=time.monotonic()+45
        while time.monotonic()<end and any(local.glob("hybrid-*.json")):
            # Ignore per-session startup diagnostics, not session descriptors.
            if not any(re.fullmatch(r"hybrid-[a-f0-9]{32}\.json",p.name) for p in local.glob("hybrid-*.json")):break
            time.sleep(.2)
        check(not any(re.fullmatch(r"hybrid-[a-f0-9]{32}\.json",p.name) for p in local.glob("hybrid-*.json")),"R51_NW_WORKER_STILL_ACTIVE")
        invoke([a.audit,"--game",root/"nw.exe","--recover"])
        for rel,b in files.items():check((root/rel).read_bytes()==b,"R51_NW_ORIGINAL_CHANGED")
        result["runtime_sha256"]=runtime_sha;result["native_game_certified"]=False
        a.report.write_text(json.dumps(result,sort_keys=True)+"\n",encoding="utf8")
        print("R51_FIX2_GENUINE_NW_VISIBLE_OPUS_RESTORE_PASS")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--audit",type=Path,required=True);p.add_argument("--package",type=Path,required=True);p.add_argument("--report",type=Path,required=True)
    run(p.parse_args())
