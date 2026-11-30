"""Transfer only validated public fixture plans and observed hashes.

The authorized build never executes a third-party game. The separate
secretless visual job rebuilds the exact installed outputs without OPUS.
"""
import argparse,hashlib,json,os,re,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r22"))
MAX_JSON=256*1024
SHA=re.compile(r"[a-f0-9]{64}\Z")
COMMIT=re.compile(r"[a-f0-9]{40}\Z")
RESOURCES={"catalog","menu","quest"}

def sha(data):return hashlib.sha256(data).hexdigest()
def file_sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:raise ValueError("duplicate-json-key")
        result[k]=v
    return result
def load(path):
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=MAX_JSON:
        raise ValueError("bridge-file")
    return json.loads(path.read_text(encoding="utf-8-sig"),object_pairs_hook=unique)
def write(path,value):
    raw=json.dumps(value,ensure_ascii=True,separators=(",",":")).encode("utf8")
    if len(raw)>MAX_JSON:raise ValueError("bridge-size")
    with path.open("xb") as f:f.write(raw)

def require_sha(value):
    if not isinstance(value,str) or not SHA.fullmatch(value):raise ValueError("bridge-hash")
    return value
def validate_hashes(proof):
    if not isinstance(proof,dict) or set(proof)!={"schema","installed_sha256","original_menu_sha256","worker_sha256","cached_reinstall_twice"}:
        raise ValueError("hash-proof-fields")
    if proof["schema"]!="unity-r26-frozen-hashes-v1" or proof["cached_reinstall_twice"] is not True:
        raise ValueError("hash-proof")
    if not isinstance(proof["installed_sha256"],dict) or set(proof["installed_sha256"])!=RESOURCES:
        raise ValueError("hash-resource-set")
    for v in (*proof["installed_sha256"].values(),proof["original_menu_sha256"],proof["worker_sha256"]):require_sha(v)
    if proof["original_menu_sha256"]==proof["installed_sha256"]["menu"]:raise ValueError("unchanged-menu")
    return proof

def validate_document(doc,run,commit):
    if not isinstance(doc,dict) or set(doc)!={"schema","run","commit","profile","gui_pass","preview_sha256","proof","plans"}:
        raise ValueError("bridge-fields")
    if doc["schema"]!="unity-r26-bridge-v1" or doc["profile"]!="dfu-2019.4.40f1-cve2025" or doc["gui_pass"] is not True:
        raise ValueError("bridge-identity")
    if not isinstance(run,str) or not run.isdecimal() or not COMMIT.fullmatch(commit) or (doc["run"],doc["commit"])!=(run,commit):
        raise ValueError("bridge-run")
    require_sha(doc["preview_sha256"]);validate_hashes(doc["proof"])
    if not isinstance(doc["plans"],dict) or set(doc["plans"])!=RESOURCES or not all(isinstance(v,dict) for v in doc["plans"].values()):
        raise ValueError("bridge-plans")
    return doc

def require_payloads(proof,payloads,original_menu):
    validate_hashes(proof)
    if set(payloads)!=RESOURCES or not all(isinstance(v,bytes) and 0<len(v)<=MAX_JSON for v in payloads.values()):
        raise ValueError("bridge-payloads")
    if sha(original_menu)!=proof["original_menu_sha256"] or {k:sha(v) for k,v in payloads.items()}!=proof["installed_sha256"]:
        raise ValueError("bridge-output-hash")
    return payloads

def rebuild(player,doc):
    import integrated as r
    root,pins=r.base.old.registered(player)
    plans=doc["plans"]
    cp,catalog=r.base.checked_plan(player,plans["catalog"])
    if cp["pins"]!=pins:raise ValueError("bridge-publisher-pin")
    original_menu=r.base.menu.backup_bytes(r.base.menu.menu_path(root))
    raw=r.source_bytes(root)
    payloads={"catalog":catalog,"menu":r.base.apply(original_menu,plans["menu"]),
              "quest":r.quest.render(raw,plans["quest"])}
    return require_payloads(doc["proof"],payloads,original_menu),original_menu

def export(player,preview,worker,hashes,out):
    import integrated as r
    if r.status(player)["state"]!="restored":raise ValueError("not-restored")
    root,_=r.base.old.registered(player)
    side=r.base.old.owned_side(root)
    if side is None:raise ValueError("no-frozen-plans")
    proof=validate_hashes(load(hashes))
    if file_sha(worker)!=proof["worker_sha256"]:raise ValueError("wrong-embedded-worker")
    plans={k:load(side/name) for k,name in (("catalog",r.base.PLAN),("menu",r.base.menu.PLAN),("quest",r.PLAN))}
    doc={"schema":"unity-r26-bridge-v1","run":os.environ["GITHUB_RUN_ID"],"commit":os.environ["GITHUB_SHA"],
         "profile":r.base.old.PROFILE,"gui_pass":True,"preview_sha256":file_sha(preview),"proof":proof,"plans":plans}
    validate_document(doc,doc["run"],doc["commit"]);rebuild(player,doc)
    # status and the original plans/receipts are verified by the real R22
    # code; this artifact contains no original asset, model, binary or token.
    write(out,doc)
    print("UNITY_R26_FROZEN_BRIDGE_PASS "+json.dumps({"run":doc["run"],"installed_sha256":proof["installed_sha256"],
        "preview_sha256":doc["preview_sha256"],"worker_sha256":proof["worker_sha256"],"cache_reopen":True}),flush=True)

def seed(player,doc):
    import integrated as r
    root,_=r.base.old.registered(player)
    if r.status(player)["state"]!="available" or r.base.old.owned_side(root) is not None:
        raise ValueError("bridge-nonfresh-game")
    expected,menu=rebuild(player,doc)
    side=r.sidecar(root,True)
    r._write_new(side/r.base.menu.BACKUP,menu)
    for name,key in ((r.base.PLAN,"catalog"),(r.base.menu.PLAN,"menu"),(r.PLAN,"quest")):
        r._write_new(side/name,r.base.ordered_json(doc["plans"][key]))
    def no_model(_):raise RuntimeError("bridge-unexpected-model-request")
    if r.install(player,player,client_factory=no_model)["state"]!="installed":raise RuntimeError("bridge-install")
    targets={"catalog":root/r.base.DEST,"menu":r.base.menu.menu_path(root),"quest":r.target_path(root)}
    if any(p.read_bytes()!=expected[k] for k,p in targets.items()):raise RuntimeError("bridge-installed-bytes")
    return targets

if __name__=="__main__":
    a=argparse.ArgumentParser()
    for name in ("player","preview","worker","hashes","out"):a.add_argument("--"+name,type=Path,required=True)
    v=a.parse_args();export(v.player,v.preview,v.worker,v.hashes,v.out)
