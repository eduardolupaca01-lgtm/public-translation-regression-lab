"""Owned, bounded legacy 1.x/2.x local mailbox and explicit original-game launcher.

The protocol is used by the same GodotService as modern Godot. The original
game receives a new token only in its inherited environment. No network,
shell invocation, global hooks, or arbitrary game asset changes.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import time
from godot_runtime import GodotService, eligible, ordinary, sha, verify, publish_closed_stats

SCHEMA="ia-godot-legacy-mailbox-v1"
OVERRIDE=b'[autoload]\nIAGodotBridge="res://ia_godot_bridge/bridge.gd"\n'
MAX_BYTES=65536
def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError("IA_GODOT_LEGACY_JSON_DUPLICADO")
        out[k]=v
    return out
def read_record(path,limit=MAX_BYTES):
    if not ordinary(path):raise ValueError("IA_GODOT_LEGACY_ARCHIVO_INVALIDO")
    with path.open("rb") as f:data=f.read(limit+1)
    if not data or len(data)>limit or b"\0" in data:raise ValueError("IA_GODOT_LEGACY_JSON_INVALIDO")
    out=json.loads(data.decode("utf8"),object_pairs_hook=unique)
    if not isinstance(out,dict):raise ValueError("IA_GODOT_LEGACY_JSON_INVALIDO")
    return out
def atomic_record(path,data):
    raw=json.dumps(data,ensure_ascii=False,separators=(",",":")).encode("utf8")
    if len(raw)>MAX_BYTES:raise ValueError("IA_GODOT_LEGACY_RESPUESTA_GRANDE")
    temp=path.with_suffix(".tmp")
    if path.exists() or path.is_symlink():raise ValueError("IA_GODOT_LEGACY_ARCHIVO_EXISTENTE")
    with temp.open("xb") as f:
        f.write(raw);f.flush();os.fsync(f.fileno())
    # Session directory is exclusively created by this worker. The
    # original protocol publishes one message at a time.
    if path.exists() or path.is_symlink():raise ValueError("IA_GODOT_LEGACY_ARCHIVO_EXISTENTE")
    os.replace(temp,path)

class LegacyMailbox:
    def __init__(self,side,service):
        self.side=side
        self.service=service
        self.nonce=secrets.token_hex(16)
        self.token=secrets.token_hex(32)
        self.folder=side/("legacy-session-"+self.nonce)
        self.folder.mkdir(mode=0o700)
        self.seq=0
        self.closed=False
        try:atomic_record(self.folder/"session.json",{"schema":SCHEMA,"token":self.token})
        except BaseException:
            self.close()
            raise
    def env(self):
        return {"IA_GODOT_LEGACY_MAILBOX":str(self.folder),"IA_GODOT_LEGACY_TOKEN":self.token}
    def serve_one(self,allowed=None):
        if self.closed:raise ValueError("IA_GODOT_LEGACY_SESION_CERRADA")
        if not ordinary(self.folder,True):raise ValueError("IA_GODOT_LEGACY_ARCHIVO_INVALIDO")
        request=self.folder/"request.json"
        if not request.exists() and not request.is_symlink():return False
        req=read_record(request)
        token=req.get("token")
        source=req.get("source")
        sequence=req.get("seq")
        if (set(req)!={"schema","token","seq","source"} or req.get("schema")!=SCHEMA or
                not isinstance(token,str) or not secrets.compare_digest(token,self.token) or
                type(sequence) is not int or sequence!=self.seq+1 or sequence>1000000 or
                not isinstance(source,str) or len(source)>4096 or "\0" in source):
            raise ValueError("IA_GODOT_LEGACY_SOLICITUD_INVALIDA")
        if allowed is not None and source not in allowed:
            raise ValueError("IA_GODOT_LEGACY_TEXTO_NO_ESPERADO")
        reply=self.folder/"reply.json"
        if reply.exists() or reply.is_symlink():raise ValueError("IA_GODOT_LEGACY_RESPUESTA_PENDIENTE")
        result=self.service.translate(source) if eligible(source) else source
        request.unlink()
        atomic_record(reply,{"schema":SCHEMA,"token":self.token,"seq":sequence,"source":source,"text":result})
        self.seq=sequence
        return True
    def close(self):
        if self.closed:return
        self.closed=True
        if not ordinary(self.folder,True):raise ValueError("IA_GODOT_LEGACY_ARCHIVO_INVALIDO")
        own={"session.json","session.tmp","request.json","request.tmp","reply.json","reply.tmp"}
        # Never recursively remove arbitrary contents from a game folder.
        for item in self.folder.iterdir():
            if item.name not in own or not ordinary(item):
                raise ValueError("IA_GODOT_LEGACY_SESION_AJENA")
        for item in self.folder.iterdir():item.unlink()
        self.folder.rmdir()

def basename(value):
    return isinstance(value,str) and 1<=len(value)<=255 and value not in (".","..") and not any(c in value for c in "/\\:\0") and Path(value).name==value

def verify_original(root,side,launcher):
    owner=read_record(side/"owner-v1.json",1048576)
    target=owner.get("target")
    if not basename(launcher) or not launcher.lower().endswith(".exe") or not isinstance(target,dict) or target.get("launcher")!=launcher:
        raise ValueError("IA_GODOT_LEGACY_ORIGINAL_INVALIDO")
    if target.get("kind") not in ("external-pck","embedded-pck") or not basename(target.get("pack")):
        raise ValueError("IA_GODOT_LEGACY_ORIGINAL_INVALIDO")
    pack=target["pack"]
    if (target["kind"]=="embedded-pck")!=(pack==launcher) or (pack!=launcher and not pack.lower().endswith(".pck")):
        raise ValueError("IA_GODOT_LEGACY_ORIGINAL_INVALIDO")
    extra=target.get("extras_sha256",{})
    if not isinstance(extra,dict) or len(extra)>32:raise ValueError("IA_GODOT_LEGACY_ORIGINAL_INVALIDO")
    hashes={launcher:target.get("launcher_sha256")}
    if pack==launcher:
        if target.get("pack_sha256")!=hashes[launcher]:raise ValueError("IA_GODOT_LEGACY_ORIGINAL_INVALIDO")
    else:hashes[pack]=target.get("pack_sha256")
    for name,digest in extra.items():
        if not basename(name) or not name.lower().endswith(".pck") or name.casefold() in {n.casefold() for n in hashes}:
            raise ValueError("IA_GODOT_LEGACY_ORIGINAL_INVALIDO")
        hashes[name]=digest
    for name,digest in hashes.items():
        f=root/name
        if not isinstance(digest,str) or not re.fullmatch("[a-f0-9]{64}",digest) or not ordinary(f) or sha(f)!=digest:
            raise ValueError("IA_GODOT_LEGACY_ORIGINAL_CAMBIADO")
    actual={x.name.casefold() for x in root.iterdir() if x.suffix.lower()==".pck"}
    expected={n.casefold() for n in hashes if n.lower().endswith(".pck")}
    if actual!=expected:raise ValueError("IA_GODOT_LEGACY_PCK_CAMBIADO")
    if (root/"override.cfg").read_bytes()!=OVERRIDE:raise ValueError("IA_GODOT_LEGACY_OVERRIDE_INVALIDO")
    return [str(root/launcher)]+(["-main_pack",str(root/pack)] if pack!=launcher else [])

def run_legacy(root,engine,launcher,neural_factory,quality,checkpoint=lambda code:None):
    root=root.absolute()
    side=root/"IA Traductora Godot"
    guard=root/".ia-godot-install.lock"
    if not ordinary(side,True) or guard.exists() or guard.is_symlink():raise ValueError("IA_GODOT_OPERACION_BLOQUEADA")
    active=side/"active.lock"
    service=mailbox=process=auto=None
    fault=None
    lock=active.open("x")
    try:
        if guard.exists() or guard.is_symlink() or any(side.glob("legacy-session-*")):
            raise ValueError("IA_GODOT_OPERACION_BLOQUEADA")
        side,identity=verify(root,engine)
        command=verify_original(root,side,launcher)
        service=GodotService(side,identity,neural_factory(engine),quality)
        mailbox=LegacyMailbox(side,service)
        env=os.environ.copy()
        env.update(mailbox.env())
        process=subprocess.Popen(command,cwd=root,env=env)
        from godot_auto_prepare import start_auto_preparation
        auto=start_auto_preparation(service,mailbox.nonce)
        checkpoint("IA_GODOT_MOTOR_LISTO")
        while process.poll() is None:
            if fault is None:
                try:mailbox.serve_one()
                except (OSError,ValueError,RuntimeError) as exc:
                    fault=exc
                    checkpoint("IA_GODOT_LEGACY_PROTOCOLO_INVALIDO")
                    # The game's request times out and retains originals.
                    # Keep the active guard until that original game exits.
            time.sleep(.025)
        if process.returncode!=0:raise RuntimeError("IA_GODOT_LEGACY_JUEGO_FALLO")
        if fault is not None:raise RuntimeError("IA_GODOT_LEGACY_PROTOCOLO_INVALIDO") from fault
    finally:
        try:
            if process is not None and process.poll() is None:process.wait()
            if auto is not None:auto.close()
            if service is not None:
                service.close()
                if mailbox is not None:publish_closed_stats(side,service,mailbox.nonce)
            if mailbox is not None:mailbox.close()
            if service is not None and fault is None:checkpoint("IA_GODOT_MEMORIA_CERRADA")
        finally:
            lock.close()
            active.unlink(missing_ok=True)
