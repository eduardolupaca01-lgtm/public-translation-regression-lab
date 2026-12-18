"""Motor 12: local OPUS preparation and reversible native KIF overlay.
No game process hook, remote service or archive replacement. Publish only while closed.
"""
from __future__ import annotations
from collections import Counter
import contextlib
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import sys
import time
import unicodedata

from catsystem2_format import Kif, Scene, PATCH, bad, build_kif, catalog, digest, regular

SIDE=Path("IA Traductora")/".local"/"CatSystem2"
INSTALL=".ia-catsystem2-install-v1"
PROFILE="kif-overlay-v1"
CONTROL=re.compile(rb"(\\fn|\\fs|\\n|\\r)")
SCENE_SHA="8d3789ef96093f8d4bc12e6af75fa44fa80d7e5c251b433932908c3944661b7c"
GAME_SHA="c638df3e1b0f27ed726e77f5c094e92d8bd54ae366b3814383a86466b2ba46dd"

def safe_directory(root,path):
    root=root.resolve(strict=True)
    p=root
    for part in path.parts:
        if part in ("",".","..") or (p/part).is_symlink():bad("RUTA_INVALIDA")
        p=p/part
        if not p.is_dir() or not p.resolve(strict=True).is_relative_to(root):bad("RUTA_INVALIDA")
    return p

def load_json(path,limit=65536):
    data=regular(path).read_bytes()
    if len(data)>limit:bad("RECIBO_INVALIDO")
    return json.loads(data)

def atomic(path,data):
    if path.is_symlink():bad("RUTA_INVALIDA")
    fd,name=tempfile.mkstemp(prefix=path.name+".",suffix=".tmp",dir=path.parent)
    tmp=Path(name)
    try:
        with os.fdopen(fd,"wb") as f:f.write(data);f.flush();os.fsync(f.fileno())
        for delay in (0,.025,.075,.15,.25):
            if delay:time.sleep(delay)
            try:os.replace(tmp,path);break
            except PermissionError:
                if delay==.25:raise
    finally:
        if tmp.exists():tmp.unlink()

def save_json(path,payload):
    atomic(path,json.dumps(payload,ensure_ascii=True,separators=(",",":"),sort_keys=True).encode("ascii"))

def hash_file(path):
    h=hashlib.sha256()
    with regular(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1<<20),b""):h.update(chunk)
    return h.hexdigest()

def installed(root, engine):
    side=safe_directory(root,SIDE)
    rc=load_json(root/INSTALL)
    if rc.get("schema")!="ia-catsystem2-install-v1" or rc.get("profile") not in (PROFILE,LIVE_PROFILE,"kif-scene-v2","kif-scene-v3"):bad("RECIBO_INVALIDO")
    name=rc.get("game_exe")
    if not isinstance(name,str) or Path(name).name!=name or not name.lower().endswith(".exe"):bad("RECIBO_INVALIDO")
    exe=root/name
    if hash_file(exe)!=rc.get("game_sha256") or rc["game_sha256"]!=GAME_SHA:bad("PERFIL_NO_VERIFICADO")
    if engine.resolve()!=safe_directory(root,SIDE/"engine").resolve():bad("WORKER_NO_VERIFICADO")
    return side,exe

def safe_message_details(raw):
    # Native controls stay out of OPUS. Do not guess at other engine syntax.
    parts=CONTROL.split(raw)
    result=[]
    typography=str.maketrans({"’":"'","‘":"'","“":'"',"”":'"',"…":"...","—":"-","–":"-","　":" "," ":" "})
    for i,part in enumerate(parts):
        if i%2:result.append((True,part));continue
        if re.search(rb"[\\\x00-\x1f<>$%#]",part):return None,"control"
        if not part:result.append((True,part));continue
        try:
            text=part.decode("ascii");lang="en"
        except UnicodeDecodeError:
            try:text=part.decode("cp932")
            except UnicodeDecodeError:
                # Western punctuation bytes are occasionally present in
                # English records. Only fall back for these exact bytes.
                if any(b>=128 and b not in (0x85,0x91,0x92,0x93,0x94,0x96,0x97,0xa0) for b in part):
                    return None,"encoding"
                try:text=part.decode("cp1252")
                except UnicodeDecodeError:return None,"encoding"
            if re.search(r"[\u3040-\u30ff\u3400-\u9fff]",text):lang="ja"
            else:
                # Accept English containing known typographic punctuation
                # (previously rejected as non-ASCII and not Japanese).
                text=unicodedata.normalize("NFKC",text).translate(typography)
                if any(ord(c)>126 or ord(c)<32 for c in text):return None,"encoding"
                lang="en"
        core=text.strip()
        if lang=="en" and not re.search(r"[A-Za-z]{2}",core):
            result.append((True,part));continue
        if lang=="ja" and not re.search(r"[\u3040-\u30ff\u3400-\u9fff]",core):
            result.append((True,part));continue
        if not 1<=len(core)<=420:return None,"length"
        before=part[:len(part)-len(part.lstrip(b" "))]
        after=part[len(part.rstrip(b" ")):]
        result.append((False,(lang,core,before,after)))
    return (result,"") if any(not flag for flag,_ in result) else (None,"nontext")

def safe_message(raw):
    return safe_message_details(raw)[0]

def render_text(text):
    # This English build's scene text uses ASCII/CP932. Do not insert
    # unsupported single-byte Western accents or alter the engine codepage.
    text=text.translate(str.maketrans({"¿":"","¡":"","…":"...","’":"'","‘":"'","“":'"',"”":'"',"—":"-","–":"-"," ":" "}))
    text="".join(c for c in unicodedata.normalize("NFKD",text) if not unicodedata.combining(c))
    try:raw=text.encode("ascii")
    except UnicodeEncodeError:return None
    if not raw or len(raw)>512 or re.search(rb"[\x00-\x1f\\<>$%#]",raw):return None
    return raw

def key(lang,text):
    return digest(("catsystem2-message-v1\0"+lang+"\0"+text).encode("utf8"))

def assemble_message(parts,memory,quality):
    out=[]
    for literal,value in parts:
        if literal:out.append(value);continue
        lang,text,before,after=value
        translated=memory.get(key(lang,text),lang,text)
        if not translated or quality(lang,text,translated):return None
        raw=render_text(translated)
        if raw is None:return None
        out.extend((before,raw,after))
    return b"".join(out)

def closed(exe):
    if os.name!="nt":return
    # Conservative by basename: a second running copy also blocks publication.
    result=subprocess.run(["tasklist.exe","/FI","IMAGENAME eq "+exe.name,"/FO","CSV","/NH"],
                          capture_output=True,timeout=12,creationflags=0x08000000)
    if result.returncode!=0:bad("PROCESOS_NO_VERIFICADOS")
    rows=list(csv.reader(result.stdout.decode("mbcs",errors="replace").splitlines()))
    if any(row and row[0].casefold()==exe.name.casefold() for row in rows):bad("JUEGO_ABIERTO")

@contextlib.contextmanager
def locked(side):
    p=side/"session.lock"
    if p.is_symlink():bad("RUTA_INVALIDA")
    with p.open("a+b") as f:
        if os.name=="nt":
            import msvcrt
            f.seek(0);f.write(b"\0");f.flush();f.seek(0)
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:bad("SESION_ACTIVA")
            try:yield
            finally:
                f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:yield

def patch_state(root,side):
    path=side/"patch.json"
    marker=next((p for p in root.iterdir() if p.name.casefold()==PATCH),None)
    if marker is not None and marker.name!=PATCH:bad("PARCHE_AJENO")
    status=load_json(path) if path.exists() else {"schema":"ia-catsystem2-patch-v1","sha256":"","previous":"","state":"ready"}
    if status.get("schema")!="ia-catsystem2-patch-v1":bad("RECIBO_PARCHE_INVALIDO")
    current=hash_file(marker) if marker else ""
    if current not in {status.get("sha256",""),status.get("previous","")}:
        bad("PARCHE_AJENO")
    # Reconcile an interrupted transaction, using only known hashes.
    return status,current

def publish(root,side,scenes,report,exe):
    closed(exe)
    state,current=patch_state(root,side)
    if not scenes:
        if current:bad("PARCHE_EXISTENTE_SIN_CAMBIOS")
        return
    if current and current==state.get("sha256") and report["applied"]<state.get("applied",0):bad("COBERTURA_REGRESIVA")
    blob=build_kif(scenes)
    new=digest(blob)
    # Read-back: all unchanged command/name/control bytes verified by Scene.rebuild;
    # native KIF offsets and every entry checked before exposing it to the game.
    fd,name=tempfile.mkstemp(prefix="overlay.",suffix=".verify",dir=side)
    candidate=Path(name)
    try:
        with os.fdopen(fd,"wb") as f:f.write(blob);f.flush();os.fsync(f.fileno())
        reader=Kif(candidate)
        if len(reader.scenes)!=len(scenes):bad("PARCHE_RELECTURA")
        for name,data in scenes.items():
            if reader.read(name.lower())!=data:bad("PARCHE_RELECTURA")
        if hash_file(candidate)!=new:bad("PARCHE_RELECTURA")
        closed(exe)
        # Do not overwrite a third-party patch, and recheck ownership before publication.
        _,actual=patch_state(root,side)
        if actual!=current:bad("PARCHE_CAMBIO_CONCURRENTE")
        state={"schema":"ia-catsystem2-patch-v1","state":"publishing","sha256":new,"previous":current,
               "applied":report["applied"],"scenes":report["patched_scenes"]}
        save_json(side/"patch.json",state)
        if not current and (root/PATCH).exists():bad("PARCHE_AJENO")
        if current:os.replace(candidate,root/PATCH)
        elif os.name=="nt":os.rename(candidate,root/PATCH)
        else:os.link(candidate,root/PATCH);candidate.unlink()
        state["state"]="installed";state["previous"]=""
        save_json(side/"patch.json",state)
    finally:
        if candidate.exists():candidate.unlink()

def restore(root,side,exe):
    closed(exe)
    _,current=patch_state(root,side)
    if current:(root/PATCH).unlink()
    save_json(side/"patch.json",{"schema":"ia-catsystem2-patch-v1","state":"ready","sha256":"","previous":""})
    save_json(side/"status.json",{"schema":"ia-catsystem2-status-v1","state":"restored","applied":0,"profile":PROFILE})

def prepare(root,side,exe,engine,model_factory,memory_factory,quality,*,budget=0,cache_only=False):
    closed(exe)
    effective,order,archives=catalog(root,exe)
    fingerprint=hashlib.sha256()
    for name in sorted(effective):
        fingerprint.update(name+b"\0"+hashlib.sha256(effective[name].read(name)).digest())
    if fingerprint.hexdigest()!=SCENE_SHA:bad("ESCENARIOS_NO_VERIFICADOS")
    # Counts describe actual effective scenes, not duplicate older archive entries.
    report={"schema":"ia-catsystem2-status-v1","profile":PROFILE,"state":"preparing",
            "archives":len(archives),"scenes":len(order),"scanned_scenes":0,
            "dialogues":0,"eligible":0,"unsupported":0,"applied":0,"patched_scenes":0,
            "new_segments":0,"rejected_segments":0,"pending":0,"elapsed_ms":0}
    started=time.monotonic()
    def checkpoint(state):
        report["state"]=state;report["elapsed_ms"]=round((time.monotonic()-started)*1000)
        save_json(side/"status.json",report)
    checkpoint("preparing")
    memory=memory_factory(root,namespace="CatSystem2")
    model=None; attempted=set();patches={};paused=False
    pause_file=side/"pause.request"
    def pause_requested():
        if not pause_file.exists():return False
        if pause_file.is_symlink() or regular(pause_file).read_bytes()!=b"IA_CATSYSTEM2_PAUSE_V1":bad("PAUSA_INVALIDA")
        return True
    try:
        for name in order:
            original=effective[name].read(name)
            scene=Scene(original); candidates={};needed={"en":[],"ja":[]}
            for i,line in enumerate(scene.lines):
                if line[:2]!=b"\x01\x20":continue
                report["dialogues"]+=1
                parts=safe_message(line[2:-1])
                if parts is None:report["unsupported"]+=1;continue
                report["eligible"]+=1;candidates[i]=parts
                for literal,value in parts:
                    if literal:continue
                    lang,text,_,_=value;k=key(lang,text)
                    if k in attempted or memory.get(k,lang,text):continue
                    attempted.add(k);needed[lang].append((k,text))
            if not cache_only:
                for lang,items in needed.items():
                    for i in range(0,len(items),6):
                        if pause_requested():paused=True
                        if paused or (budget and time.monotonic()-started>=budget):break
                        if model is None:model=model_factory(engine)
                        batch=items[i:i+6]
                        outputs=model.translate_many(lang,[text for _,text in batch])
                        if len(outputs)!=len(batch):bad("OPUS_RESPUESTA")
                        for (k,text),out in zip(batch,outputs):
                            if out and not quality(lang,text,out) and render_text(out) and memory.put(k,lang,text,out):
                                report["new_segments"]+=1
                            else:report["rejected_segments"]+=1
                        if report["new_segments"]%30<6:checkpoint("preparing")
            replacements={}
            for i,parts in candidates.items():
                out=assemble_message(parts,memory,quality)
                if out is None:report["pending"]+=1
                elif out!=scene.lines[i][2:-1]:replacements[i]=out
            if replacements:
                patches[name]=scene.rebuild(replacements)
                report["applied"]+=len(replacements);report["patched_scenes"]+=1
            report["scanned_scenes"]+=1
            if report["scanned_scenes"]%8==0:checkpoint("pausing" if paused else "preparing")
        publish(root,side,patches,report,exe)
        if pause_requested():paused=True
        if paused:pause_file.unlink()
        checkpoint("paused" if paused else "ready" if patches else "no-translations")
        return report
    finally:memory.close()

def run(root,engine,action,model_factory,memory_factory,quality,session=None):
    root=root.resolve(strict=True);side,exe=installed(root,engine)
    with locked(side):
        if action=="auto":
            from catsystem2_auto import auto_session
            auto_session(root,side,exe,engine,session,model_factory,memory_factory,quality);return
        if action=="live":
            live_session(root,side,exe,engine,session,model_factory,memory_factory,quality);return
        if action=="restore":restore(root,side,exe);return
        if action=="prepare":
            prepare(root,side,exe,engine,model_factory,memory_factory,quality);return
        if action not in {"launch","launch-fast"}:bad("ACCION_INVALIDA")
        state,current=patch_state(root,side)
        if action=="launch":
            report=prepare(root,side,exe,engine,model_factory,memory_factory,quality)
        elif not current:
            report=prepare(root,side,exe,engine,model_factory,memory_factory,quality,budget=75)
        else:
            # Cache can be reused without rerunning OPUS before gameplay.
            report=prepare(root,side,exe,engine,model_factory,memory_factory,quality,cache_only=True)
        if report["state"]=="paused":return
        state,current=patch_state(root,side);closed(exe)
        if not current:bad("SIN_TRADUCCIONES_VALIDAS")
        start=time.monotonic()
        if os.name=="nt" and getattr(sys,"frozen",False):
            # PyInstaller changes DLL search directories; the original engine
            # must start with its own normal system/game library search path.
            import ctypes
            setdir=ctypes.windll.kernel32.SetDllDirectoryW
            setdir(None)
            try:game=subprocess.Popen([str(exe)],cwd=root)
            finally:setdir(str(getattr(sys,"_MEIPASS","")) or None)
        else:game=subprocess.Popen([str(exe)],cwd=root)
        session={"schema":"ia-catsystem2-session-v1","state":"running","pid":game.pid,
            "started_unix":int(time.time()),"profile":PROFILE,"patch_sha256":current,
            "applied_at_start":state.get("applied",0)}
        try:save_json(side/"session.json",session)
        except OSError:pass  # Diagnostic sharing must not abandon a running game.
        code=game.wait()
        session.update(state="exited",exit_code=f"0x{code&0xffffffff:08X}",duration_ms=round((time.monotonic()-start)*1000))
        save_json(side/"session.json",session)


def neutral_scene():
    import struct,zlib
    lines=[b"\x01\x21Guide\0",b"\x01\x20\\fnThank you for your help.\\fn\0",
           b"\x01\x30wait 10\0",b"\x01\x02\0"]
    offsets=[];cursor=0
    for line in lines:offsets.append(cursor);cursor+=len(line)
    block=struct.pack("<II",len(lines),0)
    body=struct.pack("<IIII",len(block)+4*len(lines)+cursor,1,len(block),len(block)+4*len(lines))+block+struct.pack("<"+"I"*len(lines),*offsets)+b"".join(lines)
    payload=zlib.compress(body)
    return b"CatScene"+struct.pack("<II",len(payload),len(body))+payload

def selftest(engine,model_factory,quality):
    original=Scene(neutral_scene())
    parts=safe_message(original.lines[1][2:-1])
    lang,text,_,_=next(v for literal,v in parts if not literal)
    output=model_factory(engine).translate_many(lang,[text])[0]
    if not output or quality(lang,text,output) or not re.search(r"gracias|agradezco|ayuda",output,re.I):bad("OPUS_PRUEBA_FALLO")
    class Memory:
        def get(self,k,l,t):return output if l==lang and t==text else None
    rebuilt=original.rebuild({1:assemble_message(parts,Memory(),quality)})
    check=Scene(rebuilt)
    if check.lines[0]!=original.lines[0] or check.lines[2:]!=original.lines[2:] or check.inputs!=original.inputs:bad("CST_PRUEBA_FALLO")
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"neutral.int";p.write_bytes(build_kif({b"neutral.cst":rebuilt}))
        if Kif(p).read(b"neutral.cst")!=rebuilt:bad("KIF_PRUEBA_FALLO")

# Live mode is separate from the legacy KIF publisher. Only exact dialogue
# records from the verified effective scenario catalogue are eligible.
LIVE_PROFILE="native-string-v1"
def live_catalog(root,exe):
    effective,order,_=catalog(root,exe)
    fingerprint=hashlib.sha256()
    originals={}
    scenes={}
    unsupported=set()
    for name in sorted(effective):
        data=effective[name].read(name)
        fingerprint.update(name+b"\0"+hashlib.sha256(data).digest())
    if fingerprint.hexdigest()!=SCENE_SHA:bad("ESCENARIOS_NO_VERIFICADOS")
    for name in order:
        messages=[]
        for line in Scene(effective[name].read(name)).lines:
            if line[:2]!=b"\x01\x20":continue
            raw=line[2:-1]
            if not 1<=len(raw)<=4095:continue
            parts=safe_message(raw)
            ident=digest(raw)
            if parts is None:unsupported.add(ident);continue
            originals[ident]=(raw,parts)
            messages.append(ident)
        for i,ident in enumerate(messages):
            scenes.setdefault(ident,tuple(messages[i+1:i+7]))
    return originals,scenes,unsupported-set(originals)

def live_result(raw,parts,memory,model,quality):
    needed={"en":{},"ja":{}}
    for literal,v in parts:
        if literal:continue
        lang,text,_,_=v;k=key(lang,text)
        cached=memory.get(k,lang,text)
        if not cached or quality(lang,text,cached) or not render_text(cached):
            needed[lang][k]=text
    for lang,items in needed.items():
        pairs=list(items.items())
        for start in range(0,len(pairs),4):
            batch=pairs[start:start+4]
            outs=model().translate_many(lang,[text for _,text in batch])
            if len(outs)!=len(batch):return None,"model-response"
            for (k,text),out in zip(batch,outs):
                if out and not quality(lang,text,out) and render_text(out):
                    memory.put(k,lang,text,out)
    translated=assemble_message(parts,memory,quality)
    if not translated or translated==raw:return None,"unchanged"
    # The original allocated string's capacity is not known beyond its
    # first terminator. Never expand, truncate or partly translate a record.
    if len(translated)>len(raw):return None,"native-capacity"
    if CONTROL.findall(translated)!=CONTROL.findall(raw):return None,"native-controls"
    return translated,""

@contextlib.contextmanager
def live_owner(ipc):
    # PyInstaller's bootloader may be the immediate parent. Use the owning
    # launcher PID and a process handle rather than testing a recycled PID.
    owner=load_json(ipc/"owner.json",4096)
    pid=owner.get("pid")
    if owner.get("schema")!="ia-catsystem2-live-owner-v1" or type(pid) is not int or not 1<=pid<=0xffffffff:bad("SESION_INVALIDA")
    if os.name!="nt":yield;return
    import ctypes
    import threading
    from ctypes import wintypes
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.OpenProcess.argtypes=(wintypes.DWORD,wintypes.BOOL,wintypes.DWORD)
    kernel.OpenProcess.restype=wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes=(wintypes.HANDLE,wintypes.DWORD)
    kernel.WaitForSingleObject.restype=wintypes.DWORD
    kernel.CloseHandle.argtypes=(wintypes.HANDLE,)
    handle=kernel.OpenProcess(0x00100000,False,pid)
    if not handle:bad("SESION_INVALIDA")
    stop=threading.Event()
    def watch():
        while not stop.wait(.5):
            if kernel.WaitForSingleObject(handle,0)!=0x102:
                # SQLite commits atomically. A dead launcher must not leave
                # model inference or the exclusive session lock orphaned.
                os._exit(0)
    watcher=threading.Thread(target=watch,daemon=True);watcher.start()
    try:yield
    finally:stop.set();watcher.join();kernel.CloseHandle(handle)

def live_session(root,side,exe,engine,session,model_factory,memory_factory,quality):
    if not re.fullmatch(r"live-[0-9a-f]{32}",session or ""):bad("SESION_INVALIDA")
    ipc=safe_directory(root,SIDE/ session)
    with live_owner(ipc):
        return live_loop(root,side,exe,engine,ipc,model_factory,memory_factory,quality)

def live_loop(root,side,exe,engine,ipc,model_factory,memory_factory,quality):
    closed(exe)
    # Migrate only our own old KIF patch. A foreign patch blocks the migration.
    restore(root,side,exe)
    originals,neighbors,unsupported=live_catalog(root,exe)
    memory=memory_factory(root,namespace="CatSystem2")
    model=None
    def get_model():
        nonlocal model
        if model is None:model=model_factory(engine)
        return model
    atomic(ipc/"catalog.sha256",("\n".join(originals)+"\n").encode("ascii"))
    atomic(ipc/"unsupported.sha256",("\n".join(sorted(unsupported))+"\n").encode("ascii"))
    save_json(ipc/"ready.json",{"schema":"ia-catsystem2-live-ready-v1","profile":LIVE_PROFILE,"eligible":len(originals),"unsupported":len(unsupported)})
    pending=list(originals)[:6];seen=set()
    try:
        while not (ipc/"stop").exists():
            requests=sorted(ipc.glob("request-*.json"),key=lambda p:p.stat().st_mtime_ns)
            if requests:
                for request in requests:
                    if (ipc/"stop").exists():break
                    ident=request.name[8:-5]
                    if not re.fullmatch(r"[0-9a-f]{64}",ident):continue
                    try:
                        req=load_json(request,4096)
                        if req!={"schema":"ia-catsystem2-live-request-v1","id":ident}:continue
                        entry=originals.get(ident)
                        out,why=live_result(*entry,memory,get_model,quality) if entry else (None,"not-dialogue")
                        result={"schema":"ia-catsystem2-live-result-v1","id":ident,"status":"translated" if out else "original","reason":why,"hex":out.hex() if out else ""}
                        save_json(ipc/("result-"+ident+".json"),result)
                        if entry:
                            pending=list(neighbors.get(ident,()))
                            seen.add(ident)
                    except Exception:
                        save_json(ipc/("result-"+ident+".json"),{"schema":"ia-catsystem2-live-result-v1","id":ident,"status":"original","reason":"model-error","hex":""})
                    finally:
                        request.unlink(missing_ok=True)
            elif pending:
                ident=pending.pop(0)
                if ident in seen or (ipc/("result-"+ident+".json")).exists():continue
                seen.add(ident)
                try:
                    out,why=live_result(*originals[ident],memory,get_model,quality)
                    save_json(ipc/("result-"+ident+".json"),{"schema":"ia-catsystem2-live-result-v1","id":ident,"status":"translated" if out else "original","reason":why,"hex":out.hex() if out else ""})
                except Exception:pass
            else:time.sleep(.025)
    finally:memory.close()
