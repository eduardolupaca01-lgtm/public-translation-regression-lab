"""Genuine NW.js 0.114.0 browser startup + packaged RPG OPUS.
Only neutral generated game resources, never the supplied commercial game.
Verify the pinned versioned distribution checksum before executing it.
"""
import argparse,hashlib,json,os,re,secrets,shutil,subprocess,tempfile,time,zipfile
from pathlib import Path,PurePosixPath
from contextlib import contextmanager
from urllib.request import urlopen,Request
from urllib.error import HTTPError,URLError
from probe_rpg_r49_package import check,invoke
VERSION="0.114.0"
ARCHIVE="nwjs-v"+VERSION+"-win-x64.zip"
# Exact version SHA published in the immutable Scoop Extras manifest:
# https://github.com/ScoopInstaller/Extras/blob/1d436a7c087e177f51191f71bd9831f9e1ef5577/bucket/nwjs.json
SHA256="4acd0e6a14086ed4397cbb64b0a163030f72a17cfd9a76c8a61cec160e0c0e01"
BASES=("https://dl.nwjs.io/v"+VERSION+"/",
       "https://npmmirror.com/mirrors/nwjs/v"+VERSION+"/",
       "https://cdn.npmmirror.com/binaries/nwjs/v"+VERSION+"/")
SCRIPTS=("js/lib/phaser.min.js","js/lib/mv/Game_Message.js","js/lib/mv/Game_Interpreter.js","data/bundle.js","js/core/ui.js","js/core/storage.js","js/mv/bridge.js","js/boot.js")
BOOT=r"""
(function(){
 const fs=nw.require("fs"),path=nw.require("path");
 const root=path.dirname(process.execPath),file=path.join(root,"qa-nw-result.json");
 const name=document.getElementById("msgName"),body=document.getElementById("msgText");
 const initialBadge=document.getElementById("ia-hybrid-badge"),initialPanel=document.getElementById("ia-hybrid-startup");
 const nativeMain=String(nw.App.manifest.main||"");
 const initial={badge:!!initialBadge,menuWithoutPanel:!!initialPanel&&initialPanel.hidden&&!initialPanel.textContent.includes("25 s"),
  protocol:location.protocol,nw:process.versions.nw,manifestMainForm:nativeMain.startsWith("file:")?"file":nativeMain==="www/index.html"?"relative":"other"};
 const deadline=Date.now()+90000;
 document.getElementById("qaButton").onclick=()=>TITLE.act("new");
 document.getElementById("qaButton").click();
 const gatePanel=document.getElementById("ia-hybrid-startup");
 initial.panelOnNew=!!gatePanel&&!gatePanel.hidden&&gatePanel.textContent.includes("25 s");
 initial.callbackDeferred=TITLE.calls===0;
 const samples=[["看守","「おはようございます。」","Guardia"],["若い女職員","（2人に贈り物を渡します。）","Empleada joven"],["ベン","「一〇四番の部屋へ行きます。」","Ben"],["看守","「こんにちは、Niko。」","Guardia"],["看守","目標の七割に達しました。","Guardia"],["看守","成功率は48%です。","Guardia"]];
 let step=0,originals=true,cursor=true,redrawStarted=false,redraws=0,stable=true;
 const timer=setInterval(()=>{
  const badge=document.getElementById("ia-hybrid-badge"),panel=document.getElementById("ia-hybrid-startup");
  const visible=badge&&badge.parentElement===document.body&&getComputedStyle(badge).display!=="none"&&badge.getBoundingClientRect().left<=20&&badge.getBoundingClientRect().top<=20;
  const stage=badge&&badge.getAttribute("data-ia-stage")||"",error=badge&&badge.getAttribute("data-ia-error")||"";
  const ready=stage==="IA_HYBRID_OPUS_ACTIVO";
  const line=body.firstChild&&body.firstChild.nodeType===3?body.firstChild.nodeValue:"";
  if(TITLE.calls===1&&step<samples.length){
   const s=samples[step];
   const semantic=step===0?/buenos\s+d[ií]as|buen\s+d[ií]a|hola/i.test(line):
    step===1?/regal|obsequi|present|don/i.test(line)&&/\b2\b/.test(line):step===2?/\b104\b/.test(line):step===3?/Niko/.test(line)&&/hola|buen/i.test(line):step===4?/70\s*%/.test(line):/48\s*%/.test(line);
   if(semantic&&!/[ぁ-ゖァ-ヶ\u3400-\u9fff]/.test(line)&&(step>=4||line.startsWith(s[1][0])&&line.endsWith(s[1].slice(-1)))&&name.textContent===s[2]){
    originals=originals&&UI.last[0]===s[0]&&UI.last[1]===s[1];
    cursor=cursor&&!!body.querySelector(".cur")&&body.querySelector(".cur").textContent==="▼";
    step++;
    if(step<samples.length)UI.msg(samples[step][0],samples[step][1]);
   }
  }
  if(step===samples.length&&!redrawStarted){
   redrawStarted=true;
   const repeat=()=>{
    body.replaceChild(document.createTextNode(samples[samples.length-1][1]),body.firstChild);
    requestAnimationFrame(()=>{
     stable=stable&&/48\s*%/.test(body.firstChild.nodeValue)&&!/[ぁ-ゖァ-ヶ\u3400-\u9fff]/.test(body.firstChild.nodeValue);
     redraws++;
     if(redraws<4)repeat();
    });
   };
   repeat();
  }
  const translated=step===samples.length&&redraws===4&&stable;
  if((visible&&ready&&translated&&TITLE.calls===1&&panel&&panel.hidden)||error||Date.now()>deadline){
   clearInterval(timer);
   const result={...initial,visible:!!visible,ready,translated,dialogueCases:step,originals,cursor,redraws,stable,
    simpleBadge:badge&&badge.textContent==="IA Traductora · F10",input:document.getElementById("qaInput").value==="テスト",
    callback:TITLE.calls===1&&UI.calls===samples.length,preparationClosed:!!panel&&panel.hidden,
    errorCode:/^IA_[A-Z0-9_]{1,90}$/.test(error)?error:"",stageCode:/^IA_[A-Z0-9_]{1,90}$/.test(stage)?stage:""};
   const tmp=file+".tmp";fs.writeFileSync(tmp,JSON.stringify(result),"utf8");fs.renameSync(tmp,file);
   nw.App.quit();
  }
 },100);
})();
"""
def verified_archive(file):
    if not file.is_file():return False
    with file.open("rb") as stream:return hashlib.file_digest(stream,"sha256").hexdigest()==SHA256
def prepare_runtime(file):
    file=Path(file);file.parent.mkdir(parents=True,exist_ok=True)
    if file.exists():
        check(verified_archive(file),"R51_NW_EXISTING_SHA_MISMATCH")
        return
    partial=file.with_name(file.name+".partial")
    for source,base in enumerate(BASES,1):
        try:
            request=Request(base+ARCHIVE,headers={"User-Agent":"Servidor-regression-lab/1.0","Accept":"application/zip, application/octet-stream"})
            with urlopen(request,timeout=90) as response,partial.open("wb") as out:
                total=0
                while True:
                    block=response.read(1024*1024)
                    if not block:break
                    total+=len(block)
                    if total>600*1024*1024:raise ValueError("archive too large")
                    out.write(block)
            if not verified_archive(partial):raise ValueError("pinned SHA mismatch")
            os.replace(partial,file)
            print("R51_NW_PINNED_RUNTIME_READY source="+str(source),flush=True)
            return
        except (OSError,URLError,HTTPError,ValueError) as exc:
            print("R51_NW_SOURCE_FAILED "+str(source)+" "+type(exc).__name__+(" HTTP "+str(exc.code) if isinstance(exc,HTTPError) else ""),flush=True)
        finally:
            if partial.exists():partial.unlink()
    raise RuntimeError("R51_NW_PINNED_RUNTIME_UNAVAILABLE")
def get_runtime(tmp,archive):
    check(verified_archive(archive),"R51_NW_SHA_MISMATCH")
    zip_path=archive;actual=SHA256
    dest=tmp/"runtime";dest.mkdir()
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            p=PurePosixPath(info.filename)
            check(not p.is_absolute() and ".." not in p.parts and "\\" not in info.filename and ":" not in info.filename and (info.external_attr>>16)&0o170000!=0o120000,"R51_NW_ARCHIVE_PATH")
        z.extractall(dest)
    root=dest/("nwjs-v"+VERSION+"-win-x64")
    check((root/"nw.exe").is_file() and (root/"nw.dll").is_file(),"R51_NW_FILES")
    return root,actual
@contextmanager
def qa_directory(prefix):
    # A private, ephemeral CI fixture. Chromium can retain a Crashpad
    # mapping after the browser exits on Windows. Keep all functional and
    # worker shutdown assertions; retry only cleanup of this test directory.
    tmp=Path(tempfile.mkdtemp(prefix=prefix,dir=os.environ.get("RUNNER_TEMP")))
    try:yield tmp
    finally:
        for attempt in range(8):
            try:
                shutil.rmtree(tmp)
                break
            except FileNotFoundError:break
            except PermissionError:
                time.sleep(.25*(attempt+1))
        else:
            # The hosted runner is discarded. Do not delete anything outside
            # this generated fixture, or mask an earlier assertion failure.
            print("R51_NW_EPHEMERAL_QA_CLEANUP_DEFERRED",flush=True)
def run(a):
    with qa_directory("r51-nw-") as tmp, qa_directory("r51-nw-profile-") as profile:
        root,runtime_sha=get_runtime(tmp,a.runtime_archive)
        # Exercise the real launcher under a name unrelated to its folder.
        launcher=root/"Juego japonés de prueba.exe"
        (root/"nw.exe").rename(launcher)
        with launcher.open("rb") as stream:launcher_sha=hashlib.file_digest(stream,"sha256").hexdigest()
        index='<html lang="ja"><meta charset="utf-8"><body><div id="uiLayer" style="position:absolute;inset:0;overflow:hidden"><div id="msgWin" class="hide"><div id="msgName"></div><div id="msgText"></div></div><div id="title" class="go"><button data-act="new" id="qaButton">ニューゲーム</button></div><input id="qaInput" value="テスト"></div>'
        index+="".join('<script src="'+v+'?v=1.00"></script>' for v in SCRIPTS)+"</body></html>"
        files={"package.json":json.dumps({"name":"ia-r51-qa-"+secrets.token_hex(6),"main":"www/index.html","window":{"width":800,"height":600},"chromium-args":"--disable-gpu"}).encode(),
               "www/index.html":index.encode(),"www/data/mv/System.json":b"{}"}
        for rel in SCRIPTS:files["www/"+rel]=BOOT.encode("utf8") if rel=="js/boot.js" else b"// authored neutral fixture"
        files["www/js/mv/bridge.js"]=('window.OVL={openId:null}; window.TITLE={visible:true,calls:0,el:function(){return document.getElementById("title");},act:function(a){if(a==="new"){this.calls++;UI.msg("看守","「おはようございます。」");}}};').encode("utf8")
        files["www/js/core/ui.js"]=('window.HERO_NAME=function(){return "Niko";};window.UI={calls:0,last:null,msg:function(who,text){this.calls++;this.last=[who,text];document.getElementById("msgName").textContent=who;const p=document.getElementById("msgText");p.textContent=text;const cur=document.createElement("span");cur.className="cur";cur.textContent="▼";p.appendChild(cur);}};').encode("utf8")
        files["www/data/bundle.js"]=('window.GAME_DATA={"data/story_intro.json":{"nodes":[{"op":"say","text":"「おはようございます。」"},{"op":"say","text":"（2人に贈り物を渡します。）"},{"op":"say","text":"「一〇四番の部屋へ行きます。」"}]}};const START_STORY="intro";').encode("utf8")
        for rel,b in files.items():
            p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
        out=invoke([a.audit,"--game",launcher,"--package",a.package])
        print("R51_RENAMED_GENUINE_NW_INSTALL_PASS",flush=True)
        check("RPG-HYBRID-R51-FIX6-20261207" in out,"R51_NW_INSTALL_ID")
        report=root/"qa-nw-result.json";local=root/"IA Traductora"/".local"/"Rpg"
        proc=subprocess.Popen([str(launcher),"--user-data-dir="+str(profile),"--disable-breakpad","--disable-crash-reporter"],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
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
            diagnostic=local/"hybrid-startup.json"
            if diagnostic.is_file():print("R51_NW_STARTUP_DIAGNOSTIC "+diagnostic.read_text("utf8")[:400],flush=True)
            check(not result.get("errorCode"),"R51_NW_STARTUP_"+str(result.get("errorCode","")))
            check(result.get("protocol") in ("chrome-extension:","file:") and result.get("nw")==VERSION,"R51_NW_ACTUAL_ORIGIN")
            for field in ("badge","menuWithoutPanel","panelOnNew","callbackDeferred","preparationClosed","visible","ready","translated","input","callback","simpleBadge","originals","cursor","stable"):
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
        invoke([a.audit,"--game",launcher,"--recover"])
        with launcher.open("rb") as stream:check(hashlib.file_digest(stream,"sha256").hexdigest()==launcher_sha,"R51_NW_LAUNCHER_CHANGED")
        result["renamed_launcher"]=True
        for rel,b in files.items():check((root/rel).read_bytes()==b,"R51_NW_ORIGINAL_CHANGED")
        result["runtime_sha256"]=runtime_sha;result["native_game_certified"]=False
        a.report.write_text(json.dumps(result,sort_keys=True)+"\n",encoding="utf8")
        print("R51_FIX6_GENUINE_NW_CONTEXT_PERCENT_AND_PREPAINT_PASS")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--prepare-runtime",type=Path)
    p.add_argument("--runtime-archive",type=Path)
    p.add_argument("--audit",type=Path);p.add_argument("--package",type=Path);p.add_argument("--report",type=Path)
    a=p.parse_args()
    if a.prepare_runtime:
        prepare_runtime(a.prepare_runtime)
    else:
        if not all((a.runtime_archive,a.audit,a.package,a.report)):p.error("runtime archive, audit, package and report required")
        run(a)
