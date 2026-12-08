"""Installed hybrid worker, neutral fixtures only; no game executable is run."""
import argparse,hashlib,json,re,secrets,sqlite3,struct,subprocess,sys,tempfile,time
from pathlib import Path
from contextlib import closing
from probe_rpg_r49_package import check,invoke,request,stop,validate
SCRIPTS=("js/lib/phaser.min.js","js/lib/mv/Game_Message.js","js/lib/mv/Game_Interpreter.js","data/bundle.js","js/core/ui.js","js/core/storage.js","js/mv/bridge.js","js/boot.js")
def launch(worker,root):
    parent=subprocess.Popen([sys.executable,"-c","import time;time.sleep(360)"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    session=secrets.token_hex(16)
    process=None;bridge=worker.parent.parent/("hybrid-"+session+".json")
    try:
        process=subprocess.Popen([str(worker),"--game-root",str(root),"--parent-pid",str(parent.pid),"--rpg-hybrid-session",session],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        end=time.monotonic()+90
        while time.monotonic()<end:
            if process.poll() is not None:raise RuntimeError("R51_HYBRID_EARLY_EXIT")
            if bridge.is_file():
                try:
                    item=json.loads(bridge.read_text("utf8"))
                    if item.get("schema")=="ia-traductora-bridge-v1" and item.get("session")==session and item.get("parent_pid")==parent.pid and re.fullmatch("[a-f0-9]{64}",item.get("token","")) and 0<item.get("port",0)<65536:
                        return parent,process,item,bridge
                except (OSError,ValueError,TypeError):pass
            time.sleep(.15)
        raise RuntimeError("R51_HYBRID_BRIDGE_TIMEOUT")
    except BaseException:
        stop(parent,process);raise
def fixture_pe(dll=False):
    # Matches the authored structural Go fixture; never executed.
    raw=bytearray(1024);raw[:2]=b"MZ";struct.pack_into("<I",raw,60,0x80)
    raw[0x80:0x84]=b"PE\0\0"
    struct.pack_into("<HH",raw,0x84,0x8664,1)
    struct.pack_into("<HH",raw,0x94,0xf0,0x2022 if dll else 0x22)
    struct.pack_into("<H",raw,0x98,0x20b)
    struct.pack_into("<I",raw,0x98+16,0x1000)
    struct.pack_into("<I",raw,0x98+56,0x2000)
    if not dll:raw[512:519]=b"nw.dll\0"
    return bytes(raw)
def main(a):
    with tempfile.TemporaryDirectory(prefix="r51-hybrid-") as temp:
        root=Path(temp)/"fixture";root.mkdir()
        index="<html><body><div id=\"uiLayer\"></div>"+ "".join('<script src="'+v+'?v=1.00"></script>' for v in SCRIPTS)+"</body></html>"
        files={"Juego de prueba.exe":fixture_pe(),"nw.dll":fixture_pe(True),"package.json":b'{"main":"www/index.html"}',"www/index.html":index.encode(),"www/data/mv/System.json":b"{}"}
        for rel in SCRIPTS:files["www/"+rel]=b"fixture"
        for rel,b in files.items():
            p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
        out=invoke([a.audit,"--game",root/"Juego de prueba.exe","--package",a.package])
        check("RPG-HYBRID-R51-FIX6-20261207" in out,"R51_HYBRID_IDENTITY")
        side=root/"IA Traductora";worker=side/".local"/"Rpg"/"engine"/"IATraductora.exe"
        receipt=json.loads((side/"install"/"hybrid"/"receipt.json").read_text("utf8"))
        sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
        check(sha(root/"www/js/ia-hybrid-r51.js")==receipt["adapter_sha256"],"R51_ADAPTER_SHA")
        check(sha(root/"www/index.html")==receipt["after_sha256"],"R51_INDEX_SHA")
        texts=["2人に贈り物を渡します。","おはようございます。","120センチの旗♥が風で揺れます♥"]
        payload={"source":"ja","target":"es","texts":texts}
        parent,process,desc,bridge=launch(worker,root)
        try:
            check(request(desc,"/status")["active"],"R51_HYBRID_WORKER")
            cold=request(desc,"/translate_batch",payload)["results"]
            values=[v.get("translated") for v in cold]
            check(len(values)==len(texts),"R51_HYBRID_RESULT_COUNT")
            for src,out in zip(texts,values):
                check(validate(src,out),"R51_HYBRID_TRANSLATION")
                check(src.count("♥")==out.count("♥"),"R51_HYBRID_ORNAMENT")
        finally:stop(parent,process)
        check(not bridge.exists(),"R51_HYBRID_DESCRIPTOR_LEFT")
        db=worker.parent.parent/"cache"/"translation-memory-v2.sqlite3"
        with closing(sqlite3.connect(db.resolve(strict=True).as_uri()+"?mode=ro",uri=True)) as c:
            check(c.execute("PRAGMA quick_check").fetchone()==("ok",),"R51_HYBRID_CACHE")
        parent,process,desc,bridge=launch(worker,root)
        try:
            warm=request(desc,"/translate_batch",payload)["results"]
            check([v.get("translated") for v in warm]==values,"R51_HYBRID_WARM")
            check(request(desc,"/status")["translated"]==0,"R51_HYBRID_REINFERENCE")
        finally:stop(parent,process)
        check(not bridge.exists(),"R51_HYBRID_DESCRIPTOR_LEFT")
        invoke([a.audit,"--game",root/"Juego de prueba.exe","--recover"])
        for rel,b in files.items():check((root/rel).read_bytes()==b,"R51_HYBRID_ORIGINAL_CHANGED")
        check(not (root/"www/data/IATraductora").exists(),"R51_HYBRID_PRIVATE_DATA_PATH")
        check(db.is_file(),"R51_HYBRID_CACHE_LOST")
        a.report.write_text(json.dumps({"schema":"r51-hybrid-package-v1","cases":len(texts),"warm_reused":True,"restored":True,"native_game_certified":False})+"\n",encoding="utf8")
        print("R51_INSTALLED_HYBRID_OPUS_CACHE_RESTORE_PASS")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--audit",type=Path,required=True);p.add_argument("--package",type=Path,required=True);p.add_argument("--report",type=Path,required=True)
    main(p.parse_args())
