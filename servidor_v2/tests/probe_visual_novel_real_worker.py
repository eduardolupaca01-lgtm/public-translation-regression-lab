#!/usr/bin/env python3
"""Real OPUS acceptance for the Visual Novel worker and dedicated launcher."""
from __future__ import annotations
import argparse, json, shutil, subprocess, time, urllib.request
from pathlib import Path
from visual_novel_probe_cleanup import owned_fixture, wait_for_file_release

def request(port, token, source, text):
    payload=json.dumps({"source":source,"target":"es","texts":[text]},ensure_ascii=False).encode("utf-8")
    req=urllib.request.Request(f"http://127.0.0.1:{port}/translate_batch",data=payload,
        headers={"Content-Type":"application/json; charset=utf-8","X-IA-Token":token},method="POST")
    with urllib.request.urlopen(req,timeout=45) as response: result=json.loads(response.read().decode("utf-8"))
    rows=result.get("results")
    if not isinstance(rows,list) or len(rows)!=1 or not isinstance(rows[0].get("translated"),str):
        raise RuntimeError("IA_VISUAL_NOVEL_REAL_RESPONSE_INVALID")
    translated=rows[0]["translated"]
    if not translated.strip() or translated==text: raise RuntimeError("IA_VISUAL_NOVEL_REAL_TRANSLATION_EMPTY")
    return translated

def main():
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) in (3,4) and sys.argv[1]=="--installed":
        electron = len(sys.argv)==4 and sys.argv[3]=="--electron"
        if len(sys.argv)==4 and not electron:
            raise SystemExit("IA_VISUAL_NOVEL_PROFILE_ARGUMENT_INVALID")
        return probe(Path(sys.argv[2]).resolve(strict=True), electron=electron)
    p=argparse.ArgumentParser()
    p.add_argument("--worker",type=Path,required=True);p.add_argument("--launcher",type=Path,required=True);p.add_argument("--models",type=Path,required=True)
    a=p.parse_args()
    for f in (a.worker,a.launcher):
        if f.is_symlink() or not f.is_file() or f.stat().st_size<1024: raise SystemExit("IA_VISUAL_NOVEL_REAL_BINARY_INVALID")
    for lang in ("opus_ja_es","opus_en_es"):
        for name in ("model.bin","source.spm","target.spm","config.json","shared_vocabulary.json","source_vocabulary.json","target_vocabulary.json","OPUS_LICENSE.txt"):
            f=a.models/lang/name
            if f.is_symlink() or not f.is_file() or f.stat().st_size<=0: raise SystemExit("IA_VISUAL_NOVEL_REAL_MODEL_ASSET_MISSING")
    with owned_fixture("ia-vnm-real-") as root:
        data=root/"data";(data/"lib").mkdir(parents=True)
        engine=root/"IA Traductora"/".local"/"VisualNovel"/"engine";(engine/"models").mkdir(parents=True)
        (data/"IATraductora").mkdir(parents=True)
        (data/"ENGINE.js").write_text("window.Renderer=function(){};window.Renderer_Canvas=function(){};","utf-8")
        (data/"SCRIPTS.js").write_text("Component_MessageBehavior.prototype.showMessage;Component_CommandInterpreter.prototype.commandShowChoice;","utf-8")
        (data/"lib"/"boot.js").write_text("window.__vnm_boot__=true;","utf-8")
        (root/"nw.dll").write_bytes(b"MZVNM-NWJS-FIXTURE");(root/"node.dll").write_bytes(b"MZVNM-NODE-FIXTURE")
        (root/"index.html").write_text('<html><script src="data/ENGINE.js"></script><script src="data/lib/boot.js"></script><script src="data/SCRIPTS.js"></script><body></body></html>',"utf-8")
        shutil.copy2(a.worker,engine/"IATraductora.exe")
        for lang in ("opus_ja_es","opus_en_es"): shutil.copytree(a.models/lang,engine/"models"/lang)
        shutil.copy2(a.launcher,root/"Visual Novel IA.exe")
        (root/".ia-visual-novel-install-v1").write_text(json.dumps({"GameEXE":"Game.exe","LauncherSHA256":__import__("hashlib").sha256((root/"Visual Novel IA.exe").read_bytes()).hexdigest()}),"utf-8")
        game_source=root/"fixture.go";game_source.write_text('package main\nimport "time"\nfunc main(){time.Sleep(20*time.Second)}\n',"utf-8")
        game_exe=root/"Game.exe"
        subprocess.run(["go","build","-ldflags","-H=windowsgui","-o",str(game_exe),str(game_source)],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        probe(root)
    print("IA_VISUAL_NOVEL_REAL_TEMPORARY_FILES_REMOVED")

def probe(root, electron=False):
    content_root=(root/"resources"/"app") if electron else root
    data=content_root/"data"
    engine=root/"IA Traductora"/".local"/"VisualNovel"/"engine"
    log=root/"probe.log"
    with log.open("ab") as output:
        launcher=subprocess.Popen([str(root/"Visual Novel IA.exe")],cwd=root,stdout=output,stderr=output)
        session=None;deadline=time.monotonic()+120
        while time.monotonic()<deadline and launcher.poll() is None:
            status=engine/"worker.status"
            if status.is_file():
                try: state=json.loads(status.read_text("utf-8"))
                except (OSError,ValueError): state={}
                code=state.get("code","")
                if code.startswith("IA_") and code not in ("IA_VISUAL_NOVEL_WORKER_VALIDADO","IA_VISUAL_NOVEL_SESSION_READY"):
                    raise RuntimeError("IA_VISUAL_NOVEL_REAL_WORKER_"+code)
                if code=="IA_VISUAL_NOVEL_SESSION_READY":
                    bridge=data/"IATraductora"/"bridge.json"
                    if bridge.is_file(): session=json.loads(bridge.read_text("utf-8"));break
            time.sleep(.2)
        if session is None:
            if launcher.poll() is None: launcher.kill()
            raise RuntimeError("IA_VISUAL_NOVEL_REAL_SESSION_TIMEOUT "+log.read_bytes()[-2048:].decode("utf-8","replace"))
        if session.get("schema")!="ia-traductora-bridge-v1" or len(session.get("token",""))!=64:
            launcher.kill();raise RuntimeError("IA_VISUAL_NOVEL_REAL_SESSION_INVALID")
        print("IA_VISUAL_NOVEL_REAL_OPUS_JA_ES_PASS",request(session["port"],session["token"],"ja","こんにちは。元気ですか？"))
        print("IA_VISUAL_NOVEL_REAL_OPUS_EN_ES_PASS",request(session["port"],session["token"],"en","Thank you for helping me."))
        try: launcher.wait(timeout=35)
        except subprocess.TimeoutExpired: launcher.kill();raise RuntimeError("IA_VISUAL_NOVEL_REAL_LAUNCHER_DID_NOT_CLOSE")
        for _ in range(100):
            if not (data/"IATraductora"/"bridge.json").exists(): break
            time.sleep(.1)
        if (data/"IATraductora"/"bridge.json").exists(): raise RuntimeError("IA_VISUAL_NOVEL_REAL_SESSION_NOT_WITHDRAWN")
        # Bridge withdrawal closes SQLite, but the one-file PyInstaller child
        # and its bootloader may still be shutting down and map the same EXE.
        # In installed mode Go restores immediately after this probe, so both
        # modes must wait for the actual files to be available for removal.
        wait_for_file_release((engine/"IATraductora.exe", engine/"worker.log",
                               root/"Game.exe",root/"Visual Novel IA.exe"))
        print("IA_VISUAL_NOVEL_REAL_WORKER_FILES_RELEASED")
        memory=root/"IA Traductora"/".local"/"VisualNovel"/"cache"/"translation-memory-v2.sqlite3"
        if not memory.is_file() or memory.stat().st_size<=0: raise RuntimeError("IA_VISUAL_NOVEL_REAL_MEMORY_NOT_PERSISTED")
        import sqlite3
        db=sqlite3.connect(memory.as_uri()+"?mode=ro", uri=True)
        try:
            rows=set(db.execute("SELECT source,original FROM translations"))
            if not {("en","Thank you for helping me."),("ja","こんにちは。元気ですか？")}.issubset(rows):
                raise RuntimeError("IA_VISUAL_NOVEL_REAL_MEMORY_MISSING_ROWS")
        finally:
            db.close()
        print("IA_VISUAL_NOVEL_REAL_LAUNCHER_SESSION_MEMORY_LIFECYCLE_PASS")

if __name__=="__main__": main()
