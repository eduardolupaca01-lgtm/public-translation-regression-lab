#!/usr/bin/env python3
"""RA07 Windows laboratory: exact packaged worker + real local OPUS.

The parent is a purpose-built waiting process, not Unity. The adapter
files are inert sentinels and are never loaded. This is not a certification
tool and cannot change the compiled release catalog.
"""
from __future__ import annotations
import argparse
import hashlib
from http.client import HTTPConnection, HTTPException
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
import time
import zipfile
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "worker"))
from unity_ra_runtime import installation_paths, physical

MODELS=("opus_ja_es","opus_en_es")
MODEL_NAMES=("model.bin","config.json","source.spm","target.spm","shared_vocabulary.json",
             "source_vocabulary.json","target_vocabulary.json","OPUS_LICENSE.txt","vocabulary.json")
CAP=900<<20

def fail(code):raise RuntimeError("RA07_"+code)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def write(p,b):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("xb") as f:
        f.write(b);f.flush();os.fsync(f.fileno())
def record(p,obj):write(p,json.dumps(obj,ensure_ascii=False,separators=(",",":")).encode("utf8"))
def extract_engine(package,engine):
    engine.mkdir()
    allowed={"IATraductora.exe"}|{"models/"+lang+"/"+n for lang in MODELS for n in MODEL_NAMES}
    with zipfile.ZipFile(package) as z:
        manifest=json.loads(z.read("manifest.json"))
        checks=manifest["files"]
        selected={k:v for k,v in checks.items() if k in allowed}
        if "IATraductora.exe" not in selected:fail("WORKER_MISSING")
        for lang in MODELS:
            for n in ("model.bin","config.json","source.spm","target.spm","OPUS_LICENSE.txt"):
                if "models/"+lang+"/"+n not in selected:fail("MODEL_MISSING")
        total=0
        for name,want in sorted(selected.items()):
            info=z.getinfo(name);total+=info.file_size
            if not 0<info.file_size<=CAP or total>CAP or not re.fullmatch("[0-9a-f]{64}",want):fail("ENGINE_LIMIT")
            out=engine.joinpath(*name.split("/"));out.parent.mkdir(parents=True,exist_ok=True)
            h=hashlib.sha256();count=0
            with z.open(info) as stream,out.open("xb") as f:
                while True:
                    b=stream.read(1<<20)
                    if not b:break
                    count+=len(b)
                    if count>info.file_size:fail("ENGINE_SIZE")
                    h.update(b);f.write(b)
                f.flush();os.fsync(f.fileno())
            if count!=info.file_size or h.hexdigest()!=want:fail("ENGINE_SHA")
        for lang in MODELS:
            if (engine/"models"/lang/"model.bin").stat().st_size<50_000_000:fail("MODEL_NOT_REAL")
    return selected

def plan_units():
    return [
        {"resource":"lab/dialogue.csv","context":"key:ja","locale":"ja","text":"<b>おはようございます。</b>",
         "resource_sha256":hashlib.sha256(b"ra07-lab-ja").hexdigest(),"spanish":"","priority":10},
        {"resource":"lab/dialogue.csv","context":"key:en","locale":"en","text":"<b>Thank you for your help.</b>",
         "resource_sha256":hashlib.sha256(b"ra07-lab-en").hexdigest(),"spanish":"","priority":10},
    ]

def make_fixture(root,parent_fixture,package):
    game=root/"Game.exe";shutil.copyfile(parent_fixture,game)
    side=root/"UnityRA";side.mkdir()
    engine=side/"engine";manifest=extract_engine(package,engine)
    game_sha=sha(game)
    write(root/"Game_Data"/"saves"/"original.save",b"RA07 fixture original save")
    (side/"payload").mkdir()
    # Inert files, never interpreted as DLLs. Start the waiting process
    # before publishing them and never start a real player with them.
    files=[]
    for index,name in enumerate(("BepInEx/core/BepInEx.dll","BepInEx/plugins/UnityRA/UnityRA.Mono.dll","doorstop_config.ini","winhttp.dll")):
        data=("RA07 laboratory sentinel, NOT executable: "+name).encode()
        staged=side/"payload"/("%04d.bin"%index)
        write(staged,data)
        files.append({"Name":name,"SHA256":sha(staged),"Size":len(data)})
    receipt={"Schema":"unity-ra-deployment-v1","Profile":"ra07-lab-not-certified",
             "ArchiveSHA256":"a"*64,"EXE":game.name,"GameSHA256":game_sha,"Files":files}
    record(side/"deployment.json",receipt)
    units=plan_units()
    record(side/"preparation-v1.json",{"schema":"unity-ra-preparation-v1","game_sha256":game_sha,
        "inventory_state":"surveyed","startup_seconds":25,"candidates":len(units),"skipped":0,"limited":False,"units":units})
    record(side/"translation-owner-v1.json",{"schema":"unity-ra-translation-owner-v1","game_sha256":game_sha,
        "profile":receipt["Profile"],"deployment_sha256":sha(side/"deployment.json"),
        "plan_sha256":sha(side/"preparation-v1.json"),"engine_sha256":manifest})
    write(side/"operation.lock",b"")
    return game,side,units,files,game_sha

def activate_lab(root,side,files):
    for i,entry in enumerate(files):
        dest=root.joinpath(*entry["Name"].split("/"));dest.parent.mkdir(parents=True,exist_ok=True)
        os.link(side/"payload"/("%04d.bin"%i),dest)

def deactivate_lab(root,side,files):
    for i,entry in enumerate(files):
        dest=root.joinpath(*entry["Name"].split("/"))
        if not dest.exists():continue
        src=side/"payload"/("%04d.bin"%i)
        if not os.path.samefile(src,dest) or sha(dest)!=entry["SHA256"]:fail("LAB_OWNERSHIP")
        dest.unlink()

def local_http(d,path,body=None):
    conn=HTTPConnection("127.0.0.1",d["port"],timeout=3)
    try:
        raw=json.dumps(body,ensure_ascii=False).encode("utf8") if body is not None else None
        conn.request("GET" if body is None else "POST",path,body=raw,
                     headers={"X-IA-Token":d["token"],"Content-Type":"application/json"})
        r=conn.getresponse()
        data=r.read(32769)
        if r.status!=200 or len(data)>32768:fail("LOCAL_HTTP")
        answer=json.loads(data)
        if not isinstance(answer,dict):fail("LOCAL_HTTP_SCHEMA")
        return answer
    except (OSError, HTTPException, ValueError):
        fail("LOCAL_HTTP_TRANSPORT")
    finally:conn.close()

def ready(d,unit):
    body={k:v for k,v in unit.items() if k not in ("priority","spanish")}
    return local_http(d,"/lookup",body)

def prove_translation(unit,answer):
    text=answer.get("text","")
    if answer.get("state")!="ready" or answer.get("origin")!="opus" or text==unit["text"]:fail("NEURAL_NOT_READY")
    if not text.startswith("<b>") or not text.endswith("</b>") or re.search(r"[\u3040-\u30ff\u3400-\u9fff]",text):fail("CONTROL_OR_LANGUAGE")
    pattern=r"\b(buenos|buen|días|día|hola)\b" if unit["locale"]=="ja" else r"\b(gracias|agradezco|agradecemos|ayuda|asistencia)\b"
    if not re.search(pattern,text,re.I):fail("SPANISH_EXPECTATION")

def stop_owned(proc):
    if proc is None:return
    if proc.poll() is None:
        proc.terminate()
        try:proc.wait(timeout=8)
        except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=8)


def shutdown_session(parent,worker):
    """Release the synthetic game first, so the actual worker can exit via
    its parent-handle monitor and finish SQLite and PyInstaller cleanup.
    Do not terminate the outer onefile process while its child is healthy.
    """
    forced=False
    if parent is not None:
        if parent.stdin is not None and not parent.stdin.closed:
            try:parent.stdin.close()
            except BrokenPipeError:pass
        try:parent.wait(timeout=15)
        except subprocess.TimeoutExpired:
            forced=True
            stop_owned(parent)
    if worker is not None:
        try:worker.wait(timeout=60)
        except subprocess.TimeoutExpired:
            forced=True
            stop_owned(worker)
    return not forced


@contextmanager
def lab_directory(temp_base):
    """Bounded cleanup of this run's own scratch directory only.
    A cleanup exception must not replace the original test exception.
    """
    tmp=Path(tempfile.mkdtemp(prefix="ra07-worker-",dir=temp_base))
    failed=False
    try:
        yield tmp
    except BaseException:
        failed=True
        raise
    finally:
        for attempt in range(20):
            try:
                shutil.rmtree(tmp)
                break
            except FileNotFoundError:
                if not tmp.exists():break
                if attempt==19:
                    if not failed:fail("LAB_CLEANUP_FAILED")
                    print("RA07_LAB_CLEANUP_FAILED_AFTER_PRIMARY_ERROR",file=sys.stderr,flush=True)
                else:time.sleep(.25)
            except OSError:
                if attempt==19:
                    if not failed:fail("LAB_CLEANUP_FAILED")
                    print("RA07_LAB_CLEANUP_FAILED_AFTER_PRIMARY_ERROR",file=sys.stderr,flush=True)
                else:time.sleep(.25)


def run_session(game,side,units,files,game_sha,warm):
    parent=None;worker=None
    shutdown_complete=False
    nonce=secrets.token_hex(16)
    desc=side/("session-"+nonce+".json")
    diag=side/("startup-"+nonce+".json")
    try:
        parent=subprocess.Popen([str(game)],cwd=str(game.parent),stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        activate_lab(game.parent,side,files)
        # Check ordinary original paths and the worker's canonical path
        # before running the frozen executable. Emit only bounded categories.
        installation_paths(game, side/"engine")
        installation_paths(game, (side/"engine").resolve(strict=True))
        print("RA07_LOCAL_INSTALLATION_PATH_PREFLIGHT_PASS",flush=True)
        worker=subprocess.Popen([str(side/"engine"/"IATraductora.exe"),"--unity-ra-exe",str(game),
                                "--unity-ra-session",nonce,"--parent-pid",str(parent.pid),"--diagnostic-file",str(diag)],
                               cwd=str(game.parent),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                               creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        deadline=time.monotonic()+180
        d=None
        while time.monotonic()<deadline:
            if worker.poll() is not None or parent.poll() is not None:
                code=""
                try:code=json.loads(diag.read_text("utf8")).get("code","")
                except (OSError,ValueError):pass
                print("RA07_WORKER_STARTUP_CATEGORY="+(code if re.fullmatch(r"IA_[A-Z0-9_]{4,90}",code) else "UNAVAILABLE"))
                fail("WORKER_EXITED")
            if desc.is_file():
                d=json.loads(desc.read_text("utf8"))
                if d.get("schema")!="unity-ra-session-v1" or d.get("nonce")!=nonce or d.get("parent")!=parent.pid or not isinstance(d.get("port"),int) or not 1024<=d["port"]<=65535 or not re.fullmatch("[0-9a-f]{64}",d.get("token","")):
                    fail("DESCRIPTOR")
                break
            time.sleep(.2)
        if d is None:fail("DESCRIPTOR_TIMEOUT")
        print("RA07_WORKER_SESSION_DESCRIPTOR_PASS",flush=True)
        status=None
        while time.monotonic()<deadline:
            if worker.poll() is not None:fail("WORKER_EXITED")
            status=local_http(d,"/status")
            if status.get("schema")!="unity-ra-status-v1" or status.get("game_sha256")!=game_sha:fail("STATUS_IDENTITY")
            if status.get("state")=="failed":fail("WORKER_FAILED")
            answers=[ready(d,u) for u in units]
            if all(x.get("state")=="ready" for x in answers) and status.get("initial_pending")==0:
                for u,a in zip(units,answers):prove_translation(u,a)
                if not status.get("startup_released"):fail("STARTUP_GATE")
                if warm and (status.get("cache_hits")!=len(units) or status.get("prepared")!=0):fail("CACHE_REOPEN")
                if not warm and (status.get("prepared")!=len(units) or status.get("cache_hits")!=0):fail("COLD_INFERENCE")
                break
            if any(x.get("state") in ("rejected","failed") for x in answers):fail("MODEL_REJECTED")
            time.sleep(.3)
        else:fail("INFERENCE_TIMEOUT")
        clean=shutdown_session(parent,worker)
        shutdown_complete=True
        if not clean or parent.returncode!=0 or worker.returncode!=0:fail("WORKER_SHUTDOWN")
        if desc.exists():fail("SESSION_NOT_CLEANED")
        print("RA07_WORKER_CLEAN_SHUTDOWN_PASS",flush=True)
        return {"prepared":status["prepared"],"cache_hits":status["cache_hits"]}
    finally:
        primary_failure=sys.exc_info()[0] is not None
        try:
            if not shutdown_complete:
                clean=shutdown_session(parent,worker)
                if not clean:fail("WORKER_FORCED_SHUTDOWN")
            deactivate_lab(game.parent,side,files)
        except Exception:
            if not primary_failure:raise
            print("RA07_SESSION_CLEANUP_FAILED_AFTER_PRIMARY_ERROR",file=sys.stderr,flush=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--package",type=Path,required=True)
    p.add_argument("--parent-fixture",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True)
    args=p.parse_args()
    if os.name!="nt":fail("WINDOWS_REQUIRED")
    # Windows CI may expose a short-name TEMP or an alias in an ancestor.
    # Allocate the lab in the physical runner temp directory rather than
    # following a reparse point from a game supplied by the user.
    temp_base=Path(os.environ.get("RUNNER_TEMP",tempfile.gettempdir())).resolve(strict=True)
    if not physical(temp_base,True):
        fail("LAB_TEMP_PATH_UNSAFE")
    with lab_directory(temp_base) as tmp:
        root=Path(tmp)/"laboratorio-日本語";root.mkdir()
        game,side,units,files,game_sha=make_fixture(root,args.parent_fixture,args.package)
        cold=run_session(game,side,units,files,game_sha,False)
        if not (side/"translation-memory-v1.backup.sqlite3").is_file():fail("BACKUP_MISSING")
        warm=run_session(game,side,units,files,game_sha,True)
        if sha(game)!=game_sha or (root/"Game_Data"/"saves"/"original.save").read_bytes()!=b"RA07 fixture original save":fail("ORIGINAL_CHANGED")
    result={"schema":"unity-ra07-worker-lab-v1","package_sha256":sha(args.package),"cold":cold,"warm":warm,
            "real_opus":True,"frozen_packaged_worker":True,"original_fixture_preserved":True,"unity_player_tested":False,
            "certified_profiles":0}
    record(args.report,result)
    print("RA07_REAL_OPUS_PACKAGED_WORKER_COLD_WARM_PASS_NOT_UNITY_CERTIFICATION")

if __name__=="__main__":main()
