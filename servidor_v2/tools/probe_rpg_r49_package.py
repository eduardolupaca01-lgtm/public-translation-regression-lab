"""Exercise the actually packaged RPG worker on an authored, isolated MZ game.
No commercial content, text output, credentials or raw paths in the receipt."""
import argparse,hashlib,json,os,re,sqlite3,subprocess,sys,tempfile,time,unicodedata
from contextlib import closing
from pathlib import Path
from urllib.request import Request,urlopen
def check(condition,code):
    if not condition:raise RuntimeError(code)
def invoke(args):
    p=subprocess.run([str(a) for a in args],capture_output=True,timeout=180)
    check(p.returncode==0,"R49_PACKAGE_COMMAND_FAILED")
    return p.stdout.decode("utf8","replace")
def launch(worker,root):
    parent=subprocess.Popen([sys.executable,"-c","import time; time.sleep(360)"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    process=None
    try:
        process=subprocess.Popen([str(worker),"--game-root",str(root),"--parent-pid",str(parent.pid)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        bridge=root/"data"/"IATraductora"/"bridge.json"
        end=time.monotonic()+90
        while time.monotonic()<end:
            if process.poll() is not None:raise RuntimeError("R49_WORKER_EARLY_EXIT")
            if bridge.is_file():
                try:
                    item=json.loads(bridge.read_text("utf8"))
                    if item.get("schema")=="ia-traductora-bridge-v1" and re.fullmatch("[a-f0-9]{64}",item.get("token","")) and 0<item.get("port",0)<65536:
                        return parent,process,item
                except (OSError,ValueError,TypeError):pass
            time.sleep(.15)
        raise RuntimeError("R49_BRIDGE_TIMEOUT")
    except BaseException:
        stop(parent,process);raise
def stop(parent,process):
    if parent.poll() is None:parent.terminate()
    parent.wait(timeout=15)
    if process is not None:
        try:process.wait(timeout=40)
        except subprocess.TimeoutExpired:
            process.kill();process.wait(timeout=15)
            raise RuntimeError("R49_WORKER_CLEANUP_FAILED")
def request(desc,route,payload=None):
    data=None if payload is None else json.dumps(payload,ensure_ascii=False).encode()
    headers={"X-IA-Token":desc["token"]}
    if data is not None:headers["Content-Type"]="application/json"
    req=Request("http://127.0.0.1:%d%s"%(desc["port"],route),data=data,headers=headers)
    with urlopen(req,timeout=120) as response:return json.loads(response.read())
def digits(s):return sorted(int(unicodedata.normalize("NFKC",x)) for x in re.findall(r"[0-9０-９]+",s))
def validate(original,result):
    return isinstance(result,str) and result.strip() and not re.search(r"[\u3041-\u3096\u30a1-\u30fa\u3400-\u9fff\uff66-\uff9d]",result) and digits(original)==digits(result)
def run(a,mode):
    with tempfile.TemporaryDirectory(prefix="r49-"+mode+"-") as tmp:
        root=Path(tmp)/"fixture";root.mkdir()
        content=root
        (content/"js"/"plugins").mkdir(parents=True);(content/"data").mkdir()
        (root/"Game.exe").write_bytes(b"MZ\x00\x00")
        names=("rmmz_core","rmmz_managers","rmmz_objects","rmmz_scenes","rmmz_windows") if mode=="mz" else ("rpg_core","rpg_managers","rpg_objects","rpg_scenes","rpg_windows")
        for name in names:
            (content/"js"/(name+".js")).write_text("// synthetic fixture; not executed",encoding="utf8")
        registry=content/"js"/"plugins.js";registry.write_bytes(b"var $plugins = [];")
        system=content/"data"/"System.json";system.write_text('{"locale":"ja_JP","startMapId":1}',encoding="utf8")
        original={p:p.read_bytes() for p in [registry,system,root/"Game.exe"]}
        out=invoke([a.audit,"--game",root/"Game.exe","--package",a.package])
        check("RPG-MVMZ-R54-JA-FIX10-20261207" in out,"R49_INSTALL_IDENTITY")
        plugin=root/"js"/"plugins"/"IATraductora.js"
        owner=json.loads((root/"IA Traductora"/"owner-v1.json").read_text("utf8"))
        check(hashlib.sha256(plugin.read_bytes()).hexdigest()==owner["plugin_sha256"],"R49_INSTALLED_PLUGIN_SHA")
        check(b'RPG-MVMZ-R54-JA-FIX10-20261207' in plugin.read_bytes(),"R49_INSTALLED_PLUGIN_BUILD")
        worker=root/"IA Traductora"/".local"/"Rpg"/"engine"/"IATraductora.exe"
        check(hashlib.sha256(worker.read_bytes()).hexdigest()==owner["worker_sha256"],"R49_INSTALLED_WORKER_SHA")
        texts=["6戦目から敵が強くなる。","2人に贈り物を渡します。","おはようございます。","2周目は難易度が上がります。","1週目のゲームです。"]
        texts.extend(["おはようございます❤　今日はいい天気ですね❤","120センチの旗♥が風で揺れます♥","あら❤　図書館で新しい本を見つけてしまいました❤"])
        texts.extend(["目標の３分の１に達しました。","耐久力が0になると修理が必要です。","任務を終えても旅は続きます"])
        texts.extend(["山札","ファイア","山札 (14)","朝1","名声49以下","直前から"])
        payloads=[{"source":"ja","target":"es","texts":texts[i:i+6]} for i in range(0,len(texts),6)]
        def batch(desc):
            return [row for payload in payloads for row in request(desc,"/translate_batch",payload)["results"]]
        named_text="明日は Luna と図書館に行きます。"
        named_wire="IA_RPG_NAMES_V2:"+json.dumps([named_text,["Luna"]],ensure_ascii=False,separators=(",",":"))
        named_payload={"source":"ja","target":"es","text":named_wire}
        parent,process,desc=launch(worker,root)
        try:
            status=request(desc,"/status")
            check(status["active"],"R49_WORKER_NOT_ACTIVE")
            check(status.get("named_rpg") is True and status.get("named_rpg_v2") is True,"R61_PACKAGED_NAMED_V2_CAPABILITY")
            named_value=request(desc,"/translate",named_payload).get("translated")
            check(validate(named_text,named_value) and re.search(r"(?<!\w)Luna(?!\w)",named_value,re.I) and re.search(r"biblioteca",named_value,re.I),"R60_PACKAGED_NAMED_TRANSLATION")
            start=time.monotonic()
            cold=batch(desc)
            elapsed=round((time.monotonic()-start)*1000)
            check(len(cold)==len(texts),"R49_COLD_BATCH_LENGTH")
            values=[v.get("translated") for v in cold]
            for i,(src,value) in enumerate(zip(texts,values)):
                # These are neutral, authored fixtures, never user game text.
                print("R49_FIX2_PACKAGED_CASE "+json.dumps({"case":i+1,"result":cold[i]},ensure_ascii=True),flush=True)
                check(validate(src,value),"R49_REAL_OPUS_CASE_"+str(i+1))
                if i==1:check(re.search(r"regal|obsequi|present|don",value,re.I),"R49_REAL_OPUS_GIFT_CONTEXT")
                if i in (3,4):check(not re.search(r"\bsemanas?\b",value,re.I),"R50_PLAYTHROUGH_CONTEXT")
                if i>=5:check(re.findall(r"[♡♥❤☆★♪♫♬][\ufe0e\ufe0f]?",src)==re.findall(r"[♡♥❤☆★♪♫♬][\ufe0e\ufe0f]?",value),"R50_FIX1_PACKAGED_ORNAMENTS")
                if i==7:check(re.search(r"libr|biblioteca",value,re.I),"R50_FIX2_PACKAGED_DIALOGUE")
                if i==8:check("1/3" in value and re.search(r"objetivo|meta",value,re.I),"R54_FIX1_FRACTION")
                if i==9:check(re.search(r"repar|arregl",value,re.I),"R54_FIX1_ZERO")
                if i>=11:check(value==["Mazo","Fuego","Mazo (14)","Mañana 1","Fama 49 o menos","Desde el último punto"][i-11],"R57_PACKAGED_SHARED_TERMS")
                if i==3:check(re.search(r"(?:m[aá]s\s+(?:dif[ií]cil|complicad[oa]|exigente)|(?:dificultad|nivel|desaf[ií]o).{0,70}(?:aument|sub|increment|mayor|m[aá]s\s+alt)|(?:aument|sub|increment|mayor|m[aá]s\s+alt).{0,70}(?:dificultad|nivel|desaf[ií]o))",value,re.I),"R50_DIFFICULTY_CONTEXT")
        finally:stop(parent,process)
        db=root/"IA Traductora"/".local"/"Rpg"/"cache"/"translation-memory-v2.sqlite3"
        with closing(sqlite3.connect(db.resolve(strict=True).as_uri()+"?mode=ro",uri=True)) as c:
            check(c.execute("PRAGMA quick_check").fetchone()==("ok",),"R49_CACHE_INTEGRITY")
            check(c.execute("SELECT COUNT(*) FROM translations").fetchone()[0]>=len(texts),"R49_CACHE_MISSING")
            check(c.execute("SELECT translated FROM translations WHERE source=? AND original=?",("ja",named_wire)).fetchone()==(named_value,),"R60_PACKAGED_TYPED_KEY_NOT_PERSISTED")
        parent,process,desc=launch(worker,root)
        try:
            warm=batch(desc)
            check(request(desc,"/translate",named_payload).get("translated")==named_value,"R60_PACKAGED_NAMED_WARM_MISMATCH")
            check([v.get("translated") for v in warm]==values,"R49_CACHE_RESTART_MISMATCH")
            check(request(desc,"/status")["translated"]==0,"R49_WARM_REINFERENCE")
        finally:stop(parent,process)
        invoke([a.audit,"--game",root/"Game.exe","--recover"])
        for p,b in original.items():check(p.read_bytes()==b,"R49_RESTORE_ORIGINAL_MISMATCH")
        receipt={"schema":"r49-packaged-rpg-probe-v1","cases":len(texts),"cold_batch_ms":elapsed,"persisted":True,"warm_reused":True,"restored":True,"native_game_certified":False}
        receipt["mode"]=mode
        print("R49_PACKAGED_RPG_ACTUAL_OPUS_CACHE_RESTORE_PASS "+mode)
        return receipt
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--audit",type=Path,required=True);p.add_argument("--package",type=Path,required=True);p.add_argument("--report",type=Path,required=True)
    a=p.parse_args()
    receipts=[run(a,mode) for mode in ("mv","mz")]
    a.report.write_text(json.dumps({"schema":"r49-fix2-rpg-package-v1","branches":receipts},sort_keys=True)+"\n",encoding="utf8")
