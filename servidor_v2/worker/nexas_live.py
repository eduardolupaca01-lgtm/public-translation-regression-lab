"""Read-only NeXAS 1.05 live-dialogue translation, isolated from other engines."""
from __future__ import annotations
import argparse, base64, hashlib, json, re, time, types, unicodedata
from pathlib import Path
from nexas_runtime import PROFILE, MARKER, Memory, fail, scan, verified_inputs
from nexas_session import digest, is_link, write_json

def key(s):
    return re.sub(r"\s+", " ", MARKER.sub(" ", unicodedata.normalize("NFC",s))).strip()
def catalog_index(catalog):
    index={}
    for script,rows in catalog.values():
        for i,parts in rows.items():
            if not any(not p for p,_ in parts):continue
            s=key(script.strings[i].decode("cp932"))
            if s and len(s)<=1800:index[s]=s
    return index
def clean_translation(source,t,quality):
    if not isinstance(t,str) or quality("en",source,t):return None
    t=unicodedata.normalize("NFC",t).strip()
    if not t or len(t)>1800 or any(unicodedata.category(c).startswith("C") and c!="\n" for c in t):return None
    if not re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]",t):return None
    return t
def process_request(path,index,model,memory,quality):
    ident=path.stem
    result={"schema":"ia-nexas-live-v2","id":ident,"code":"unknown"}
    try:
        if not re.fullmatch("[0-9a-f]{64}",ident) or is_link(path) or path.stat().st_size>8192:return result
        req=json.loads(path.read_text("utf8"))
        raw=base64.b64decode(req["raw"],validate=True)
        if req["id"]!=ident or not 0<len(raw)<=2048 or hashlib.sha256(raw).hexdigest()!=ident:return result
        s=index.get(key(raw.decode("cp932","strict")))
        if not s:return result
    except (ValueError, KeyError, TypeError, OSError):return result
    try:
        cached=clean_translation(s,memory.get(s),quality)
        if cached:result.update(code="cached",text=cached);return result
        out=model.translate_many("en",[s])
        t=clean_translation(s,out[0] if len(out)==1 else None,quality)
        if t:
            memory.put_many([(s,t)])
            result.update(code="translated",text=t)
        else:result["code"]="rejected"
    except Exception:result["code"]="error"
    return result
def run(game,side,ipc,provider):
    engine=side/"engine"
    if any(is_link(p) for p in (side,engine,ipc,ipc/"requests",ipc/"results")):fail("RUTA")
    report={"schema":"ia-nexas-live-v2","code":"loading","catalog":0,"cached":0,"translated":0,"unknown":0,"rejected":0,"error":0}
    diag=ipc/"diagnostic.json"
    write_json(diag,report)
    entries,_=verified_inputs(types.SimpleNamespace(exe=game,script=game.parent/"Script.pac",config=game.parent/"Config.pac"))
    _,catalog=scan(entries);index=catalog_index(catalog)
    Model,quality=provider
    fp=hashlib.sha256((PROFILE+"|live-v2|"+ "|".join(digest(engine/"models"/"opus_en_es"/n) for n in ("model.bin","config.json","source.spm","target.spm"))).encode()).hexdigest()
    model=Model(engine,pilot_threads=2)
    memory=Memory(side/"translation-memory-nexas-live-v2.sqlite3",fp)
    try:
        report.update(code="ready",catalog=len(index));write_json(diag,report)
        while not (ipc/"stop.json").exists():
            # Prefer the line currently requested, not a whole-game preprocessing batch.
            pending=sorted((p for p in (ipc/"requests").glob("*.json") if not (ipc/"results"/p.name).exists()),key=lambda p:p.stat().st_mtime_ns,reverse=True)
            if not pending:time.sleep(.1);continue
            p=pending[0];result=process_request(p,index,model,memory,quality)
            write_json(ipc/"results"/p.name,result)
            report[result["code"]]+=1;write_json(diag,report)
    finally:memory.close()
    return 0
def selftest(engine,provider):
    Model,quality=provider
    model=Model(engine,pilot_threads=2)
    lines=["The girl is waiting for the train.","We will meet again tomorrow."]
    out=model.translate_many("en",lines)
    if len(out)!=len(lines) or not any(clean_translation(s,t,quality) for s,t in zip(lines,out)):fail("OPUS_REAL")
    return {"schema":"ia-nexas-live-v2","code":"IA_NEXAS_OPUS_REAL_VERIFICADO"}
def cli(argv,provider):
    parser=argparse.ArgumentParser()
    for n in ("game","side","ipc","selftest-engine","diagnostic-file"):parser.add_argument("--"+n,type=Path)
    a=parser.parse_args(argv)
    diag=a.diagnostic_file or (a.ipc/"diagnostic.json" if a.ipc else None)
    try:
        if a.selftest_engine and diag:write_json(diag,selftest(a.selftest_engine,provider));return 0
        if not a.game or not a.side or not a.ipc:fail("ARGUMENTOS")
        game=a.game.absolute();side=a.side.absolute();ipc=a.ipc.absolute()
        if side!=game.parent/"IA Traductora"/".local"/"NeXAS" or ipc.parent!=side or not ipc.name.startswith("live-"):fail("RUTA")
        return run(game,side,ipc,provider)
    except Exception:
        if diag:
            try:write_json(diag,{"schema":"ia-nexas-live-v2","code":"worker-error"})
            except Exception:pass
        return 1
