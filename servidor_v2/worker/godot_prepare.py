"""Godot 4.7 preparation, local exact-key OPUS memory; never starts a game."""
import json
import os
import re
import secrets
from godot_runtime import GodotService, JA, acceptable, eligible, ordinary, verify

SCHEMA="ia-godot-prepare-v1"

def read_object(path,cap):
    if not ordinary(path) or path.stat().st_size>cap:
        raise ValueError("IA_GODOT_PREPARACION_ARCHIVO_NO_VERIFICADO")
    data=json.loads(path.read_text("utf8"))
    if not isinstance(data,dict):
        raise ValueError("IA_GODOT_PREPARACION_PLAN_INVALIDO")
    return data

def write_record(path,data,replace=False):
    raw=json.dumps(data,ensure_ascii=True,separators=(",",":")).encode("ascii")
    if len(raw)>4096:raise ValueError("IA_GODOT_PREPARACION_RESULTADO_INVALIDO")
    if not replace:
        with path.open("xb") as out:
            out.write(raw);out.flush();os.fsync(out.fileno())
        return
    if path.exists() or path.is_symlink():
        if not ordinary(path):raise ValueError("IA_GODOT_PREPARACION_ARCHIVO_AJENO")
    tmp=path.with_name("."+path.name+"-"+secrets.token_hex(8)+".tmp")
    created=False
    try:
        with tmp.open("xb") as out:
            created=True
            out.write(raw);out.flush();os.fsync(out.fileno())
        os.replace(tmp,path)
    finally:
        if created and ordinary(tmp):tmp.unlink()

def checked_plan(plan,target):
    if set(plan)!={"schema","target_sha256","sources","resources","ignored","limited"} or plan["schema"]!=SCHEMA or plan["target_sha256"]!=target or not re.fullmatch(r"[a-f0-9]{64}",target):
        raise ValueError("IA_GODOT_PREPARACION_PLAN_INVALIDO")
    sources=plan["sources"]
    if not isinstance(sources,list) or not 1<=len(sources)<=100000 or not all(eligible(s) for s in sources) or len(set(sources))!=len(sources):
        raise ValueError("IA_GODOT_PREPARACION_TEXTOS_INVALIDOS")
    if sum(len(s.encode("utf8"))+16 for s in sources)>16<<20:
        raise ValueError("IA_GODOT_PREPARACION_LIMITE")
    if any(type(plan[k]) is not int or not 0<=plan[k]<=8250000 for k in ("resources","ignored")) or type(plan["limited"]) is not bool:
        raise ValueError("IA_GODOT_PREPARACION_PLAN_INVALIDO")
    return sources

def prepare_batch(service,sources):
    """Exact same guards/model identity as live translation; true batches
    of at most six independent inputs, never concatenate unrelated lines."""
    if not 1<=len(sources)<=6 or len(set(sources))!=len(sources) or not all(eligible(s) for s in sources):
        raise ValueError("IA_GODOT_PREPARACION_LOTE_INVALIDO")
    missing={"en":[],"ja":[]}
    with service.lock:
        for s in sources:
            lang="ja" if JA.search(s) else "en"
            row=service.db.execute("SELECT target FROM memory WHERE model=? AND source=?",(service.identity,s)).fetchone()
            if row and acceptable(s,row[0]) and not service.quality(lang,s,row[0]):
                service.cache_hits+=1
            else:
                missing[lang].append(s)
        for lang,items in missing.items():
            if not items:continue
            service.model_calls[lang]+=len(items)
            try:
                if callable(getattr(service.neural,"translate_many",None)):
                    targets=service.neural.translate_many(lang,items)
                else:
                    targets=[service.neural.translate(lang,s) for s in items]
                if not isinstance(targets,(tuple,list)) or len(targets)!=len(items):
                    raise ValueError("IA_GODOT_PREPARACION_LOTE_RESPUESTA")
            except (ValueError,RuntimeError,TypeError):
                service.rejected+=len(items)
                continue
            for s,t in zip(items,targets):
                if not acceptable(s,t) or service.quality(lang,s,t):
                    service.rejected+=1
                    continue
                service.db.execute("INSERT OR REPLACE INTO memory VALUES(?,?,?)",(service.identity,s,t))
                service.accepted+=1
        service.db.commit()

def run_prepare(root,engine,nonce,neural_factory,quality):
    if not isinstance(nonce,str) or not re.fullmatch(r"[a-f0-9]{32}",nonce):
        raise ValueError("IA_GODOT_PREPARACION_NONCE")
    root=root.absolute()
    side=root/"IA Traductora Godot"
    guard=root/".ia-godot-install.lock"
    if not ordinary(side,True) or not ordinary(guard):
        raise ValueError("IA_GODOT_PREPARACION_BLOQUEADA")
    active=side/"active.lock"
    if active.exists() or active.is_symlink():
        raise ValueError("IA_GODOT_CERRAR_JUEGO")
    lock=active.open("x")
    service=None
    try:
        if list(side.glob("session-*.json")) or list(side.glob("legacy-session-*")):
            raise ValueError("IA_GODOT_SESION_PRESENTE")
        side,identity=verify(root,engine)
        owner=read_object(side/"owner-v1.json",1048576)
        target=owner.get("target")
        if not isinstance(target,dict) or target.get("kind") not in ("external-pck","embedded-pck") or not isinstance(target.get("pack_sha256"),str):
            raise ValueError("IA_GODOT_PREPARACION_OBJETIVO_INVALIDO")
        plan=read_object(side/("prepare-"+nonce+".json"),32<<20)
        sources=checked_plan(plan,target["pack_sha256"])
        marker=side/"prepared-v1.json"
        if marker.exists() or marker.is_symlink():
            prior=read_object(marker,4096)
            if prior.get("schema")!="ia-godot-prepared-v1" or prior.get("target_sha256")!=target["pack_sha256"]:
                raise ValueError("IA_GODOT_PREPARACION_ARCHIVO_AJENO")
        result=side/("prepare-result-"+nonce+".json")
        progress=side/("prepare-progress-"+nonce+".json")
        if any(p.exists() or p.is_symlink() for p in (result,progress)):
            raise ValueError("IA_GODOT_PREPARACION_ARCHIVO_AJENO")
        service=GodotService(side,identity,neural_factory(engine),quality)
        def report_progress(done):
            # Optional display-only counter. A transient read/rename issue
            # must not falsify the mandatory final committed receipt.
            try:write_record(progress,{"done":done,"total":len(sources)},replace=True)
            except OSError:pass
        report_progress(0)
        for i in range(0,len(sources),6):
            prepare_batch(service,sources[i:i+6])
            report_progress(min(i+6,len(sources)))
        stats=service.stats()
        service.close()
        service=None
        report={"schema":"ia-godot-prepare-result-v1","candidates":len(sources),
                "accepted":stats["accepted"],"cache_hits":stats["cache_hits"],"rejected":stats["rejected"],
                "resources":plan["resources"],"ignored":plan["ignored"],"limited":plan["limited"]}
        if report["accepted"]+report["cache_hits"]+report["rejected"]!=len(sources):
            raise RuntimeError("IA_GODOT_PREPARACION_RESULTADO_INVALIDO")
        write_record(marker,{"schema":"ia-godot-prepared-v1","model":identity,
                            "target_sha256":target["pack_sha256"],"ready":report["accepted"]+report["cache_hits"]},replace=True)
        write_record(result,report)
    finally:
        try:
            if service is not None:service.close()
        finally:
            lock.close()
            active.unlink(missing_ok=True)
