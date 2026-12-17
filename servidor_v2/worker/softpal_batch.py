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


# Format glyphs in SoftPAL's expanded English dialogue, not source words.
# 0x81F4 is the CP932 musical-note glyph. It occurs after punctuation and
# between clauses; feeding it to OPUS can glue two independent sentences.
_LIVE_GLYPHS = str.maketrans({"？":"?", "！":"!", "―":"-", "—":"-",
    "–":"-", "（":"(", "）":")", "　":" ", "’":"'", "‘":"'", "“":'"',
    "”":'"', "…":"...", "；":";", "：":":"})
_LIVE_INTERJECTIONS = {"hehe":"Je, je", "heh":"Je", "haha":"Ja, ja",
    "hahaha":"Jajaja", "hoho":"Jo, jo", "huh":"Eh",
    "hmm":"Mmm", "hm":"Mmm", "ha":"Ja", "uh":"Eh", "um":"Mmm",
    "hey":"Oye", "wow":"Vaya", "okay":"De acuerdo", "ugh":"Uf"}
# These standalone interjections/answers are valid in both languages.
# Preservation is not a translation and is never written to SQLite.
_LIVE_ALREADY_LOCAL=frozenset(("ah","oh","eh","no","ok","mm","mmm"))
_LIVE_SHORT_FALLBACK={"wait":"Espera", "stop":"Alto", "what":"Qué", "yes":"Sí"}
_LIVE_SENTENCES=re.compile(r"(?<=[.!?;])\s+(?=[A-Za-zÁÉÍÓÚÜÑáéíóúüñ¿¡])")
# Malformed pair verified in the original English resource, between
# printable ASCII characters. Repair at the linguistic boundary only;
# the resource and temporary native original bytes remain untouched.
_LIVE_BAD_PUNCT=re.compile(rb"(?<=[ -~])\x81\x01(?=[ -~]|$)")

def live_neutral(text):
    match=re.fullmatch(r"([A-Za-z]+)[.!?]*",text)
    if not match:
        return False
    word=match[1].lower()
    # Only standalone nonlexical vocalizations or the shared negative.
    return word in _LIVE_ALREADY_LOCAL or bool(re.fullmatch(
        r"(?:a{1,6}h{1,6}|o{1,6}h{1,6}|e{1,6}h{1,6}|no{2,6}|m{2,8})",word))


def live_normalize(value):
    value = re.sub(r"(?i)<br\s*/?>", " ", value)
    value = value.translate(_LIVE_GLYPHS)
    value = re.sub(r"[・･·]{2,}", "... ", value)
    # Keep the pause without letting the note hide a sentence boundary.
    value = re.sub(r"(?<=[.!?;,:])\s*♪+\s*", " ", value)
    value = re.sub(r"\s*♪+\s*", "... ", value)
    return re.sub(r"\s+", " ", value).strip()


def live_translate(raw, translate, memory, quality, detail=None):
    """Translate every linguistic span or leave the original draw untouched."""
    if detail is None:
        detail={}
    def failure(reason):
        detail["reason"]=reason
        return None

    try:
        decoded=_LIVE_BAD_PUNCT.sub(b" - ",raw).decode("cp932","strict")
    except UnicodeError:
        return failure("source-decode")
    if re.search(r"[\x00-\x1f]",decoded) or re.search(r"[<>]",re.sub(r"(?i)<br\s*/?>","",decoded)):
        return failure("source-control")
    original=live_normalize(decoded)
    if not original or len(original)>512 or not re.search(r"[A-Za-z]",original):
        return failure("source-empty")
    # Unknown native glyphs / speaker delimiters are not model input.
    if any(ord(c)>127 for c in original):
        return failure("source-glyph")

    def invalid(text, output):
        if not isinstance(output,str) or not output.strip():
            return "empty-result"
        if re.search(r"[<>\x00-\x1f]",output):
            return "target-control"
        output=live_normalize(output)
        # Punctuation-only changes are not translations.
        letters=lambda s: re.sub(r"[^\w]+","",s.casefold())
        if letters(output)==letters(text):
            return "unchanged"
        if len(output)>2048:
            return "length"
        if "<" in output or ">" in output or re.search(r"[\x00-\x1f]",output):
            return "target-control"
        reason=quality("en",text,output)
        if reason:
            return "quality-"+str(reason).removeprefix("IA_QUALITY_").lower().replace("_","-")
        src_words=re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?",text)
        dst_words=re.findall(r"[^\W\d_]+",output,re.UNICODE)
        if len(src_words)>=6 and (len(dst_words)*2<len(src_words) or len(output)*3<len(text)):
            return "partial"
        src_lower=[w.casefold() for w in src_words]
        dst_lower=[w.casefold() for w in dst_words]
        if len(src_words)>=6 and any(
            src_lower[i:i+4]==dst_lower[j:j+4]
            and not all(word in _LIVE_ALREADY_LOCAL for word in src_lower[i:i+4])
            for i in range(len(src_lower)-3) for j in range(len(dst_lower)-3)
        ):
            return "english-residual"
        return ""

    def keys_for(text):
        return [hashlib.sha256((marker+text).encode("utf8")).hexdigest()
                for marker in ("en\\0","en\0")]
    def cached(text):
        for key in keys_for(text):
            output=memory.get(key,"en",text)
            if not invalid(text,output):
                return live_normalize(output)
        return None
    def save(text,output):
        memory.put(keys_for(text)[0],"en",text,output)
    def infer(text,save_result=True,allow_cache=True):
        if live_neutral(text):
            return text,"already-local"
        # Short, pure vocalizations are handled locally. They must not
        # cause a complete dialogue to be discarded when OPUS echoes them.
        match=re.fullmatch(r"([A-Za-z]+)([.!?]+)?",text)
        if match and match[1].lower() in _LIVE_INTERJECTIONS:
            output=_LIVE_INTERJECTIONS[match[1].lower()]+(match[2] or "")
            if not invalid(text,output):
                if save_result:
                    save(text,output)
                return output,""
        hit=cached(text) if allow_cache else None
        if hit:
            return hit,""
        def model(value):
            try:
                result=translate("en",value)
            except RuntimeError as exc:
                if str(exc)!="IA_QUALITY_ALL_CANDIDATES_REJECTED":
                    return None,"model-error"
                return None,"model-rejected"
            except (ValueError,OSError,UnicodeError):
                return None,"model-error"
            why=invalid(value,result)
            return (None,why) if why else (live_normalize(result),"")

        output,reason=model(text)
        if output is None and reason!="model-error":
            # Only standalone short exclamations on the exact whitelist.
            short=re.fullmatch(r"([A-Za-z]+)([.!?]+)",text)
            if short and short[1].lower() in _LIVE_SHORT_FALLBACK:
                candidate=_LIVE_SHORT_FALLBACK[short[1].lower()]+short[2]
                if not invalid(text,candidate):
                    output=candidate
            # Retry stuttered single words as their lexical form, then
            # restore the hesitation on the translated initial.
            stutter=re.fullmatch(r"([A-Za-z])-([A-Za-z]+)([.!?]+)",text)
            if output is None and stutter and stutter[1].lower()==stutter[2][0].lower():
                simple=stutter[2]+stutter[3]
                recovered,why=infer(simple)
                if recovered and why!="already-local":
                    marker=re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]",recovered)
                    if marker:
                        pos=marker.start()
                        candidate=recovered[:pos]+recovered[pos].upper()+"-"+recovered[pos:]
                        if not invalid(text,candidate):
                            output=candidate
        if output is None:
            return None,reason
        if save_result:
            save(text,output)
        return output,""
    def segment(text):
        output,reason=infer(text)
        if output or reason=="model-error":
            return output,reason
        # A rejected compound clause gets one bounded recovery pass. No
        # arbitrary word splitting or replacement with an English fragment.
        pieces=re.split(r"(?<=[,;:])\s+(?=[A-Za-z])",text)
        if not 2<=len(pieces)<=3 or not all(len(re.findall(r"[A-Za-z]+",p))>=2 for p in pieces):
            return None,reason
        parts=[]
        for piece in pieces:
            translated,why=infer(piece)
            if translated is None:
                return None,why
            parts.append(translated)
        combined=" ".join(parts)
        why=invalid(text,combined)
        if why:
            return None,why
        save(text,combined)
        return combined,""

    # Keep independently complete sentences, with no silent omission. The
    # formatter removed only known glyphs; every remaining lexical span must
    # receive a vetted translation.
    sentences=[part.strip() for part in _LIVE_SENTENCES.split(original) if part.strip()]
    if len(sentences)>1:
        if all(live_neutral(part) for part in sentences):
            return failure("already-local")
        outputs=[]
        for part in sentences:
            output,reason=segment(part)
            if output is None:
                # Context can resolve a literal echo. Accept a whole-line
                # retry ONLY when every original clause has a corresponding
                # validated target clause, including approved neutral spans.
                if reason!="model-error" and len(sentences)<=8:
                    whole,why=infer(original,save_result=False,allow_cache=False)
                    if whole:
                        target=_LIVE_SENTENCES.split(whole)
                        if len(target)==len(sentences) and all(
                            (live_neutral(src) and (src.casefold()==dst.casefold() or not invalid(src,dst)))
                            or (not live_neutral(src) and not invalid(src,dst))
                            for src,dst in zip(sentences,target)
                        ) and not invalid(original,whole):
                            save(original,whole)
                            return whole
                return failure("segment-"+reason)
            outputs.append(output)
        output=" ".join(outputs)
        reason=invalid(original,output)
        if reason:
            return failure(reason)
        save(original,output)
        return output
    if live_neutral(original):
        return failure("already-local")

    # Previously saved translations may use the original display glyphs as
    # a cache key. Revalidate against the normalized text before reusing.
    for variant in dict.fromkeys((original,decoded.strip())):
        hit=cached(variant)
        if hit and not invalid(original,hit):
            save(original,hit)
            return hit
    fragments=[live_normalize(part) for part in re.split(r"(?i)<br\s*/?>",decoded)]
    fragments=[part for part in fragments if part]
    if len(fragments)>1:
        hits=[cached(part) for part in fragments]
        if all(hits):
            output=" ".join(hits)
            if not invalid(original,output):
                save(original,output)
                return output
    output,reason=segment(original)
    return output if output is not None else failure(reason)


# The live channel is intentionally separate from resource transactions.
# A sharing violation on the diagnostic response must not terminate OPUS.
LIVE_READY_NAME="live-ready-v3"
LIVE_READY_MAX=4096
LIVE_LOOKAHEAD=12

def live_atomic(path, payload, sleep=time.sleep):
    for delay in (0,.015,.035,.075,.12):
        if delay:
            sleep(delay)
        try:
            atomic_json(path,payload)
            return True
        except OSError:
            # On Windows a reader/AV can temporarily deny os.replace.
            # Retry the already computed response, not neural inference.
            pass
    return False

class LivePrefetch:
    """Bounded lookahead in verified source-table order, never a game patch."""
    def __init__(self, entries):
        self.entries=entries
        self.positions={}
        self.anchor=None
        self.pending=[]
        self.seen=set()
        for i,raw in enumerate(entries):
            if raw is not None:
                self.positions.setdefault(hashlib.sha256(raw).hexdigest(),[]).append(i)

    def observe(self,ident):
        matches=self.positions.get(ident,[])
        if len(matches)==1:
            pos=matches[0]
        elif matches and self.anchor is not None:
            close=[i for i in matches if self.anchor-4<=i<=self.anchor+64]
            if not close:
                self.pending=[]
                return
            pos=min(close,key=lambda i:(abs(i-self.anchor),i<self.anchor))
        else:
            self.pending=[]
            return
        self.anchor=pos
        self.pending=[raw for raw in self.entries[pos+1:pos+1+LIVE_LOOKAHEAD] if raw is not None]

    def next(self):
        while self.pending:
            raw=self.pending.pop(0)
            ident=hashlib.sha256(raw).hexdigest()
            if ident not in self.seen:
                self.seen.add(ident)
                return ident,raw
        return None

def live_prefetch_entries(root,batch):
    # The initial installer request is only a hint for scheduling. Require
    # the bounded verified originals, and disable prefetch if not available.
    try:
        request=batch/"request.json"
        if not regular(request,MAX_INPUT):
            return []
        payload=json.loads(request.read_text("utf8"))
        if not isinstance(payload,dict) or payload.get("schema")!=SCHEMA:
            return []
        for name,key in (("TEXT.DAT","text_sha256"),("script.src","script_sha256")):
            path=root/"data"/name
            if not regular(path,32<<20) or hashlib.sha256(path.read_bytes()).hexdigest()!=payload.get(key):
                return []
        entries=payload.get("entries")
        if not isinstance(entries,list) or not 1<=len(entries)<=MAX_ENTRIES:
            return []
        out=[]
        for i,item in enumerate(entries):
            if not isinstance(item,dict) or item.get("index")!=i:
                return []
            raw=base64.b64decode(item["raw_b64"],validate=True)
            out.append(raw if 0<len(raw)<=255 and re.search(rb"[A-Za-z]",raw) else None)
        return out
    except (OSError,ValueError,KeyError,TypeError):
        return []

def live_ready_path(folder,ident):
    if re.fullmatch(r"[0-9a-f]{64}",ident) is None:
        raise ValueError("IA_SOFTPAL_LIVE_PETICION_INVALIDA")
    return folder/(ident+".json")

def live_ready_read(folder,ident):
    path=live_ready_path(folder,ident)
    if regular(path,8192):
        try:
            item=json.loads(path.read_text("utf8"))
            if (isinstance(item,dict) and item.get("schema")=="ia-softpal-live-result-v1" and item.get("id")==ident
                and ((item.get("status")=="translated" and isinstance(item.get("text"),str) and item["text"])
                     or (item.get("status")=="preserved" and item.get("reason")=="already-local" and item.get("text")==""))):
                return item
        except (OSError,ValueError,TypeError):
            pass
    return None


def run_live(game, engine, neural_factory, memory_factory, quality, *,game_pid, mutex_name, checkpoint=lambda code:None):
    root=Path(game).resolve(strict=True)
    side=directory(root/"IA Traductora",root)
    local=directory(side/".local",root)
    folder=directory(local/"SoftPAL",root)
    batch=directory(folder/"batch",root)
    if Path(engine).resolve(strict=True)!=directory(folder/"engine",root):
        raise ValueError("IA_SOFTPAL_MOTOR_FUERA_JUEGO")
    ready=batch/LIVE_READY_NAME
    ready.mkdir(exist_ok=True)
    ready=directory(ready,root)
    from softpal_finalize import GameLifetime
    guard=GameLifetime(game_pid,mutex_name)
    owner=None
    memory=None
    try:
        owner=WorkerLock(batch)
        memory=memory_factory(root,namespace="SoftPAL")
        scheduler=LivePrefetch(live_prefetch_entries(root,batch))
        ready_count=sum(1 for p in ready.iterdir() if re.fullmatch(r"[0-9a-f]{64}\.json",p.name))
        neural=None
        retry_model_at=0
        def translate(lang,text):
            nonlocal neural,retry_model_at
            if neural is None and time.monotonic()<retry_model_at:
                raise RuntimeError("IA_SOFTPAL_MODELO_REINTENTO")
            try:
                if neural is None:
                    neural=neural_factory(engine)
                return neural.translate(lang,text)
            except (RuntimeError,OSError,ValueError) as exc:
                if str(exc)!="IA_QUALITY_ALL_CANDIDATES_REJECTED":
                    neural=None
                    retry_model_at=time.monotonic()+2
                    checkpoint("IA_SOFTPAL_MODELO_REINTENTO")
                raise
        # Warm the local English model while the game opens, but never make
        # the game debugger wait for warm-up.
        if (Path(engine)/"models").is_dir():
            try:
                neural=neural_factory(engine)
                warm=getattr(neural,"_ready",None)
                if callable(warm):
                    warm("en")
            except (RuntimeError,OSError,ValueError):
                neural=None
                retry_model_at=time.monotonic()+2
                checkpoint("IA_SOFTPAL_MODELO_CARGA_FALLO")

        def compute(ident,raw):
            detail={}
            try:
                output=live_translate(raw,translate,memory,quality,detail)
                status="translated" if output else ("preserved" if detail.get("reason")=="already-local" else "unchanged")
            except (RuntimeError,ValueError,UnicodeError,OSError):
                output=None
                status="failed"
                detail={"reason":"worker-error"}
            return {"schema":"ia-softpal-live-result-v1","id":ident,
                    "status":status,"text":output or "","reason":detail.get("reason","")}

        def publish_ready(ident,item):
            nonlocal ready_count
            if item["status"] not in ("translated","preserved") or ready_count>=LIVE_READY_MAX:
                return
            path=live_ready_path(ready,ident)
            if live_ready_read(ready,ident) is not None:
                return
            # This is a new file; no reader can hold an old replacement
            # handle. Successful entries are immutable for this session.
            if not path.exists() and live_atomic(path,item):
                ready_count+=1

        last=""
        pending=None
        while guard.is_alive():
            path=batch/"live.request.json"
            ident=""
            raw=None
            if regular(path,8192):
                try:
                    req=json.loads(path.read_text("utf8"))
                    ident=req["id"]
                    raw=base64.b64decode(req["raw_b64"],validate=True)
                    if (not isinstance(req,dict) or req.get("schema")!="ia-softpal-live-request-v1" or
                        not 0<len(raw)<=512 or hashlib.sha256(raw).hexdigest()!=ident):
                        raise ValueError("IA_SOFTPAL_LIVE_PETICION_INVALIDA")
                except (OSError,ValueError,KeyError,TypeError):
                    ident=""
                    raw=None
            if raw is not None and ident!=last:
                last=ident
                scheduler.observe(ident)
                scheduler.seen.add(ident)
                pending=live_ready_read(ready,ident) or compute(ident,raw)
                if not guard.is_alive():
                    break
                publish_ready(ident,pending)
            if pending is not None:
                # Compatibility/diagnostic mailbox. A denied replace is
                # recoverable, and only the response publication is retried.
                if live_atomic(batch/"live.result.json",pending):
                    failure=pending.get("reason","")
                    pending=None
                    checkpoint("IA_SOFTPAL_MODELO_REINTENTO" if failure in ("model-error","segment-model-error","worker-error") else "IA_SOFTPAL_LIVE_LISTO")
                else:
                    checkpoint("IA_SOFTPAL_IPC_RESULTADO_FALLO")
            # A current request always wins over speculative work. At most
            # one lookahead inference is in flight before the next check.
            next_item=scheduler.next() if pending is None else None
            if next_item is not None and guard.is_alive():
                ahead,source=next_item
                if live_ready_read(ready,ahead) is None and ready_count<LIVE_READY_MAX:
                    result=compute(ahead,source)
                    if guard.is_alive():
                        publish_ready(ahead,result)
            time.sleep(.03 if pending is None else .12)
    finally:
        if memory is not None:memory.close()
        if owner is not None:owner.close()
        guard.close()
