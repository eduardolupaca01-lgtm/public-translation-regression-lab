"""Godot R1: independent local IPC and exact-key SQLite, no external service."""
from __future__ import annotations
import hashlib
import json
import os
import re
import secrets
import sqlite3
import stat
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SCHEMA="ia-servidor-godot-r1"
SIDE="IA Traductora Godot"
LETTERS=re.compile(r"[A-Za-z\u3040-\u30ff\u3400-\u9fff]")
JA=re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")
KEY=re.compile(r"^[A-Z0-9_]+$|^[A-Za-z_]\w*(?:\.\w+)+$|^(?:res|user|https?):")
NUM=re.compile(r"\d+(?:[.,]\d+)*")
PERCENT_NUM=re.compile(r"([0-9]+(?:[.,][0-9]+)*)[ \u00a0]*%(?![A-Za-z_])")
FRACTION=re.compile(r"^\(?[0-9]+/[0-9]+[.,;:!?)]*$")
MENU_CAPTIONS=frozenset(["START","PLAY","CONTINUE","LOAD","SAVE","OPTIONS","SETTINGS","EXIT","QUIT","BACK","RESUME","GALLERY","CREDITS","HELP","MENU","LANGUAGE","CONTROLS","AUDIO","VIDEO","PAUSE","RETURN","NEXT","PREVIOUS","GAMEPLAY","VIDEOS","TUTORIAL","HISTORY","INVENTORY","STATUS","ABOUT","NEWS","UPDATES","GUIDE","RETRY","CONFIRM","CANCEL","YES","NO","SOUND","MUSIC","DISPLAY","GRAPHICS","SURVIVOR","BUILDER","LEADER","FARMER","REST","CLOSE","BUILDING","TASKS","QUESTS","SKILLS","ABILITIES","EQUIPMENT","MAP","JOURNAL","CHARACTERS","SHOP","BUY","SELL","TALK","ATTACK","DEFEND","CRAFT","TRAIN","SELECT","ACCEPT","DECLINE","DIFFICULTY","NEW","NORMAL","EASY","HARD"])
MENU_TARGET=re.compile(r"^[A-ZÁÉÍÓÚÜÑ]{2,40}$")
def prose_slash(s):
    if "/" not in s:return True
    if " " not in s or "//" in s or s.strip().startswith("/"):return False
    return all(not ("/" in word and not FRACTION.fullmatch(word) and ("." in word or ":" in word or word.startswith("/") or word.endswith("/"))) for word in s.split())

def eligible(s):
    return isinstance(s,str) and 2<=len(s)<=4096 and bool(LETTERS.search(s)) and (not KEY.search(s.strip()) or s.strip() in MENU_CAPTIONS) and not any(c in s for c in "[]{}\\\n\r\t<>=\0") and prose_slash(s) and len(PERCENT_NUM.findall(s))==s.count("%")
def acceptable(s,t):
    return eligible(s) and (eligible(t) or (s.strip() in MENU_CAPTIONS and isinstance(t,str) and bool(MENU_TARGET.fullmatch(t)))) and s!=t and NUM.findall(s)==NUM.findall(t) and PERCENT_NUM.findall(s)==PERCENT_NUM.findall(t)
def ordinary(p,folder=False):
    try:
        st=p.lstat()
        return not stat.S_ISLNK(st.st_mode) and not getattr(st,"st_file_attributes",0)&0x400 and (stat.S_ISDIR(st.st_mode) if folder else stat.S_ISREG(st.st_mode))
    except OSError:return False
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def verify(root,engine):
    side=root/SIDE
    if not all(ordinary(p,True) for p in (root,side,side/"engine",root/"ia_godot_bridge")) or engine.resolve()!=(side/"engine").resolve():
        raise ValueError("IA_GODOT_PROPIEDAD_INVALIDA")
    p=side/"owner-v1.json"
    if not ordinary(p) or p.stat().st_size>1048576:raise ValueError("IA_GODOT_PROPIEDAD_INVALIDA")
    m=json.loads(p.read_text("utf8"))
    if m.get("schema")!=SCHEMA:raise ValueError("IA_GODOT_PROPIEDAD_INVALIDA")
    for p,k in ((root/"override.cfg","override_sha256"),(root/"ia_godot_bridge"/"bridge.gd","bridge_sha256")):
        if not ordinary(p) or p.stat().st_size>262144 or sha(p)!=m.get(k):raise ValueError("IA_GODOT_HOOK_INVALIDO")
    models=m.get("engine_sha256")
    required={"IATraductora.exe"}|{f"models/opus_{lang}_es/{n}" for lang in ("en","ja") for n in ("model.bin","source.spm","target.spm","config.json")}
    if not isinstance(models,dict) or not required.issubset(models):raise ValueError("IA_GODOT_MODELO_INVALIDO")
    for name,h in models.items():
        if not isinstance(name,str) or not(name=="IATraductora.exe" or name.startswith(("models/opus_en_es/","models/opus_ja_es/"))) or "\\" in name or ":" in name or any(x in ("",".","..") for x in name.split("/")) or not isinstance(h,str) or not re.fullmatch("[a-f0-9]{64}",h):raise ValueError("IA_GODOT_MODELO_INVALIDO")
        dest=engine.joinpath(*name.split("/"))
        if not ordinary(dest) or any(not ordinary(p,True) for p in dest.parents if engine in p.parents) or sha(dest)!=h:raise ValueError("IA_GODOT_MODELO_INVALIDO")
    return side,hashlib.sha256(json.dumps({k:v for k,v in models.items() if k.startswith("models/")},sort_keys=True).encode()).hexdigest()

class GodotService:
    def __init__(self,side,identity,neural,quality):
        self.identity,self.neural,self.quality=identity,neural,quality
        self.side=side
        self.lock=threading.RLock()
        self.priority_lock=threading.Lock()
        self.live_waiters=0
        self.last_live=time.monotonic()
        self.auto_enabled=False
        self.token=secrets.token_hex(32)
        self.cache_hits=0
        self.model_calls={"en":0,"ja":0}
        self.accepted=0
        self.rejected=0
        for p in (side/"memory-v1.sqlite3",side/"memory-v1.sqlite3-wal",side/"memory-v1.sqlite3-shm"):
            if (p.exists() or p.is_symlink()) and not ordinary(p):raise ValueError("IA_GODOT_CACHE_INVALIDA")
        self.db=sqlite3.connect(side/"memory-v1.sqlite3",timeout=5,check_same_thread=False)
        try:
            mode=self.db.execute("PRAGMA journal_mode=WAL").fetchone()
            if not mode or mode[0].lower()!="wal":raise RuntimeError("IA_GODOT_MEMORIA_WAL_NO_DISPONIBLE")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("CREATE TABLE IF NOT EXISTS memory(model TEXT, source TEXT, target TEXT, PRIMARY KEY(model,source))")
            self.db.commit()
        except BaseException:
            self.db.close()
            raise
    def idle_for_preparation(self):
        with self.priority_lock:
            return self.live_waiters==0 and time.monotonic()-self.last_live>=.20

    def translate(self,s):
        with self.priority_lock:
            self.live_waiters+=1
            self.last_live=time.monotonic()
        try:
            return self._translate(s)
        finally:
            with self.priority_lock:
                self.live_waiters-=1
                self.last_live=time.monotonic()

    def _translate(self,s):
        if not eligible(s):return s
        lang="ja" if JA.search(s) else "en"
        with self.lock:
            row=self.db.execute("SELECT target FROM memory WHERE model=? AND source=?",(self.identity,s)).fetchone()
            if row and acceptable(s,row[0]) and not self.quality(lang,s,row[0]):
                self.cache_hits+=1
                return row[0]
            self.model_calls[lang]+=1
            try:
                t=self.neural.translate(lang,s)
                if not acceptable(s,t) or self.quality(lang,s,t):
                    self.rejected+=1
                    return s
            except (ValueError,RuntimeError,TypeError):
                self.rejected+=1
                return s
            self.db.execute("INSERT OR REPLACE INTO memory VALUES(?,?,?)",(self.identity,s,t))
            self.db.commit()
            self.accepted+=1
            return t
    def prepared_snapshot(self,require_marker=True):
        # No new inference, no arbitrary file input. Only a bounded,
        # model-keyed, validated SQLite snapshot from an owned preparation.
        empty={"schema":"ia-godot-prepared-cache-v1","pairs":{}}
        if require_marker:
            marker=self.side/"prepared-v1.json"
            try:
                if not ordinary(marker) or marker.stat().st_size>4096:return empty
                meta=json.loads(marker.read_text("utf8"))
                if meta.get("schema")!="ia-godot-prepared-v1" or meta.get("model")!=self.identity:return empty
            except (OSError,ValueError,AttributeError):return empty
        elif not self.auto_enabled:
            return empty
        pairs={}
        total=128
        with self.lock:
            rows=self.db.execute("SELECT source,target FROM memory WHERE model=? ORDER BY rowid DESC LIMIT 4096",(self.identity,))
            for source,target in rows:
                lang="ja" if isinstance(source,str) and JA.search(source) else "en"
                if not acceptable(source,target) or self.quality(lang,source,target):continue
                size=len(json.dumps({source:target},ensure_ascii=True).encode("ascii"))+4
                if total+size>1800000:break
                total+=size
                pairs[source]=target
            self.cache_hits+=len(pairs)
        return {"schema":"ia-godot-prepared-cache-v1","pairs":pairs}

    def stats(self):
        with self.lock:
            return {"schema":"ia-godot-worker-stats-v1","cache_hits":self.cache_hits,
                    "model_calls":dict(self.model_calls),"accepted":self.accepted,"rejected":self.rejected}
    def close(self):
        # The worker has drained its HTTP requests before reaching here.
        # Successful translations were individually committed. Do not commit
        # any unfinished transaction left by a failed request at shutdown.
        # SQLite owns its journal files; never unlink WAL/SHM manually.
        with self.lock:
            db=self.db
            if db is None:return
            self.db=None
            try:
                if db.in_transaction:db.rollback()
                busy,log,done=db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
                if busy or log!=done:raise RuntimeError("IA_GODOT_MEMORIA_OCUPADA")
                # Leave a single-file portable database while the game is
                # closed. The next worker opens WAL again for live requests.
                mode=db.execute("PRAGMA journal_mode=DELETE").fetchone()
                if not mode or mode[0].lower()!="delete":
                    raise RuntimeError("IA_GODOT_MEMORIA_OCUPADA")
            except sqlite3.Error as exc:
                raise RuntimeError("IA_GODOT_MEMORIA_NO_CERRADA") from exc
            finally:
                db.close()

def publish_closed_stats(side,service,nonce):
    # Local, text-free evidence for distinguishing actual inference from cache.
    # No original strings, results, credentials or absolute paths are recorded.
    dest=side/"worker-stats-v1.json"
    if (dest.exists() or dest.is_symlink()) and not ordinary(dest):
        raise RuntimeError("IA_GODOT_ESTADISTICAS_NO_VERIFICADAS")
    temp=side/(".stats-"+secrets.token_hex(16)+".tmp")
    try:
        with temp.open("x",encoding="ascii") as out:
            data=service.stats()
            data["session"]=nonce
            json.dump(data,out,separators=(",",":"))
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp,dest)
    finally:
        if temp.exists():temp.unlink()

def handler(service):
    class Local(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def reply(self,code,value):
            raw=json.dumps(value,ensure_ascii=True).encode("ascii")
            self.send_response(code)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(raw)))
            self.end_headers()
            try:self.wfile.write(raw)
            except OSError:pass
        def do_POST(self):
            if self.path not in ("/translate","/prepared","/warm") or not secrets.compare_digest(self.headers.get("Authorization",""),"Bearer "+service.token):
                self.reply(403,{});return
            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=32768:raise ValueError()
                self.connection.settimeout(10)
                payload=json.loads(self.rfile.read(size))
                if self.path in ("/prepared","/warm"):
                    if payload!={}:raise ValueError()
                    self.reply(200,service.prepared_snapshot(require_marker=self.path=="/prepared"))
                    return
                s=payload.get("source")
                if not isinstance(s,str) or len(s)>4096:raise ValueError()
            except (OSError,ValueError,TypeError,AttributeError):
                self.reply(400,{});return
            target=service.translate(s)
            reply={"source":s,"text":target}
            # Opt-in diagnostics for the modern Godot adapter. Existing
            # older clients retain their exact two-field response.
            if payload.get("diagnostic") is True:
                reply["reason"]="ok" if target!=s else ("filter_input" if not eligible(s) else "no_accepted_target")
            self.reply(200,reply)
    return Local

def run_godot(root,engine,nonce,parent,neural_factory,quality,monitor,checkpoint=lambda code:None):
    if not re.fullmatch("[a-f0-9]{32}",nonce) or parent<=0:raise ValueError("IA_GODOT_SESION_INVALIDA")
    root=root.absolute()
    side=root/SIDE
    if not ordinary(side,True) or (root/".ia-godot-install.lock").exists():raise ValueError("IA_GODOT_OPERACION_BLOQUEADA")
    active=side/"active.lock"
    lock=active.open("x")
    session=side/f"session-{nonce}.json"
    server=service=auto=None
    published=False
    try:
        if (root/".ia-godot-install.lock").exists() or session.exists():raise ValueError("IA_GODOT_OPERACION_BLOQUEADA")
        side,identity=verify(root,engine)
        service=GodotService(side,identity,neural_factory(engine),quality)
        server=ThreadingHTTPServer(("127.0.0.1",0),handler(service))
        server.daemon_threads=False
        server.block_on_close=True
        monitor(server,parent)
        from godot_auto_prepare import start_auto_preparation
        auto=start_auto_preparation(service,nonce)
        with session.open("x",encoding="ascii") as f:
            published=True
            json.dump({"schema":SCHEMA,"nonce":nonce,"parent":parent,"port":server.server_port,"token":service.token},f)
        checkpoint("IA_GODOT_MOTOR_LISTO")
        server.serve_forever(poll_interval=.25)
    finally:
        # Retain the active-session guard until HTTP handlers and SQLite
        # are closed. On a busy database preserve journals and publish a
        # failure, not a false "ready to copy" receipt.
        try:
            try:
                if auto is not None:auto.close()
                if server is not None:server.server_close()
            finally:
                if service is not None:
                    try:service.close()
                    except Exception:
                        if published:checkpoint("IA_GODOT_MEMORIA_NO_CERRADA")
                        raise
            if published:
                publish_closed_stats(side,service,nonce)
                checkpoint("IA_GODOT_MEMORIA_CERRADA")
        finally:
            try:
                if published:session.unlink(missing_ok=True)
            finally:
                try:lock.close()
                finally:active.unlink(missing_ok=True)
