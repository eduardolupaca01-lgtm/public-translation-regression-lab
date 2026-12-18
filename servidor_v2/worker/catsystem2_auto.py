"""CatSystem2 automatic native CST/KIF pipeline.

One verified catalogue, batched OPUS, a retained KIF and private scene
and dialogue mailboxes. The game opens independently of OPUS. No archive
is rewritten while the game is open.
"""
from __future__ import annotations
from collections import OrderedDict
import hashlib
import re
import time
from pathlib import Path

import catsystem2_runtime as rt
from catsystem2_format import Kif, Scene, PATCH, bad, digest

PROFILE="kif-scene-v3"
# Hash of the first recorded OPUS segment in both user session receipts.
# No game dialogue is embedded. The verified archive order is the fallback.
OPENING_KEY="c2f95522ce77079e4e1cf22a5b05cc60417cb87fce631ada97a31c8a9df261a4"
INITIAL_TARGET=180
LOOKAHEAD=120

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
        self.unsupported_reasons={k:0 for k in ("control","encoding","length","nontext")}
        _,current=rt.patch_state(root,side)
        self.prior_sha=current
        prior=Kif(root/PATCH) if current else None
        if prior and any(name not in effective for name in prior.scenes):bad("PARCHE_ESCENA_AJENA")
        for name in order:
            raw=raws[name];src=Scene(raw)
            vals={};keys=OrderedDict();old={}
            for i,line in enumerate(src.lines):
                if line[:2]!=b"\x01\x20":continue
                parts,reason=rt.safe_message_details(line[2:-1])
                if parts is None:self.unsupported_reasons[reason]+=1;continue
                vals[i]=parts
                for flag,v in parts:
                    if flag:continue
                    lang,text,_,_=v;k=rt.key(lang,text)
                    keys[k]=(lang,text);self.segments[k]=(lang,text)
            if OPENING_KEY in keys:self.opening.append(name)
            prior_id=""
            if prior and name in prior.scenes:
                prior_raw=prior.read(name);prior_id=digest(prior_raw)
                oldscene=Scene(prior_raw)
                if oldscene.inputs!=src.inputs or len(oldscene.lines)!=len(src.lines):bad("PARCHE_ESTRUCTURA_CAMBIADA")
                for i,(a,b) in enumerate(zip(src.lines,oldscene.lines)):
                    if a==b:continue
                    if i not in vals or b[:2]!=b"\x01\x20" or not self.valid_target(a[2:-1],b[2:-1]):bad("PARCHE_CAMBIO_INVALIDO")
                    old[i]=b[2:-1]
            self.scenes[name]={"source":src,"raw":raw,"id":digest(name),"source_id":digest(raw),
                               "parts":vals,"keys":keys,"old":old,"prior_id":prior_id,"published":-1,"files":[]}
        self.order=list(dict.fromkeys(self.opening+list(order)))
        self.byid={v["id"]:n for n,v in self.scenes.items()}
        self.mapping={}
        for name,s in self.scenes.items():
            self.mapping[s["source_id"]]={"id":s["id"],"applied":0}
            if s["prior_id"]:self.mapping[s["prior_id"]]={"id":s["id"],"applied":len(s["old"])}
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
    def locate(self,request):
        # Both original and retained KIF hashes identify the same scene.
        entry=self.mapping.get(request.get("scene"))
        ident=entry["id"] if entry else request.get("id")
        name=self.byid.get(ident)
        if name is None:return None,-1
        index=request.get("record",-1)
        if type(index) is not int or not 0<=index<len(self.scenes[name]["source"].lines):index=-1
        return name,index
    def focus_keys(self,name,index):
        # Start exactly at the requested dialogue, not at scene N+1.
        parts=self.scenes[name]["parts"]
        indices=[i for i in parts if i>=max(0,index)][:LOOKAHEAD]
        return list(dict.fromkeys(rt.key(v[0],v[1]) for i in indices for flag,v in parts[i] if not flag))
    def priority(self,name):
        if name not in self.scenes:return self.order
        index=self.order.index(name)
        # After the active window, continue in native scene order.
        return list(dict.fromkeys([name]+self.order[index+1:index+4]+self.order))
    def ready_scene(self,ipc,name,blob=None,count=None):
        if blob is None:blob,count=self.rebuilt(name)
        s=self.scenes[name]
        if not blob:
            s["published"]=max(0,s["published"]);return
        if count<=s["published"]:return
        if not self.valid_scene(name,blob):bad("CST_RELECTURA")
        # Published separately from CST so a scene already in native memory
        # can use the newest verified dialogue without reloading anything.
        translated=Scene(blob)
        records={str(i):{"source":digest(a[2:-1]),"hex":b[2:-1].hex()}
                 for i,(a,b) in enumerate(zip(s["source"].lines,translated.lines)) if a!=b}
        rt.save_json(ipc/("messages-"+s["id"]+".json"),
                     {"schema":"ia-catsystem2-line-map-v3","id":s["id"],"records":records})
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
    # The launcher creates the game first. Reading an immutable archive and
    # writing the private mailbox is safe while the game is running.
    memory=memory_factory(root,namespace="CatSystem2");model=None
    status={"schema":"ia-catsystem2-auto-status-v3","profile":PROFILE,"state":"indexing",
            "dialogues":0,"eligible":0,"unsupported":0,"initial_cached":0,"cached":0,
            "new_segments":0,"rejected_segments":0,"applied_at_start":0,"applied_next":0,
            "initial_ready":0,"initial_target":0,"scenes":0,"patched_scenes":0,
            "op_error":False,"published_after_exit":False,"ready_records":0,
            "active_requests":0,"active_record":-1}
    def checkpoint(state,plan=None):
        status["state"]=state
        if plan:
            status.update(cached=len(plan.cache),new_segments=plan.new,rejected_segments=plan.rejected,
                          initial_ready=sum(k in plan.cache for k in plan.initial_keys),
                          ready_records=sum(max(0,s["published"]) for s in plan.scenes.values()))
        rt.save_json(ipc/"progress.json",status)
        rt.save_json(side/"auto-status.json",status)
    def get_model():
        nonlocal model
        if model is None:model=model_factory(engine)
        return model
    def read_focus(file,plan):
        try:return plan.locate(rt.load_json(ipc/file,4096))
        except (OSError,ValueError,TypeError,AttributeError):return None,-1
    try:
        checkpoint("indexing")
        plan=Plan(root,side,exe,memory,quality)
        old_count=sum(len(s["old"]) for s in plan.scenes.values())
        status.update(dialogues=plan.dialogues,eligible=plan.eligible,unsupported=plan.dialogues-plan.eligible,
                      initial_cached=plan.initial_cached,initial_target=len(plan.initial_keys),scenes=len(plan.scenes),
                      applied_at_start=old_count,applied_next=old_count,
                      patched_scenes=sum(bool(s["old"]) for s in plan.scenes.values()))
        status.update({("unsupported_"+k):v for k,v in plan.unsupported_reasons.items()})
        # Publish identities before building cached messages. No OPUS, no KIF
        # write, and no ready handshake is needed to launch the game.
        rt.save_json(ipc/"manifest.json",{"schema":"ia-catsystem2-scene-map-v2","scenes":plan.mapping})
        rt.save_json(ipc/"ready.json",{"schema":"ia-catsystem2-auto-ready-v3","profile":PROFILE,
                                     "eligible":plan.eligible,"applied":old_count,"patch_sha256":plan.prior_sha})
        checkpoint("running",plan)
        # Seed all cached scenes, starting with any scene the game has
        # already requested. This reuses the preceding KIF and SQLite.
        pending=list(plan.order)
        while pending and not (ipc/"stop.json").exists():
            focus,_=read_focus("line.json",plan)
            if focus is None:focus,_=read_focus("active.json",plan)
            name=focus if focus in pending else pending[0]
            pending.remove(name);plan.ready_scene(ipc,name)
        checkpoint("running",plan)
        active=None;line_focus=(None,-1);last_scene=(None,-1)
        order=plan.order;cursor=0;last_progress=0;retry_at=0
        while not (ipc/"stop.json").exists():
            scene=read_focus("active.json",plan)
            line=read_focus("line.json",plan)
            if scene[0] is not None and scene!=last_scene:
                last_scene=scene;active=scene[0];line_focus=(active,-1)
                order=plan.priority(active);cursor=0;plan.ready_scene(ipc,active)
            # The launcher clears stale line coordinates at a new parser load.
            if line[0] is not None and line!=line_focus:
                line_focus=line;active=line[0];order=plan.priority(active);cursor=0
                status["active_requests"]+=1;status["active_record"]=line[1]
                plan.ready_scene(ipc,active)
            if time.monotonic()<retry_at:
                time.sleep(.08);continue
            name=None;n=0
            try:
                if active is not None and line_focus[0]==active:
                    n=plan.batch(plan.focus_keys(active,line_focus[1]),get_model)
                    if n:name=active
                if not n:
                    while cursor<len(order):
                        name=order[cursor]
                        n=plan.batch(plan.scenes[name]["keys"],get_model)
                        if n:break
                        plan.ready_scene(ipc,name);cursor+=1
                if n and name is not None:plan.ready_scene(ipc,name)
            except Exception:
                status["op_error"]=True;model=None;retry_at=time.monotonic()+5
                checkpoint("running",plan);continue
            status["op_error"]=False
            if time.monotonic()-last_progress>=.5:
                checkpoint("running",plan);last_progress=time.monotonic()
            if not n:time.sleep(.08)
        stop=rt.load_json(ipc/"stop.json",4096)
        if stop.get("normal") is True:
            rt.closed(exe)
            checkpoint("publishing",plan)
            patches,applied=plan.all_patches()
            if patches:plan.publish(patches,applied)
            status.update(applied_next=applied,patched_scenes=len(patches),published_after_exit=True)
        checkpoint("exited",plan)
    finally:memory.close()
