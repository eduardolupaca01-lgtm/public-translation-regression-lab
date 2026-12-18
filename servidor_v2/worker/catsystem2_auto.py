"""CatSystem2 automatic native CST/KIF pipeline.

One verified catalogue, batched OPUS, a prelaunch KIF and a private scene
mailbox. The game loads either the verified KIF or a newer complete CST via
its own parser. No original archive is rewritten while the game is open.
"""
from __future__ import annotations
from collections import OrderedDict
import hashlib
import re
import time
from pathlib import Path

import catsystem2_runtime as rt
from catsystem2_format import Kif, Scene, PATCH, bad, digest

PROFILE="kif-scene-v2"
# Hash of the first recorded OPUS segment in both user session receipts.
# No game dialogue is embedded. The verified archive order is the fallback.
OPENING_KEY="c2f95522ce77079e4e1cf22a5b05cc60417cb87fce631ada97a31c8a9df261a4"
INITIAL_TARGET=180
INITIAL_SECONDS=45
REOPEN_SECONDS=8

class Plan:
    def __init__(self,root,side,exe,memory,quality):
        self.root,self.side,self.exe,self.memory,self.quality=root,side,exe,memory,quality
        effective,order,archives=rt.catalog(root,exe)
        fp=hashlib.sha256();raws={}
        for name in sorted(effective):
            raw=effective[name].read(name);raws[name]=raw
            fp.update(name+b"\0"+hashlib.sha256(raw).digest())
        if fp.hexdigest()!=rt.SCENE_SHA:bad("ESCENARIOS_NO_VERIFICADOS")
        self.archives=len(archives);self.scenes={};self.segments={};self.cache={}
        self.opening=[];self.attempted=set();self.rejected=0;self.new=0
        _,current=rt.patch_state(root,side)
        self.prior_sha=current
        prior=Kif(root/PATCH) if current else None
        if prior and any(name not in effective for name in prior.scenes):bad("PARCHE_ESCENA_AJENA")
        for name in order:
            raw=raws[name];src=Scene(raw)
            vals={};keys=OrderedDict();old={}
            for i,line in enumerate(src.lines):
                if line[:2]!=b"\x01\x20":continue
                parts=rt.safe_message(line[2:-1])
                if parts is None:continue
                vals[i]=parts
                for flag,v in parts:
                    if flag:continue
                    lang,text,_,_=v;k=rt.key(lang,text)
                    keys[k]=(lang,text);self.segments[k]=(lang,text)
            if OPENING_KEY in keys:self.opening.append(name)
            if prior and name in prior.scenes:
                oldscene=Scene(prior.read(name))
                if oldscene.inputs!=src.inputs or len(oldscene.lines)!=len(src.lines):bad("PARCHE_ESTRUCTURA_CAMBIADA")
                for i,(a,b) in enumerate(zip(src.lines,oldscene.lines)):
                    if a==b:continue
                    if i not in vals or b[:2]!=b"\x01\x20" or not self.valid_target(a[2:-1],b[2:-1]):bad("PARCHE_CAMBIO_INVALIDO")
                    old[i]=b[2:-1]
            self.scenes[name]={"source":src,"raw":raw,"id":digest(name),"source_id":digest(raw),
                               "parts":vals,"keys":keys,"old":old,"published":-1,"files":[]}
        self.order=list(dict.fromkeys(self.opening+list(order)))
        self.byid={v["id"]:n for n,v in self.scenes.items()}
        self.eligible=sum(len(s["parts"]) for s in self.scenes.values())
        self.dialogues=sum(sum(line[:2]==b"\x01\x20" for line in s["source"].lines) for s in self.scenes.values())
        for k,(lang,text) in self.segments.items():
            out=memory.get(k,lang,text)
            if out and not quality(lang,text,out) and rt.render_text(out):self.cache[k]=out
        self.initial_cached=len(self.cache)
        self.initial_keys=list(dict.fromkeys(k for name in self.order for k in self.scenes[name]["keys"]))[:INITIAL_TARGET]
    @staticmethod
    def valid_target(source,target):
        if not 0<len(target)<=1024 or b"\0" in target:return False
        parts=rt.safe_message(source)
        split=rt.CONTROL.split(target)
        if parts is None or len(split)!=len(parts):return False
        for (literal,original),raw in zip(parts,split):
            if literal:
                if raw!=original:return False
            elif not raw or any(c<0x20 or c>0x7e for c in raw) or re.search(rb"[\\<>$%#]",raw):
                return False
        return True
    def get(self,k,lang,text):
        return self.cache.get(k)
    def batch(self,keys,model):
        missing=[k for k in keys if k not in self.cache and k not in self.attempted]
        if not missing:return 0
        lang=self.segments[missing[0]][0]
        batch=[k for k in missing if self.segments[k][0]==lang][:6]
        outs=model().translate_many(lang,[self.segments[k][1] for k in batch])
        if len(outs)!=len(batch):bad("OPUS_RESPUESTA")
        self.attempted.update(batch)
        for k,out in zip(batch,outs):
            lang,text=self.segments[k]
            if out and not self.quality(lang,text,out) and rt.render_text(out) and self.memory.put(k,lang,text,out):
                self.cache[k]=out;self.new+=1
            else:self.rejected+=1
        return len(batch)
    def replacements(self,name):
        s=self.scenes[name];src=s["source"]
        replacements=dict(s["old"])
        for i,parts in s["parts"].items():
            raw=src.lines[i][2:-1]
            out=rt.assemble_message(parts,self,self.quality)
            if out and out!=raw and self.valid_target(raw,out):
                replacements[i]=out
        return replacements
    def rebuilt(self,name):
        r=self.replacements(name)
        return (self.scenes[name]["source"].rebuild(r),len(r)) if r else (None,0)
    def all_patches(self):
        patches={};applied=0
        for n in self.order:
            blob,count=self.rebuilt(n)
            if blob is not None:patches[n]=blob;applied+=count
        return patches,applied
    def publish(self,patches,applied):
        rt.publish(self.root,self.side,patches,{"applied":applied,"patched_scenes":len(patches)},self.exe)
    def priority(self,active):
        if active not in self.byid:return self.order
        name=self.byid[active];index=self.order.index(name)
        # A loaded scene is already in native memory. Warm its next scene
        # first, then finish it for repeat visits and resumes.
        return list(dict.fromkeys(self.order[index+1:index+4]+[name]+self.order))
    def ready_scene(self,ipc,name,blob=None,count=None):
        if blob is None:blob,count=self.rebuilt(name)
        s=self.scenes[name]
        if not blob or count<=s["published"]:return
        if not self.valid_scene(name,blob):bad("CST_RELECTURA")
        sha=digest(blob);filename="scene-"+s["id"]+"-"+sha+".cst"
        rt.atomic(ipc/filename,blob)
        rt.save_json(ipc/("result-"+s["id"]+".json"),
                     {"schema":"ia-catsystem2-scene-result-v2","id":s["id"],"sha256":sha,"applied":count,"size":len(blob)})
        s["published"]=count
        if filename not in s["files"]:s["files"].append(filename)
        # Keep the current and previous revisions for an in-flight reader.
        while len(s["files"])>2:
            try:(ipc/s["files"][0]).unlink()
            except OSError:break
            s["files"].pop(0)
    def valid_scene(self,name,blob):
        original=self.scenes[name]["source"];other=Scene(blob)
        if other.inputs!=original.inputs or len(other.lines)!=len(original.lines):return False
        for a,b in zip(original.lines,other.lines):
            if a!=b and (a[:2]!=b"\x01\x20" or b[:2]!=a[:2] or not self.valid_target(a[2:-1],b[2:-1])):return False
        return True

def auto_session(root,side,exe,engine,session,model_factory,memory_factory,quality):
    if not re.fullmatch(r"live-[0-9a-f]{32}",session or ""):bad("SESION_INVALIDA")
    ipc=rt.safe_directory(root,rt.SIDE/session)
    with rt.live_owner(ipc):
        return run_session(root,side,exe,engine,ipc,model_factory,memory_factory,quality)

def run_session(root,side,exe,engine,ipc,model_factory,memory_factory,quality):
    rt.closed(exe)
    memory=memory_factory(root,namespace="CatSystem2");model=None
    start=time.monotonic()
    status={"schema":"ia-catsystem2-auto-status-v2","profile":PROFILE,"state":"indexing",
            "dialogues":0,"eligible":0,"unsupported":0,"initial_cached":0,"cached":0,
            "new_segments":0,"rejected_segments":0,"applied_at_start":0,"applied_next":0,
            "initial_ready":0,"initial_target":0,"scenes":0,"patched_scenes":0,
            "op_error":False,"published_after_exit":False}
    def checkpoint(state,plan=None):
        status["state"]=state
        if plan:
            status.update(cached=len(plan.cache),new_segments=plan.new,rejected_segments=plan.rejected,
                          initial_ready=sum(k in plan.cache for k in plan.initial_keys))
        rt.save_json(ipc/"progress.json",status)
        rt.save_json(side/"auto-status.json",status)
    def get_model():
        nonlocal model
        if model is None:model=model_factory(engine)
        return model
    try:
        checkpoint("indexing")
        plan=Plan(root,side,exe,memory,quality)
        status.update(dialogues=plan.dialogues,eligible=plan.eligible,unsupported=plan.dialogues-plan.eligible,
                      initial_cached=plan.initial_cached,initial_target=len(plan.initial_keys),scenes=len(plan.scenes))
        checkpoint("warming",plan)
        deadline=time.monotonic()+(REOPEN_SECONDS if plan.prior_sha else INITIAL_SECONDS)
        while time.monotonic()<deadline and not (ipc/"stop.json").exists():
            try:n=plan.batch(plan.initial_keys,get_model)
            except Exception:status["op_error"]=True;break
            if not n:break
            checkpoint("warming",plan)
        if (ipc/"stop.json").exists():return
        patches,applied=plan.all_patches()
        # Even if OPUS is temporarily unavailable, reuse all known valid
        # cached translations and preserve an owned predecessor.
        if patches:plan.publish(patches,applied)
        _,patchsha=rt.patch_state(root,side)
        status.update(applied_at_start=applied,applied_next=applied,patched_scenes=len(patches))
        mapping={}
        for name,s in plan.scenes.items():
            mapping[s["source_id"]]={"id":s["id"],"applied":0}
            if name in patches:
                count=len(plan.replacements(name))
                mapping[digest(patches[name])]={"id":s["id"],"applied":count}
                plan.ready_scene(ipc,name,patches[name],count)
        rt.save_json(ipc/"manifest.json",{"schema":"ia-catsystem2-scene-map-v2","scenes":mapping})
        checkpoint("running",plan)
        rt.save_json(ipc/"ready.json",{"schema":"ia-catsystem2-auto-ready-v2","profile":PROFILE,
                                     "eligible":plan.eligible,"applied":applied,"patch_sha256":patchsha})
        active="";order=plan.order;cursor=0;last_progress=0;retry_at=time.monotonic()+5 if status["op_error"] else 0
        # All game-time writes are confined to the local worker's SQLite and
        # transient scene mailbox. No KIF publication while the game runs.
        while not (ipc/"stop.json").exists():
            try:
                v=rt.load_json(ipc/"active.json",4096)
                a=v.get("id")
                if a in plan.byid and a!=active:
                    active=a;order=plan.priority(a);cursor=0
            except (OSError,ValueError):pass
            if cursor>=len(order) or time.monotonic()<retry_at:
                time.sleep(.15);continue
            name=order[cursor]
            try:n=plan.batch(plan.scenes[name]["keys"],get_model)
            except Exception:
                status["op_error"]=True;model=None;retry_at=time.monotonic()+10
                checkpoint("running",plan);continue
            status["op_error"]=False
            if n:
                # Publish a complete rebuilt scene after every completed
                # batch; its original index and controls are unchanged.
                plan.ready_scene(ipc,name)
                if time.monotonic()-last_progress>=.5:
                    checkpoint("running",plan);last_progress=time.monotonic()
            else:
                plan.ready_scene(ipc,name);cursor+=1
        stop=rt.load_json(ipc/"stop.json",4096)
        if stop.get("normal") is True:
            rt.closed(exe)
            checkpoint("publishing",plan)
            patches,applied=plan.all_patches()
            if patches:plan.publish(patches,applied)
            status.update(applied_next=applied,patched_scenes=len(patches),published_after_exit=True)
        checkpoint("exited",plan)
    finally:memory.close()
