"""Motor 17: private preparation of a verified NeXAS game. No original writes."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import types
import hashlib
from nexas_runtime import (
    PROFILE, EXE_SHA, SCRIPT_SHA, CONFIG_SHA, Memory, display, fail, scan,
    verified_inputs, translate_catalog, atomic_new, get_file, sha,
)
ASSET_SUFFIXES={".pac",".ttf",".otf",".dll",".ini",".cfg",".dat",".bmp",".png",".jpg",".ogg",".wav",".mpg",".mpeg",".wmv",".avi",".mp4"}
ASSET_DIRS={"movie","movies","data","sound","bgm","se","voice","fonts"}
RECEIPT=".nexas-copy-v1.json"
def is_link(p):
    return p.is_symlink() or getattr(p.lstat(),"st_file_attributes",0)&0x400!=0
def digest(p):
    if is_link(p) or not p.is_file():fail("RUTA")
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()
def write_json(path,report):
    if path.is_symlink() or (path.exists() and not path.is_file()):fail("DIAGNOSTICO_RUTA")
    fd,tmp=tempfile.mkstemp(prefix=".nexas-status-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf8") as f:json.dump(report,f,ensure_ascii=True);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def inventory(game):
    root=game.parent
    files=[game]
    def visit(folder):
        for p in sorted(folder.iterdir(),key=lambda x:x.name.casefold()):
            if p.name.startswith(".") or re.match(r"(?i)^(save|savedata|userdata)(?:[0-9._-]|$)",p.name):continue
            if p==game:continue
            if p.is_dir():
                if folder==root and p.name.casefold() not in ASSET_DIRS:continue
                if is_link(p):fail("COPIA_ENLACE")
                visit(p)
            elif p.suffix.casefold() in ASSET_SUFFIXES:
                if is_link(p) or not p.is_file():fail("COPIA_ENLACE")
                files.append(p)
    visit(root)
    names={p.name.casefold() for p in files if p.parent==root}
    if not {"script.pac","config.pac","visual.pac","bgm.pac","se.pac"}<=names:fail("RECURSOS_FALTANTES")
    return files
def prepare_clone(game,side,files):
    root=game.parent;clone=side/"game"
    specs={str(p.relative_to(root)):digest(p) for p in files}
    if clone.exists():
        if is_link(clone) or not clone.is_dir():fail("COPIA_RUTA")
        r=clone/RECEIPT
        if is_link(r) or not r.is_file():fail("COPIA_NO_PROPIA")
        receipt=json.loads(r.read_text("utf8"))
        if receipt.get("schema")!="ia-nexas-copy-v1" or receipt.get("sources")!=specs:fail("COPIA_CAMBIADA")
        for rel,expected in specs.items():
            if rel.casefold()=="script.pac":expected=receipt.get("patch")
            p=clone/rel
            if digest(p)!=expected:fail("COPIA_CAMBIADA")
        return clone,receipt
    stage=Path(tempfile.mkdtemp(prefix=".nexas-copy-",dir=side))
    try:
        for p in files:
            rel=p.relative_to(root)
            target=stage/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
            if digest(target)!=specs[str(rel)]:fail("COPIA_INTEGRIDAD")
        receipt={"schema":"ia-nexas-copy-v1","sources":specs,"patch":next(v for k,v in specs.items() if k.casefold()=="script.pac"),"limit":0}
        (stage/RECEIPT).write_text(json.dumps(receipt),encoding="utf8")
        if clone.exists():fail("COPIA_EXISTE")
        stage.rename(clone)
        return clone,receipt
    finally:
        if stage.exists():shutil.rmtree(stage)
def run(game,side,engine,provider,limit=350):
    if is_link(side) or is_link(engine):fail("RUTA")
    inputs=types.SimpleNamespace(exe=game,script=game.parent/"Script.pac",config=game.parent/"Config.pac")
    entries,report=verified_inputs(inputs);stats,catalog=scan(entries);report.update(stats)
    files=inventory(game)
    clone,receipt=prepare_clone(game,side,files)
    diagnostic=side/"diagnostic.json"
    if limit>0:limit=min(stats["unique_segments"],max(limit,int(receipt.get("limit",0))+limit))
    write_json(diagnostic,{"schema":"ia-nexas-session-v1","code":"IA_NEXAS_PREPARANDO","limit":limit})
    Model,quality=provider
    model_files=[engine/"models"/"opus_en_es"/n for n in ("model.bin","config.json","source.spm","target.spm")]
    fp=sha((PROFILE+"|"+"|".join(digest(p) for p in model_files)).encode())
    model=Model(engine,pilot_threads=2)
    memory=Memory(side/"translation-memory-nexas-v1.sqlite3",fp)
    try:
        result,counts=translate_catalog(entries,catalog,model,memory,quality,limit,
            lambda n,total:write_json(diagnostic,{"schema":"ia-nexas-session-v1","code":"IA_NEXAS_TRADUCIENDO","completed":n,"pending_total":total,"limit":limit}))
    finally:memory.close()
    if not counts["translated_slots"]:fail("SIN_TRADUCCION")
    # Only the owned, previously verified private copy is ever replaced.
    target=clone/"Script.pac"
    if digest(target)!=receipt["patch"]:fail("COPIA_CAMBIADA")
    fd,tmp=tempfile.mkstemp(prefix=".nexas-patch-",dir=clone)
    try:
        with os.fdopen(fd,"wb") as f:f.write(result);f.flush();os.fsync(f.fileno())
        os.replace(tmp,target)
        receipt.update(patch=sha(result),limit=limit or stats["unique_segments"])
        write_json(clone/RECEIPT,receipt)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    report.update(counts);report.update(schema="ia-nexas-session-v1",code="IA_NEXAS_COPIA_PREPARADA",output_sha256=receipt["patch"],limit=receipt["limit"])
    write_json(diagnostic,report)
    child=clone/game.name
    if digest(child)!=EXE_SHA:fail("COPIA_EXE")
    p=subprocess.Popen([str(child)],cwd=clone)
    p.wait()
    return p.returncode
def selftest(engine,provider):
    model,quality=provider
    instance=model(engine,pilot_threads=2)
    lines=["The weather is pleasant today.","We will meet again tomorrow."]
    out=instance.translate_many("en",lines)
    if len(out)!=len(lines) or not any(display(t) and not quality("en",s,t) for s,t in zip(lines,out)):fail("OPUS_REAL")
    return {"schema":"ia-nexas-session-v1","code":"IA_NEXAS_OPUS_REAL_VERIFICADO"}
def cli(argv,provider):
    p=argparse.ArgumentParser()
    p.add_argument("--game",type=Path)
    p.add_argument("--side",type=Path)
    p.add_argument("--selftest-engine",type=Path)
    p.add_argument("--diagnostic-file",type=Path)
    p.add_argument("--limit",type=int,default=350)
    a=p.parse_args(argv)
    diagnostic=a.diagnostic_file or (a.side/"diagnostic.json" if a.side else None)
    try:
        if a.selftest_engine:
            if not diagnostic:fail("DIAGNOSTICO_RUTA")
            write_json(diagnostic,selftest(a.selftest_engine,provider));return 0
        if not a.game or not a.side or a.limit<0:fail("ARGUMENTOS")
        game=a.game.absolute();side=a.side.absolute()
        if side!=game.parent/"IA Traductora"/".local"/"NeXAS":fail("RUTA")
        return run(game,side,side/"engine",provider,a.limit)
    except Exception as e:
        if diagnostic:
            try:write_json(diagnostic,{"schema":"ia-nexas-session-v1","code":str(e) if str(e).startswith("IA_NEXAS_") else "IA_NEXAS_OPERACION_FALLO"})
            except Exception:pass
        return 1
