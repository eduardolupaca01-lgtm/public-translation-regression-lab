"""R14 native loose CSV route. Explicit documented profile, not binary rewriting.
Only a new localization table may be installed; no pre-existing file is replaced.
"""
import csv,hashlib,io,json,os,re,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for folder in ("r2","r5","r8"):sys.path.insert(0,str(HERE.parent/folder))
from player import inspect,digest,inside,root_dir,ordinary,SHA
from installer import operation_lock,sidecar,canonical
from unity_pipeline import Queue,controls,valid
from segmented_queue import run_slice
from release_probe import EXE,DATA,CATALOG,GAME_ASSEMBLY,VERSION

TABLE="Internal_Strings.csv"
DEST=DATA+"/StreamingAssets/Text/"+TABLE
CONTEXT="dfu:Internal_Strings"
# Only these documented display keys are exercised by this initial profile.
# Other rows and formats remain untouched, including names and game logic.
SELECTED=("saveGame","loadGame","gameSaved","gameLoaded","youHaveNoArrows","thingJustDied")
KEY=re.compile(r"[A-Za-z0-9_.:\'-]{1,200}\Z")
MAX_CSV=8*1024*1024
# Independently verified publisher release identities, CI 46423126316.
PUBLISHED_PINS={
    "x86":{"exe":"7e4947cdd612a19b520ff0a7c1e6dcfe7cb27369ef87fb34fdc057dcf16392bb",
           "assembly":"16ea5bc1daf3a690e3afee3e4262c672e2fb0df09c4e69a7ded55049eee82576",
           "catalog":"e66aa81fb63d9b7e3aadd24884aca67928306ba977640e114136c42075b905b7"},
    "x64":{"exe":"53727fbd8e54eb7a70015d9f90154c121ef6a90883db71f97d67a8d637187a39",
           "assembly":"8e6931d70a3130310124f5c0be6933251a4f6b83831b1181f2b76e33d4aa1742",
           "catalog":"e66aa81fb63d9b7e3aadd24884aca67928306ba977640e114136c42075b905b7"}}


def read_table(path):
    if not ordinary(path) or not 0<path.stat().st_size<=MAX_CSV:raise ValueError("catalog-file")
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.reader(f,strict=True)
        if next(reader,None)!=["Key","Value"]:raise ValueError("catalog-header")
        result={}
        for row in reader:
            if len(row)!=2 or not KEY.fullmatch(row[0]) or row[0] in result or "\0" in row[1] or len(row[1])>100000:
                raise ValueError("catalog-row")
            result[row[0]]=row[1]
        if not result:raise ValueError("empty-catalog")
        return result

def encode_table(rows):
    if not rows:raise ValueError("empty-patch")
    f=io.StringIO(newline="")
    writer=csv.writer(f,lineterminator="\r\n")
    writer.writerow(("Key","Value"))
    for key,value in rows.items():
        if not KEY.fullmatch(key) or not isinstance(value,str) or not value.strip() or value[0] in "\r\n" or value[-1] in "\r\n" or "\0" in value:
            raise ValueError("patch-row")
        writer.writerow((key,value))
    return f.getvalue().encode("utf-8-sig")

def profile(exe,pins):
    # Pins must be supplied by a trusted profile (in QA: the SHA-verified
    # publisher archive), never learned from an arbitrary user's directory.
    if set(pins)!={"exe","assembly","catalog"} or any(not isinstance(v,str) or not SHA.fullmatch(v) for v in pins.values()):raise ValueError("profile-pins")
    exe=Path(exe).absolute();root=root_dir(exe.parent)
    if exe.name!=EXE:raise ValueError("profile-name")
    info=inspect(exe)
    if info["version"]!=VERSION or info["backend"]!="mono" or info["route"]=="hold":raise ValueError("profile-player")
    if pins!=PUBLISHED_PINS.get(info["arch"]):raise ValueError("unregistered-release")
    for key,rel in (("exe",EXE),("assembly",GAME_ASSEMBLY),("catalog",CATALOG)):
        if digest(inside(root,rel))!=pins[key]:raise ValueError("profile-file-sha")
    return root,read_table(inside(root,CATALOG))

def prepare(exe,pins,client,model,keys=SELECTED):
    root,source=profile(exe,pins)
    keys=tuple(keys)
    if not keys or len(keys)!=len(set(keys)) or not set(keys).issubset(SELECTED):raise ValueError("profile-keys")
    # Persist full validated text by stable key. No game-owned file changes.
    q=Queue(root);jobs={}
    try:
        for key in keys:
            text=source[key]
            controls(text)
            context=json.dumps([CONTEXT,key],separators=(",",":"))
            jobs[key]=q.enqueue(context,"en",text,model=model,priority=0)
        # Dedicated model namespace for the file route; bounded progress.
        for _ in range(2000):
            if all(q.get(j) is not None for j in jobs.values()):break
            if run_slice(q,client,model=model)=="idle":break
        translations={}
        for key,job in jobs.items():
            answer=q.get(job)
            if answer is None or not valid(source[key],answer):raise RuntimeError("UNITY_R14_CATALOG_INCOMPLETE:"+key)
            translations[key]=answer
        raw=encode_table(translations)
        return {"schema":"ia-unity-r14-loose-csv-v1","pins":dict(pins),"target":DEST,"rows":translations,
                "payload_sha256":hashlib.sha256(raw).hexdigest()}
    finally:q.close()

def _verify_plan(exe,plan):
    if not isinstance(plan,dict) or set(plan)!={"schema","pins","target","rows","payload_sha256"} or plan["schema"]!="ia-unity-r14-loose-csv-v1" or plan["target"]!=DEST:
        raise ValueError("plan")
    root,source=profile(exe,plan["pins"])
    rows=plan["rows"]
    if not isinstance(rows,dict) or not rows or not set(rows).issubset(SELECTED):raise ValueError("plan-rows")
    for key,answer in rows.items():
        if not valid(source[key],answer):raise ValueError("plan-translation")
    raw=encode_table(rows)
    if hashlib.sha256(raw).hexdigest()!=plan["payload_sha256"]:raise ValueError("plan-sha")
    target=inside(root,DATA+"/StreamingAssets/Text",True)/TABLE
    return root,target,raw

def _write_new(path,data):
    # Same-volume hard link publishes only complete bytes, with no overwrite.
    # A filesystem without this primitive is held, not silently weakened.
    fd,tmp=tempfile.mkstemp(prefix=".ia-r14-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.link(tmp,path)
    finally:Path(tmp).unlink(missing_ok=True)

def expected_receipt(plan):
    return canonical({"schema":"ia-unity-r14-receipt-v1","target":DEST,"source":plan["pins"]["catalog"],"output":plan["payload_sha256"]})

def publish_locked(exe,plan,side):
    # Caller holds the same game-owned operation lock for the entire operation.
    root,target,raw=_verify_plan(exe,plan)
    if side!=sidecar(root):raise ValueError("lock-scope")
    receipt=side/"r14-loose-csv.json";expected=expected_receipt(plan)
    if receipt.exists() or receipt.is_symlink():
        if not ordinary(receipt) or receipt.read_bytes()!=expected:raise ValueError("existing-receipt")
    elif target.exists() or target.is_symlink():raise ValueError("foreign-translation")
    else:_write_new(receipt,expected)
    if target.exists() or target.is_symlink():
        if not ordinary(target) or digest(target)!=plan["payload_sha256"]:raise ValueError("foreign-translation")
        return "already-installed"
    _write_new(target,raw)
    if read_table(target)!=plan["rows"]:raise RuntimeError("published-csv")
    return "installed"

def publish(exe,plan):
    root,_,_=_verify_plan(exe,plan);side=sidecar(root,True)
    with operation_lock(side):return publish_locked(exe,plan,side)

def restore_locked(exe,plan,side):
    root,target,raw=_verify_plan(exe,plan)
    if side!=sidecar(root):raise ValueError("lock-scope")
    receipt=side/"r14-loose-csv.json";expected=expected_receipt(plan)
    if not ordinary(receipt) or receipt.read_bytes()!=expected:raise ValueError("receipt")
    if not target.exists() and not target.is_symlink():return "not-installed"
    if not ordinary(target) or digest(target)!=plan["payload_sha256"]:raise ValueError("changed-translation-preserved")
    target.unlink()
    return "restored"

def restore(exe,plan):
    root,_,_=_verify_plan(exe,plan);side=sidecar(root)
    with operation_lock(side):return restore_locked(exe,plan,side)
