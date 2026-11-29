"""R3: real packaged Servidor and OPUS in both official 4.3 Windows exports.

No fake worker or seeded translations. The R2 native contract remains intact
but the expected Spanish strings are semantic checks on actual model output,
not deterministic equality. Native Label layout is tested headless, not pixels.
"""
from contextlib import closing
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unicodedata

from godot_exported_probe import (
    BASE, BRIDGE, SIDE, MARKER, export, extract_template, fixture_script,
    replace_once, require_quiet_memory, run, sha, verify_original, wait_closed,
)

REAL_MARKER="GODOT_R3_REAL_NATIVE_CONTRACT_OK"
PATTERNS={
    "Thank you for your help.":r"\b(gracias|agradezco|agradecemos|ayuda|asistencia)\b",
    "おはようございます。":r"\b(buenos|buen|días|día|hola)\b",
    # Whole Spanish action words, including accented imperatives. Do not
    # accept the English "continue" simply because it shares a stem.
    "Continue please":r"\b(?:continuar|continúe[n]?|continúa[n]?|continuad|continuemos|seguir|sigue[n]?|siga[n]?|sigamos|proced(?:a|an|e|en|er|amos)|prosig(?:a|an|amos|ue|uen)|proseguir|adelante)\b",
    "Next scene":r"\b(escena|escenario|secuencia)\b",
}

def real_script():
    text=fixture_script()
    for expr,target,count in (
        ("en.text","Gracias por tu ayuda.",2),
        ("ja.text","Buenos días.",2),
        ("action.text","Continuar, por favor.",2),
        ("en.text","Siguiente escena",1),
    ):
        old='String(TranslationServer.translate('+expr+'))=="'+target+'"'
        if text.count(old)!=count:raise RuntimeError("R2 translation assertion changed: "+expr)
        text=text.replace(old,"has_translation("+expr+")")
    for expr,target,count in (
        ("en.text","Gracias por tu ayuda.",2),
        ("ja.text","Buenos días.",1),
        ("en.text","Siguiente escena",1),
    ):
        old='"'+target+'".length()'
        if text.count(old)!=count:raise RuntimeError("R2 native layout assertion changed: "+expr)
        text=text.replace(old,"translated("+expr+").length()")
    text=replace_once(text,"Time.get_ticks_msec()+60000","Time.get_ticks_msec()+180000")
    text=replace_once(text,'    en.text="Next scene"', '''    var observed = {en.text:translated(en.text),ja.text:translated(ja.text),action.text:translated(action.text)}
    en.text="Next scene"''')
    text=replace_once(text,'    write_receipt("'+MARKER+'")', '''    observed[en.text]=translated(en.text)
    write_receipt(JSON.stringify(observed))
    print("'''+REAL_MARKER+'''")''')
    text+='''
func translated(source: String) -> String:
    return String(TranslationServer.translate(source))

func has_translation(source: String) -> bool:
    var result=translated(source)
    return not result.strip_edges().is_empty() and result.strip_edges()!=source.strip_edges()
'''
    return text

def validate_spanish(observed):
    if not isinstance(observed,dict) or set(observed)!=set(PATTERNS):
        raise RuntimeError("Native scene did not report all four exact source keys")
    for source,pattern in PATTERNS.items():
        target=observed[source]
        # Normalize only the comparison, never the actual native output
        # or the exact strings used for SQLite and relocation checks.
        normalized=unicodedata.normalize("NFC",target) if isinstance(target,str) else ""
        if not isinstance(target,str) or normalized.strip().casefold()==unicodedata.normalize("NFC",source).strip().casefold() or not re.search(pattern,normalized,re.I):
            raise RuntimeError("Spanish semantic smoke check failed: "+repr((source,target)))
        if source=="Continue please" and re.search(r"\b(?:no|nunca|jamás|please)\b",normalized,re.I):
            raise RuntimeError("Spanish action/polarity smoke check failed: "+repr((source,target)))
        if re.search(r"[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9d]",target) or "\ufffd" in target:
            raise RuntimeError("Untranslated or corrupt native result: "+repr(target))
    return observed

def read_memory(root,identity,observed):
    require_quiet_memory(root)
    db=root/SIDE/"memory-v1.sqlite3"
    if not db.is_file():raise RuntimeError("Real persistent memory missing")
    with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True)) as conn:
        if conn.execute("PRAGMA journal_mode").fetchone()!=("delete",):
            raise RuntimeError("Closed database is not portable")
        if conn.execute("PRAGMA quick_check").fetchone()!=("ok",):
            raise RuntimeError("SQLite integrity check failed")
        rows=conn.execute("SELECT model,source,target FROM memory").fetchall()
    require_quiet_memory(root)
    if len(rows)!=len(observed) or any(model!=identity for model,_,_ in rows) or dict((s,t) for _,s,t in rows)!=observed:
        raise RuntimeError("Rendered translations do not match exact model-keyed SQLite records")
    return sha(db)

def read_stats(root,previous,cold,prepared=False):
    path=root/SIDE/"worker-stats-v1.json"
    data=json.loads(path.read_text("utf8"))
    session=data.get("session","")
    if data.get("schema")!="ia-godot-worker-stats-v1" or not re.fullmatch(r"[a-f0-9]{32}",session) or session==previous:
        raise RuntimeError("Missing current worker statistics")
    calls=({"en":2,"ja":0} if prepared else {"en":3,"ja":1}) if cold else {"en":0,"ja":0}
    hits=(2 if prepared else 0) if cold else 4
    accepted=4-hits if cold else 0
    if data.get("model_calls")!=calls or data.get("cache_hits")!=hits or data.get("accepted")!=accepted or data.get("rejected")!=0:
        raise RuntimeError("Model/cache contract failed: "+repr({k:v for k,v in data.items() if k!="session"}))
    print("GODOT_R3_WORKER", "cold" if cold else "cached", "calls",calls,"hits",data["cache_hits"],flush=True)
    return session

def launch(exe,plain,work,tag):
    receipt=work/(tag+"-receipt.txt")
    log=work/(tag+"-game.log")
    env=dict(os.environ,IA_GODOT_R2_MODE="plain" if plain else "installed",
             IA_GODOT_R2_RECEIPT=str(receipt))
    p=subprocess.run([str(exe),"--headless","--language","en","--log-file",str(log)],
                     cwd=exe.parent,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=240)
    output=p.stdout.decode("utf8","replace")
    if log.is_file():output+="\n"+log.read_text("utf8",errors="replace")
    if p.returncode or not receipt.is_file() or "SCRIPT ERROR" in output or "GODOT_PROBE_FAILURE" in output:
        raise RuntimeError(tag+": original runtime failed\n"+output[-12000:])
    raw=receipt.read_text("utf8")
    if plain:
        if raw!="GODOT_R2_ORIGINAL_OK":raise RuntimeError("Original runtime did not restore")
        return None
    wait_closed(exe.parent)
    result=validate_spanish(json.loads(raw))
    print(tag,REAL_MARKER,json.dumps(result,ensure_ascii=False),flush=True)
    return result

def expected_engine(worker,models):
    expected={"IATraductora.exe":sha(worker)}
    for lang in ("opus_en_es","opus_ja_es"):
        folder=models/lang
        if (folder/"model.bin").stat().st_size<50000000:
            raise RuntimeError("Real OPUS model is missing")
        for name in ("model.bin","source.spm","target.spm","config.json",
                     "shared_vocabulary.json","source_vocabulary.json","target_vocabulary.json","OPUS_LICENSE.txt"):
            path=folder/name
            expected["models/"+lang+"/"+name]=sha(path)
    return expected

def verify_real(servidor,worker,models,exe,work,embedded,version="4.3"):
    root=exe.parent
    tag="embedded" if embedded else "external"
    hashes={p.name:sha(p) for p in root.iterdir() if p.is_file()}
    launch(exe,True,work,tag+"-before")
    run([servidor,"--godot-install","--game",exe],timeout=240)
    verify_original(root,hashes)
    side=root/SIDE
    if (side/"memory-v1.sqlite3").exists() or (side/"worker-stats-v1.json").exists() or list(side.glob("session-*.json")):
        raise RuntimeError("Installer started worker or seeded the cache")
    owner=json.loads((side/"owner-v1.json").read_text("utf8"))
    target=owner["target"]
    expected_pack=exe.name if embedded else "Game.pck"
    if target["kind"]!=tag+"-pck" or target["launcher"]!=exe.name or target["pack"]!=expected_pack or target["launcher_sha256"]!=hashes[exe.name] or target["pack_sha256"]!=hashes[expected_pack]:
        raise RuntimeError("Installed owner does not match original export")
    bridge_file=BRIDGE if version=="4.3" else BRIDGE.with_name("bridge_modern47.gd" if version=="4.7" else "bridge_modern.gd")
    if sha(root/"ia_godot_bridge"/"bridge.gd")!=sha(bridge_file):
        raise RuntimeError("Wrong embedded production bridge")
    expected=expected_engine(worker,models)
    if owner["engine_sha256"]!=expected:
        raise RuntimeError("The installer did not use the newly frozen worker and verified real models")
    for name,digest in expected.items():
        if sha(side/"engine"/name)!=digest:raise RuntimeError("Installed worker/model bytes differ")
    model_map={k:v for k,v in expected.items() if k.startswith("models/")}
    identity=hashlib.sha256(json.dumps(model_map,sort_keys=True).encode()).hexdigest()
    observed=launch(exe,False,work,tag+"-cold")
    session=read_stats(root,None,True)
    read_memory(root,identity,observed)
    warm=launch(exe,False,work,tag+"-reopen")
    if warm!=observed:raise RuntimeError("Reopen changed exact translations")
    session=read_stats(root,session,False)
    before=read_memory(root,identity,observed)
    moved=work/("relocated real "+tag)
    require_quiet_memory(root)
    shutil.copytree(root,moved)
    if read_memory(moved,identity,observed)!=before:raise RuntimeError("Memory changed during relocation")
    moved_exe=moved/exe.name
    if launch(moved_exe,False,work,tag+"-relocated")!=observed:raise RuntimeError("Relocated cache changed")
    read_stats(moved,session,False)
    for folder,selected,label in ((root,exe,"original"),(moved,moved_exe,"moved")):
        verify_original(folder,hashes)
        prior=read_memory(folder,identity,observed)
        run([servidor,"--godot-recover","--game",selected])
        if (folder/"override.cfg").exists() or (folder/"ia_godot_bridge").exists():
            raise RuntimeError("Owned activation was not removed")
        if read_memory(folder,identity,observed)!=prior:raise RuntimeError("Restoration changed memory")
        verify_original(folder,hashes)
        launch(selected,True,work,tag+"-restored-"+label)
    print("GODOT_R3_"+tag.upper()+"_REAL_OPUS_NATIVE_F10_CACHE_RELOCATE_RESTORE_PASS",flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--servidor",type=Path,required=True)
    parser.add_argument("--worker",type=Path,required=True)
    parser.add_argument("--models",type=Path,required=True)
    parser.add_argument("--family",default="4.3")
    args=parser.parse_args()
    if sys.platform!="win32":raise RuntimeError("Windows official export acceptance requires Windows")
    editor=Path(os.environ["GODOT43"]).resolve()
    templates=Path(os.environ["GODOT43_TEMPLATES"]).resolve()
    with tempfile.TemporaryDirectory(prefix="godot-r3-real-",ignore_cleanup_errors=True) as tmp:
        work=Path(tmp)
        template=extract_template(templates,work)
        script=real_script()
        os.environ["IA_GODOT_TEST_FAMILY"]=args.family
        for embedded in (False,True):
            exe=export(editor,template,work,embedded,script=script,version=args.family)
            verify_real(args.servidor.resolve(),args.worker.resolve(),args.models.resolve(),exe,work,embedded,version=args.family)
        print("GODOT_R3_OFFICIAL_WINDOWS_EXPORTS_REAL_OPUS_PASS",flush=True)
if __name__=="__main__":
    main()
