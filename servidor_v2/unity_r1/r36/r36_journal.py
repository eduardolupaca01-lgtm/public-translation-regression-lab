"""Exact owned multi-file recovery; never adopt or overwrite foreign edits."""
import hashlib,os,shutil,tempfile
from pathlib import Path
from player import ordinary,relative_parts,inside,digest,read_json
from installer import canonical
from loose_catalog import _write_new
from r32_transaction import replace
MAX=64*1024*1024

def sha(data):return hashlib.sha256(data).hexdigest()
def present(path):return os.path.lexists(path)
def file(path):
    if not ordinary(path) or path.stat().st_nlink!=1 or not 0<path.stat().st_size<=MAX:
        raise ValueError("R36_RESOURCE_FILE")
    return path
def target(root,name,create=False):
    parts=relative_parts(name);p=Path(root)
    for i,part in enumerate(parts[:-1]):
        p=p/part
        if ordinary(p,True):continue
        # Only the documented native DFU locale directory can be absent.
        if present(p) or i!=len(parts)-2 or part!="Quests":
            raise ValueError("R36_TARGET_DIRECTORY")
        if create:p.mkdir()
    return p/parts[-1]
def current(root,name):
    p=target(root,name)
    return digest(file(p)) if present(p) else None
def state(root,targets,owned):
    states=[]
    for name,(before,after) in targets.items():
        actual=current(root,name)
        if actual not in (before,after) or before==after:
            raise ValueError("R36_RESOURCE_DRIFT")
        states.append(actual==after)
    if not owned and any(states):raise ValueError("R36_FOREIGN_TRANSLATION")
    return "installed" if all(states) else "pending" if any(states) else "restored" if owned else "available"
def receipt(targets,pin):
    return {"schema":"ia-unity-r36-journal-v1","approval_sha256":pin,
            "targets":{name:list(pair) for name,pair in targets.items()},
            "translation_memory":"previous-native-validated-opus","new_neural_inferences":0}
def names(i):return "%02d-old.bin"%i,"%02d-new.bin"%i
def verify(cache,targets,pin):
    if not ordinary(cache,True) or read_json(inside(cache,"receipt.json"))!=receipt(targets,pin):
        raise ValueError("R36_JOURNAL_IDENTITY")
    expected={"receipt.json"}
    for i,(_,pair) in enumerate(targets.items()):
        for name,want in zip(names(i),pair,strict=True):
            if want is not None:
                expected.add(name)
                if digest(file(inside(cache,name)))!=want:raise ValueError("R36_JOURNAL_HASH")
    if {p.name for p in cache.iterdir()}!=expected:raise ValueError("R36_JOURNAL_CONTENTS")
    return True
def publish(root,side,cache,targets,pin,candidate):
    if present(cache) or state(root,targets,False)!="available":
        raise ValueError("R36_JOURNAL_PUBLICATION")
    stage=Path(tempfile.mkdtemp(prefix=".r36-stage-",dir=side))
    try:
        for i,(name,(before,after)) in enumerate(targets.items()):
            a,b=names(i)
            if before is not None:
                raw=file(target(root,name)).read_bytes()
                if sha(raw)!=before:raise ValueError("R36_ORIGINAL_HASH")
                _write_new(stage/a,raw)
            data=file(inside(candidate,b)).read_bytes()
            if sha(data)!=after:raise ValueError("R36_CANDIDATE_HASH")
            _write_new(stage/b,data)
        _write_new(stage/"receipt.json",canonical(receipt(targets,pin)))
        verify(stage,targets,pin)
        if present(cache) or state(root,targets,False)!="available":raise ValueError("R36_JOURNAL_RACE")
        stage.rename(cache)
        verify(cache,targets,pin)
    finally:
        if stage.exists():shutil.rmtree(stage)
def transition(root,cache,targets,pin,install,closed):
    verify(cache,targets,pin);closed()
    state(root,targets,True)
    pairs=list(enumerate(targets.items()))
    if not install:pairs.reverse()
    for i,(name,(before,after)) in pairs:
        closed()
        current_hash=current(root,name);want=after if install else before
        if current_hash==want:continue
        previous=before if install else after
        if current_hash!=previous:raise ValueError("R36_TRANSITION_DRIFT")
        path=target(root,name,create=install)
        a,b=names(i)
        if install and before is None:
            data=file(inside(cache,b)).read_bytes()
            if sha(data)!=after or present(path):raise ValueError("R36_CREATE_DRIFT")
            _write_new(path,data)
        elif not install and before is None:
            if digest(file(path))!=after:raise ValueError("R36_REMOVE_DRIFT")
            path.unlink()
        else:
            old=file(inside(cache,a if install else b)).read_bytes()
            new=file(inside(cache,b if install else a)).read_bytes()
            if (sha(old),sha(new))!=(previous,want):raise ValueError("R36_CACHE_DRIFT")
            replace(path,old,new,cache.parent)
        if current(root,name)!=want:raise RuntimeError("R36_RESOURCE_POSTCONDITION")
    result=state(root,targets,True)
    if result!=("installed" if install else "restored"):raise RuntimeError("R36_TRANSITION")
    return result
