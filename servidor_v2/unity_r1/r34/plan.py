"""R34 bounded artifact provenance. Previous passes are not new coverage."""
import hashlib,json,re
from pathlib import Path
R32_RUN="46555510047"
R32_COMMIT="2a0975d2395e69ad5f60c2f3ad0b34107b6f1de2"
R33_RUN="46559667626"
R33_COMMIT="244f3676e10fd46e4763dc0c26be38a7f931dd80"
MAX=256*1024
def unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:raise ValueError("r34-duplicate-key")
        result[k]=v
    return result
def encode(value):return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("utf8")
def sha(value):return hashlib.sha256(encode(value)).hexdigest()
def read(path,maximum=MAX):
    p=Path(path)
    if not p.is_file() or p.is_symlink() or not 0<p.stat().st_size<=maximum:raise ValueError("r34-receipt-file")
    return json.loads(p.read_text(encoding="utf-8-sig"),object_pairs_hook=unique)
def write(path,value):
    data=encode(value)
    if len(data)>MAX:raise ValueError("r34-receipt-size")
    with Path(path).open("xb") as out:out.write(data)
def prior_gate(r32,r33):
    if (r32.get("schema"),r32.get("run"),r32.get("commit"),r32.get("stable_source_blobs"),
        r32.get("pass"),r32.get("all_versions_certified"),r32.get("binary_published"))!=(
        "unity-r32-final-qa-v1",R32_RUN,R32_COMMIT,318,True,False,False):
        raise ValueError("r34-r32-evidence")
    if (r33.get("schema"),r33.get("pass"),r33.get("real_opus_worker"),r33.get("controlled_slots"),
        r33.get("unity_native_render_certified"),r33.get("owner_worker_stopped"),r33.get("originals_unchanged"))!=(
        "unity-r33-live-worker-v1",True,True,True,False,True,True):
        raise ValueError("r34-r33-evidence")
    memory=r33.get("memory",{})
    if memory.get("entries")!=3 or memory.get("same_completed_queue_records") is not True or not re.fullmatch(r"[a-f0-9]{64}",memory.get("unchanged_sha256","")):
        raise ValueError("r34-r33-memory")
def discovery(doc):
    if not isinstance(doc,dict) or set(doc)!={"schema","r32_run","r33_run","mono","il2cpp"}:
        raise ValueError("r34-discovery-fields")
    if (doc["schema"],doc["r32_run"],doc["r33_run"])!=("unity-r34-discovery-v1",R32_RUN,R33_RUN):
        raise ValueError("r34-discovery-provenance")
    if not isinstance(doc["mono"],list) or len(doc["mono"])!=3 or not isinstance(doc["il2cpp"],list) or len(doc["il2cpp"])!=10:
        raise ValueError("r34-discovery-scope")
    return doc
def translated(doc,plan):
    discovery(doc)
    if not isinstance(plan,dict) or set(plan)!={"schema","discovery_sha256","model","mono","il2cpp","neural_calls","cache_reopen_calls"}:
        raise ValueError("r34-plan-fields")
    if (plan["schema"],plan["discovery_sha256"],plan["cache_reopen_calls"])!=("unity-r34-opus-v1",sha(doc),0):
        raise ValueError("r34-plan-provenance")
    if not re.fullmatch(r"r15-file-[a-f0-9]{64}",plan["model"]):raise ValueError("r34-model-identity")
    counts=plan["neural_calls"]
    if not isinstance(counts,dict) or set(counts)!={"mono","il2cpp"} or any(type(v)!=int or not 1<=v<=128 for v in counts.values()):
        raise ValueError("r34-neural-count")
    for name,field in (("mono","answers"),("il2cpp","answer")):
        rows=plan[name]
        if not isinstance(rows,list) or [{k:v for k,v in row.items() if k!=field} for row in rows]!=doc[name]:
            raise ValueError("r34-plan-row-identity:"+name)
        if any(field not in row for row in rows):raise ValueError("r34-plan-answer")
    return plan
