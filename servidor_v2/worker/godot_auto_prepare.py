"""Idle-only local preparation, shared by the three Godot transport families.

A plan is created by the owned read-only installer, not by executing game
scripts. One sentence at a time; foreground requests have priority after
the current inference. All successful results use the existing SQLite
transaction and model identity. No second process or external service.
"""
import threading

from godot_prepare import checked_plan,read_object,write_record
from godot_runtime import ordinary


class AutoPreparation:
    def __init__(self,service,nonce,sources):
        self.service=service
        self.nonce=nonce
        self.sources=tuple(sources)
        self.done=0
        self.ready=0
        self.stop=threading.Event()
        self.thread=None

    def report(self,state):
        try:
            write_record(self.service.side/"auto-progress-v1.json",{
                "schema":"ia-godot-auto-progress-v1","nonce":self.nonce,
                "done":self.done,"total":len(self.sources),"ready":self.ready,
                "state":state},replace=True)
        except (OSError,ValueError):
            # Progress is presentation-only. Never compromise live requests.
            pass

    def step(self):
        service=self.service
        if self.stop.is_set() or self.done>=len(self.sources) or not service.idle_for_preparation():
            return False
        if not service.lock.acquire(blocking=False):
            return False
        try:
            if self.stop.is_set() or not service.idle_for_preparation():
                return False
            source=self.sources[self.done]
            result=service._translate(source)
            self.done+=1
            if result!=source:self.ready+=1
        finally:
            service.lock.release()
        self.report("done" if self.done==len(self.sources) else "working")
        return True

    def run(self):
        self.report("working")
        try:
            while self.done<len(self.sources) and not self.stop.wait(.10):
                self.step()
        except Exception:
            # Optional inventory must never disable the verified live service.
            self.report("error")
        finally:
            if self.stop.is_set() and self.done<len(self.sources):
                self.report("stopped")

    def start(self):
        self.thread=threading.Thread(target=self.run,name="godot-auto-prepare",daemon=False)
        self.thread.start()

    def close(self):
        self.stop.set()
        if self.thread is not None:self.thread.join()


def load_auto_preparation(service,nonce):
    side=service.side
    plan_path=side/"auto-prepare-v1.json"
    if not ordinary(plan_path):return None
    try:
        owner=read_object(side/"owner-v1.json",1048576)
        target=owner.get("target")
        if not isinstance(target,dict) or target.get("kind") not in ("external-pck","embedded-pck"):
            return None
        sources=checked_plan(read_object(plan_path,2<<20),target.get("pack_sha256",""))
        marker=side/"prepared-v1.json"
        if ordinary(marker):
            try:
                meta=read_object(marker,4096)
                if (meta.get("schema")=="ia-godot-prepared-v1" and meta.get("model")==service.identity
                    and meta.get("target_sha256")==target["pack_sha256"]):
                    return None
            except (OSError,ValueError,TypeError,AttributeError):
                pass
    except (OSError,ValueError,TypeError,AttributeError,KeyError):
        return None
    service.auto_enabled=True
    return AutoPreparation(service,nonce,sources)


def start_auto_preparation(service,nonce):
    auto=load_auto_preparation(service,nonce)
    if auto is not None:auto.start()
    return auto
