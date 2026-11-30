"""Local progressive preparation with exact model-keyed SQLite resume."""
import threading
from godot_prepare import checked_plan,read_object,write_record
from godot_runtime import ordinary,acceptable,JA

class AutoPreparation:
    def __init__(self,service,nonce,sources):
        self.service=service
        self.nonce=nonce
        self.sources=tuple(sources)
        self.initial_total=min(48,len(self.sources))
        self.initial_done=0
        self.done=0
        self.ready=0
        self.pending=[]
        self.cursor=0
        self.stop=threading.Event()
        self.thread=None
        # Do not reset progress or infer existing translations again.
        # Revalidate exact cached pairs against the unchanged model/quality.
        with service.lock:
            for index,source in enumerate(self.sources):
                row=service.db.execute("SELECT target FROM memory WHERE model=? AND source=?",(service.identity,source)).fetchone()
                lang="ja" if JA.search(source) else "en"
                if row and acceptable(source,row[0]) and not service.quality(lang,source,row[0]):
                    self.done+=1
                    self.ready+=1
                    if index<self.initial_total:self.initial_done+=1
                else:
                    self.pending.append((index,source))

    def report(self,state):
        try:
            write_record(self.service.side/"auto-progress-v1.json",{
                "schema":"ia-godot-auto-progress-v1","nonce":self.nonce,
                "done":self.done,"total":len(self.sources),"ready":self.ready,
                "initial_done":self.initial_done,"initial_total":self.initial_total,
                "state":state},replace=True)
        except (OSError,ValueError):
            pass

    def step(self):
        service=self.service
        if self.stop.is_set() or self.cursor>=len(self.pending) or not service.idle_for_preparation():
            return False
        if not service.lock.acquire(blocking=False):return False
        try:
            if self.stop.is_set() or not service.idle_for_preparation():return False
            index,source=self.pending[self.cursor]
            result=service._translate(source)
            self.cursor+=1
            self.done+=1
            if index<self.initial_total:self.initial_done+=1
            if result!=source:self.ready+=1
        finally:
            service.lock.release()
        self.report("done" if self.done==len(self.sources) else "working")
        return True

    def run(self):
        self.report("done" if self.done==len(self.sources) else "working")
        try:
            while self.cursor<len(self.pending) and not self.stop.wait(.025):
                self.step()
        except Exception:
            self.report("error")
        finally:
            if self.stop.is_set() and self.done<len(self.sources):self.report("stopped")

    def start(self):
        self.thread=threading.Thread(target=self.run,name="godot-auto-prepare",daemon=False)
        self.thread.start()

    def close(self):
        self.stop.set()
        if self.thread is not None:self.thread.join()

def load_auto_preparation(service,nonce):
    side=service.side
    plan_path=side/"auto-prepare-v5.json"
    if not ordinary(plan_path):plan_path=side/"auto-prepare-v4.json"
    if not ordinary(plan_path):plan_path=side/"auto-prepare-v3.json"
    if not ordinary(plan_path):plan_path=side/"auto-prepare-v2.json"
    if not ordinary(plan_path):plan_path=side/"auto-prepare-v1.json"
    if not ordinary(plan_path):return None
    try:
        owner=read_object(side/"owner-v1.json",1048576)
        target=owner.get("target")
        if not isinstance(target,dict) or target.get("kind") not in ("external-pck","embedded-pck"):return None
        sources=checked_plan(read_object(plan_path,32<<20),target.get("pack_sha256",""))
        auto=AutoPreparation(service,nonce,sources)
        # Existing manual receipt is still usable, but it cannot suppress
        # missing entries from the expanded v2 inventory.
        marker=side/"prepared-v1.json"
        if auto.done==len(sources) and ordinary(marker):
            try:
                meta=read_object(marker,4096)
                if (meta.get("schema")=="ia-godot-prepared-v1" and meta.get("model")==service.identity
                    and meta.get("target_sha256")==target["pack_sha256"]):return None
            except (OSError,ValueError,TypeError,AttributeError):pass
    except (OSError,ValueError,TypeError,AttributeError,KeyError):return None
    service.auto_enabled=True
    return auto

def start_auto_preparation(service,nonce):
    auto=load_auto_preparation(service,nonce)
    if auto is not None:
        # Publish initial state synchronously before the game requests it.
        auto.report("done" if auto.done==len(auto.sources) else "working")
        auto.start()
    return auto
