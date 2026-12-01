"""Recoverable local journal; trusted profile fixes every before/after hash.
Closed game + advisory lock; not a global multi-file atomic transaction."""
import hashlib,os,shutil,tempfile
from pathlib import Path
from player import ordinary,inside,digest,relative_parts,read_json
from installer import canonical
from loose_catalog import _write_new
import r32_memory as memory
MAX=64*1024**2
CACHE="r32-il2cpp"
RECEIPT="receipt.json"

def file(path):
    if not ordinary(path) or path.stat().st_nlink!=1 or not 0<path.stat().st_size<=MAX:
        raise ValueError("r32-resource-file")
    return path
def sha(raw):return hashlib.sha256(raw).hexdigest()
def present(path):return os.path.lexists(path)

def inventory(root):
    root=Path(root)
    result={};seen=set()
    def failed(e):raise e
    for parent,dirs,names in os.walk(root,followlinks=False,onerror=failed):
        base=Path(parent)
        for name in list(dirs):
            p=base/name
            if not ordinary(p,True):raise ValueError("r32-linked-directory")
            if base==root and name=="IA Traductora":dirs.remove(name)
        for name in names:
            p=base/name
            if not ordinary(p) or p.stat().st_nlink!=1:raise ValueError("r32-linked-file")
            rel=p.relative_to(root).as_posix()
            relative_parts(rel)
            if rel.casefold() in seen or len(result)>=20000:raise ValueError("r32-inventory-alias")
            seen.add(rel.casefold());result[rel]=digest(p)
    return result

def state_hashes(actual,original,targets,owned):
    if not targets or set(actual)!=set(original):raise ValueError("r32-inventory-drift")
    if any(actual[k]!=v for k,v in original.items() if k not in targets):
        raise ValueError("r32-unrelated-drift")
    values=[]
    for name,(old,new) in targets.items():
        if original.get(name)!=old or old==new or actual.get(name) not in (old,new):
            raise ValueError("r32-target-drift")
        values.append(actual[name]==new)
    if not owned and any(values):raise ValueError("r32-foreign-translation")
    return "installed" if all(values) else "pending" if any(values) else "restored" if owned else "available"

def metadata(pin,calls,context_memory=None):
    if type(calls)!=int or not 0<=calls<=18:raise ValueError("r32-neural-count")
    result={"schema":"ia-unity-r32-journal-v1","approval_sha256":pin,"neural_calls":calls}
    if context_memory is not None:
        result["schema"]="ia-unity-r32-journal-v2"
        result["context_memory"]=memory.validate(context_memory)
    return result
def payload_paths(cache,i):return cache/("%02d-old.bin"%i),cache/("%02d-new.bin"%i)

def check_cache(cache,targets,pin):
    if not ordinary(cache,True):raise ValueError("r32-cache-directory")
    receipt=read_json(file(inside(cache,RECEIPT)),4096)
    if not isinstance(receipt,dict) or receipt!=metadata(pin,receipt.get("neural_calls"),receipt.get("context_memory")):
        raise ValueError("r32-cache-identity")
    names={RECEIPT}
    for i,(_,pins) in enumerate(targets.items()):
        for path,want in zip(payload_paths(cache,i),pins,strict=True):
            names.add(path.name)
            if digest(file(path))!=want:raise ValueError("r32-cache-payload-drift")
    if {p.name for p in cache.iterdir()}!=names:raise ValueError("r32-cache-contents")
    return receipt

def publish_cache(root,side,targets,candidate,pin,calls,context_memory=None):
    cache=side/CACHE
    if present(cache):raise ValueError("r32-cache-exists")
    staging=Path(tempfile.mkdtemp(prefix=".r32-stage-",dir=side))
    try:
        for i,(name,(old,new)) in enumerate(targets.items()):
            original=file(inside(root,name)).read_bytes()
            output=file(inside(candidate,"%02d-new.bin"%i)).read_bytes()
            if (sha(original),sha(output))!=(old,new):raise ValueError("r32-candidate-hash")
            a,b=payload_paths(staging,i)
            _write_new(a,original);_write_new(b,output)
        _write_new(staging/RECEIPT,canonical(metadata(pin,calls,context_memory)))
        check_cache(staging,targets,pin)
        if present(cache):raise ValueError("r32-cache-race")
        os.rename(staging,cache)
        return check_cache(cache,targets,pin)
    finally:
        if staging.exists():shutil.rmtree(staging)

def replace(path,expected,output,side):
    if digest(file(path))!=sha(expected):raise ValueError("r32-resource-race")
    # Same-volume temp inside owned sidecar; crash leftovers cannot pollute
    # original inventory or prevent journal recovery.
    fd,temp=tempfile.mkstemp(prefix=".r32-write-",dir=side)
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(output);stream.flush();os.fsync(stream.fileno())
        if digest(file(path))!=sha(expected):raise ValueError("r32-resource-race")
        os.replace(temp,path)
        if digest(file(path))!=sha(output):raise RuntimeError("r32-resource-postcondition")
    finally:Path(temp).unlink(missing_ok=True)

def transition(root,cache,original,targets,pin,install,closed,replace_file=replace):
    check_cache(cache,targets,pin)
    closed()
    state_hashes(inventory(root),original,targets,True)
    pairs=list(enumerate(targets.items()))
    if not install:pairs.reverse()
    for i,(name,(old,new)) in pairs:
        closed()
        path=file(inside(root,name))
        a,b=payload_paths(cache,i)
        previous,desired=(a,b) if install else (b,a)
        current=digest(path);wanted=new if install else old
        if current==wanted:continue
        if current!=(old if install else new):raise ValueError("r32-resource-drift")
        before,after=file(previous).read_bytes(),file(desired).read_bytes()
        if sha(before)!=current or sha(after)!=wanted:raise ValueError("r32-cache-race")
        replace_file(path,before,after,cache.parent)
    state=state_hashes(inventory(root),original,targets,True)
    if state!=("installed" if install else "restored"):raise RuntimeError("r32-postcondition")
    return state
