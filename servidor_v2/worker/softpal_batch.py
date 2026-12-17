"""SoftPAL batch adapter for the existing local OPUS engine.

Input / output is an owned, game-local JSON transaction. This module never
writes script.src, TEXT.DAT, POINT.DAT or the game's save files. The Go host
verifies the pair and performs the two-file transaction only after QA.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time

SCHEMA="ia-softpal-prepare-v1"
RESULT="ia-softpal-results-v1"
MAX_INPUT=4*1024*1024
MAX_ENTRIES=100000
PRIME_ENTRIES=64

def regular(file:Path,limit:int) -> bool:
    try:
        info=file.lstat()
        return (stat.S_ISREG(info.st_mode) and
                not (getattr(info,"st_file_attributes",0)&0x400) and
                0<info.st_size<=limit)
    except OSError:
        return False

def directory(folder:Path, root:Path) -> Path:
    info=folder.lstat()
    if (not stat.S_ISDIR(info.st_mode)
        or getattr(info,"st_file_attributes",0)&0x400
        or not folder.resolve(strict=True).is_relative_to(root)):
        raise ValueError("IA_SOFTPAL_RUTA_INSEGURA")
    return folder

def atomic_json(path:Path,content:dict):
    import secrets
    temp=path.parent/(".ia-"+secrets.token_hex(12)+".tmp")
    try:
        with temp.open("x",encoding="utf8") as stream:
            json.dump(content,stream,ensure_ascii=False,separators=(",",":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp,path)
    finally:
        if temp.exists():
            temp.unlink()

def text_candidate(raw:bytes):
    try:
        original=raw.decode("cp932","strict")
    except UnicodeError:
        return None
    if len(raw)>128 or len(original)<3:
        return None
    # SoftPAL uses native CP932 glyphs for musical notes and punctuation.
    # Keep these exact delimiters and refuse speaker-name brackets or other
    # unknown control glyphs rather than corrupting the game's text.
    preserve=frozenset("♪？―（）　")
    if any(ord(ch)<32 or (ord(ch)>127 and ch not in preserve)
           for ch in original):
        return None
    if re.search(r"<(?!br>)[^>]*>",original,re.I):
        return None
    if original.count("<br>")>8:
        return None
    if not re.search("[A-Za-z]{2,}",original):
        return None
    return original

def convert_one(text,translator,cache_get,cache_put,quality):
    # Treat native format notes, punctuation and authored line breaks as
    # immutable separators. Only the linguistic spans are sent to OPUS.
    chunks=re.split(r"(<br>|♪|？|―|（|）|　)",text)
    immutable=frozenset(("<br>","♪","？","―","（","）","　"))
    converted=[]
    changed=False
    for part in chunks:
        if part in immutable:
            converted.append(part)
            continue
        core=part.strip()
        if not core or not re.search(r"[A-Za-z]{2,}",core):
            converted.append(part)
            continue
        # Preserve authored padding adjacent to <br> exactly. The OPUS model
        # receives clean linguistic text; no line-layout instructions.
        if re.fullmatch(r"[A-Za-z_]+[0-9]*",core):
            converted.append(part)
            continue
        if "%" in core or "{" in core or "}" in core or "\\" in core:
            converted.append(part)
            continue
        prefix=part[:len(part)-len(part.lstrip())]
        suffix=part[len(part.rstrip()):]
        key=hashlib.sha256(("en\\0"+core).encode()).hexdigest()
        output=cache_get(key,"en",core)
        if output is None:
            try:
                output=translator("en",core)
                if not isinstance(output,str) or quality("en",core,output):
                    raise ValueError("IA_SOFTPAL_CALIDAD")
                cache_put(key,"en",core,output)
            except (RuntimeError,ValueError,UnicodeError):
                output=None
        if output is None:
            converted.append(part)
        else:
            clean=output.strip()
            converted.append(prefix+clean+suffix)
            changed=changed or clean!=core
    result="".join(converted)
    for marker in immutable:
        if result.count(marker)!=text.count(marker):
            return None
    if not changed:
        return None
    return result


def progress_record(scanned,total,translated,phase):
    """Use observed work only; unfinished entries are PENDING, not skipped."""
    if not (0<=translated<=scanned<=total<=MAX_ENTRIES):
        raise ValueError("IA_SOFTPAL_PROGRESO_INVALIDO")
    return {
        "schema":"ia-softpal-progress-v1",
        "phase":phase,
        "scanned":scanned,
        "total":total,
        "translated":translated,
        "skipped":scanned-translated,
        "pending":total-scanned,
    }


class WorkerLock:
    """One preparation worker per game; OS-owned byte lock, not stale JSON."""
    def __init__(self,batch):
        import sys
        self.batch=batch
        self.file=batch/"worker.lock"
        if self.file.is_symlink() or (self.file.exists() and not self.file.is_file()):
            raise ValueError("IA_SOFTPAL_LOCK_AJENO")
        self.handle=self.file.open("a+b")
        self.handle.seek(0)
        if self.handle.read(1)!=b"1":
            self.handle.seek(0);self.handle.write(b"1");self.handle.flush()
        self.handle.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(self.handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            self.handle.close()
            raise ValueError("IA_SOFTPAL_PREPARACION_EN_CURSO") from None
        self.pidfile=batch/"worker.pid"
        atomic_json(self.pidfile,{"schema":"ia-softpal-worker-v1","pid":os.getpid()})
    def close(self):
        try:
            if self.pidfile.exists() and not self.pidfile.is_symlink():
                item=json.loads(self.pidfile.read_text("utf8"))
                if item.get("schema")=="ia-softpal-worker-v1" and item.get("pid")==os.getpid():
                    self.pidfile.unlink()
        except (OSError,ValueError):pass
        if os.name=="nt":
            import msvcrt
            try:self.handle.seek(0);msvcrt.locking(self.handle.fileno(),msvcrt.LK_UNLCK,1)
            except OSError:pass
        else:
            import fcntl
            try:fcntl.flock(self.handle.fileno(),fcntl.LOCK_UN)
            except OSError:pass
        self.handle.close()

def run_prepare(game:Path, engine:Path, neural_factory, memory_factory, quality, *,game_pid=0,mutex_name="",prime=False):
    original=Path(game).absolute()
    if original.is_symlink() or not original.is_dir():
        raise ValueError("IA_SOFTPAL_ROOT_INVALID")
    root=original.resolve(strict=True)
    side=directory(root/"IA Traductora",root)
    local=directory(side/".local",root)
    folder=directory(local/"SoftPAL",root)
    batch=directory(folder/"batch",root)
    engine=Path(engine).resolve(strict=True)
    if engine != folder/"engine":
        raise ValueError("IA_SOFTPAL_MOTOR_FUERA_JUEGO")
    directory(engine,root)
    request_file=batch/"request.json"
    if not regular(request_file,MAX_INPUT):
        raise ValueError("IA_SOFTPAL_PETICION_INVALIDA")
    raw=request_file.read_bytes()
    payload=json.loads(raw.decode("utf-8"))
    if payload.get("schema")!=SCHEMA:
        raise ValueError("IA_SOFTPAL_PETICION_INVALIDA")
    if game_pid or prime:
        # Cache-only prelaunch publication may already have installed Spanish
        # in data/*. Worker must read the immutable verified EN backup instead.
        receipt=root/".ia-softpal-install-v1"
        if not regular(receipt,64<<10):
            raise ValueError("IA_SOFTPAL_RECIBO_INVALIDO")
        installed=json.loads(receipt.read_text("utf8"))
        if installed.get("schema")!="ia-softpal-install-v1" or (
            installed.get("state") not in ("ready","installed")
        ):
            raise ValueError("IA_SOFTPAL_RECIBO_INVALIDO")
    for rel,field,limit in (("data/TEXT.DAT","text_sha256",32*1024*1024),
                            ("data/script.src","script_sha256",32*1024*1024)):
        if game_pid or prime:
            basename="TEXT.DAT.original" if rel.endswith("TEXT.DAT") else "script.src.original"
            path=folder/"backup"/basename
        else:
            path=root/rel
        if not regular(path,limit):
            raise ValueError("IA_SOFTPAL_ARCHIVO_CAMBIADO")
        if hashlib.sha256(path.read_bytes()).hexdigest()!=payload.get(field):
            raise ValueError("IA_SOFTPAL_ARCHIVO_CAMBIADO")
    entries=payload.get("entries")
    if not isinstance(entries,list) or not (1<=len(entries)<=MAX_ENTRIES):
        raise ValueError("IA_SOFTPAL_PETICION_INVALIDA")
    guard=None
    owner=None
    if game_pid:
        if os.name!="nt" or not mutex_name.startswith("Local\\IA_SOFTPAL_GAME_"):
            raise ValueError("IA_SOFTPAL_SESION_INVALIDA")
        from softpal_finalize import GameLifetime
        guard=GameLifetime(game_pid,mutex_name)
    if game_pid or prime:
        try:owner=WorkerLock(batch)
        except Exception:
            if guard is not None:guard.close()
            raise
    try:
        neural=neural_factory(engine)
        memory=memory_factory(root,namespace="SoftPAL")
        results=[]
        translated=0
        skipped=0
        scanned_count=0
        try:
            for n,item in enumerate(entries,1):
                if prime and n>PRIME_ENTRIES:break
                # Session-owned OPUS must stop when its exact game process
                # exits, rather than translating thousands of unused lines
                # and keeping the folder locked after the user leaves.
                if guard is not None and not guard.is_alive():
                    break
                if not isinstance(item,dict) or item.get("index")!=n-1:
                    raise ValueError("IA_SOFTPAL_INDICE_INVALIDO")
                source=item.get("raw_b64")
                if not isinstance(source,str) or len(source)>4096:
                    raise ValueError("IA_SOFTPAL_TEXTO_INVALIDO")
                try:
                    decoded=base64.b64decode(source,validate=True)
                except (ValueError,base64.binascii.Error):
                    raise ValueError("IA_SOFTPAL_TEXTO_INVALIDO") from None
                original_text=text_candidate(decoded)
                if original_text is not None:
                    proposed=convert_one(original_text,neural.translate,memory.get,memory.put,quality)
                    if proposed is not None:
                        results.append({"index":n-1,"translated":proposed})
                        translated+=1
                    else:skipped+=1
                else:skipped+=1
                scanned_count=n
                if n%32==0 or n==len(entries):
                    atomic_json(batch/"progress.json",
                                progress_record(n,len(entries),translated,"translating"))
        finally:
            memory.close()
        if prime or guard is not None:
            # Normal in-game mode only learns/translates into the already
            # durable SQLite cache. It NEVER replaces the game's resources
            # after the session. Next start applies the cache first.
            atomic_json(batch/"progress.json",
                        progress_record(scanned_count,len(entries),translated,"primed" if prime else "session-ended"))
            return translated
        if translated==0:
            raise ValueError("IA_SOFTPAL_SIN_TRADUCCIONES_VALIDAS")
        atomic_json(batch/"results.json",{
            "schema":RESULT,
            "request_sha256":hashlib.sha256(raw).hexdigest(),
            "text_sha256":payload["text_sha256"],
            "script_sha256":payload["script_sha256"],
            "translations":results,
            "translated":translated,"skipped":skipped
        })
        return translated
    finally:
        if owner is not None:owner.close()
        if guard is not None:guard.close()


def live_translate(raw, translate, memory, quality):
    """Translate the visible dialogue, not a serialized VM instruction.
    The renderer is external and accepts Unicode; native byte limits do not apply.
    """
    decoded = raw.decode("cp932", "strict")
    def normalize(value):
        value=re.sub(r"(?i)<br\s*/?>", " ", value)
        value=re.sub(r"[\x00-\x1f]", " ", value)
        return re.sub(r"\s+", " ", value).strip()
    original=normalize(decoded)
    if not original or len(original)>512:
        return None
    def keys_for(text):
        return [hashlib.sha256((marker+text).encode("utf8")).hexdigest()
                for marker in ("en\\0","en\0")]
    def cached(text):
        for key in keys_for(text):
            output=memory.get(key,"en",text)
            if output and output.strip()!=text and not quality("en",text,output):
                return output.strip()
        return None
    keys=keys_for(original)
    # Reuse earlier native/cache rows, including complete authored fragments;
    # do not display a half-translated line when any fragment is missing.
    for variant in dict.fromkeys((original,decoded.strip())):
        hit=cached(variant)
        if hit:
            return normalize(hit)
    fragments=[normalize(part) for part in re.split(r"(?i)<br\s*/?>|[\r\n]+",decoded)]
    fragments=[part for part in fragments if part]
    if len(fragments)>1:
        hits=[cached(part) for part in fragments]
        if all(hits):
            output=" ".join(hits)
            if not quality("en",original,output):
                memory.put(keys[0],"en",original,output)
                return output
    output = translate("en",original)
    if not isinstance(output,str) or not output.strip() or len(output)>2048 or quality("en",original,output):
        return None
    output=output.strip()
    if output==original:
        # Names, exclamations and untranslated model outputs stay native.
        return None
    memory.put(keys[0],"en",original,output)
    return output


def run_live(game, engine, neural_factory, memory_factory, quality, *,game_pid, mutex_name):
    root=Path(game).resolve(strict=True)
    side=directory(root/"IA Traductora",root)
    local=directory(side/".local",root)
    folder=directory(local/"SoftPAL",root)
    batch=directory(folder/"batch",root)
    if Path(engine).resolve(strict=True)!=directory(folder/"engine",root):
        raise ValueError("IA_SOFTPAL_MOTOR_FUERA_JUEGO")
    from softpal_finalize import GameLifetime
    guard=GameLifetime(game_pid,mutex_name)
    owner=None
    memory=None
    try:
        owner=WorkerLock(batch)
        memory=memory_factory(root,namespace="SoftPAL")
        neural=None
        def translate(lang,text):
            nonlocal neural
            if neural is None:
                neural=neural_factory(engine)
            return neural.translate(lang,text)
        last=""
        while guard.is_alive():
            path=batch/"live.request.json"
            if regular(path,8192):
                try:
                    req=json.loads(path.read_text("utf8"))
                    ident=req["id"]
                    raw=base64.b64decode(req["raw_b64"],validate=True)
                    if (req.get("schema")!="ia-softpal-live-request-v1" or
                        not 0<len(raw)<=512 or hashlib.sha256(raw).hexdigest()!=ident):
                        raise ValueError("IA_SOFTPAL_LIVE_PETICION_INVALIDA")
                except (OSError,ValueError,KeyError,TypeError):
                    time.sleep(.12)
                    continue
                if ident!=last:
                    last=ident
                    try:
                        output=live_translate(raw,translate,memory,quality)
                        status="translated" if output else "unchanged"
                    except (RuntimeError,ValueError,UnicodeError):
                        output=None
                        status="failed"
                    if guard.is_alive():
                        atomic_json(batch/"live.result.json",{
                            "schema":"ia-softpal-live-result-v1","id":ident,
                            "status":status,"text":output or ""})
            time.sleep(.12)
    finally:
        if memory is not None:memory.close()
        if owner is not None:owner.close()
        guard.close()
