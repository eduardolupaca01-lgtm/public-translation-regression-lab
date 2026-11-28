"""Actual Servidor.exe -> original Ren'Py 7.4.4 SDK EXE -> real OPUS.

All game resources are original synthetic laboratory content. No cache is seeded.
The passing native boot fixture supplies the exact keyboard and HUD assertions.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import time

from probe_renpy_fix8_boot import ASSETS, SCRIPT

SOURCE_BLOCK=r'''            c.remember(u"Hello world",u"Hola mundo")
            assert c.first_view(u"Hello world",c.first_deadline())==u"Hola mundo"
            native=engine.text.text.Text(u"Hello world")
            assert list(native.text)==[u"Hola mundo"]'''
REAL_BLOCK=r'''            import time
            import re
            import json
            import io
            api=engine.exports
            reopening=os.environ["IA_RENPY_FIX8_REOPEN"]=="1"
            pairs=[(u"Thank you for your help.",u"gracias|agradezco|ayuda|asistencia"),
                   (u"\u304a\u306f\u3088\u3046\u3054\u3056\u3044\u307e\u3059\u3002",u"buenos|buen|d\u00edas|d\u00eda|hola")]
            accepted={}
            for source,pattern in pairs:
                if reopening:
                    assert c.snapshot()["preloaded"]>0 and c.ready(source), "Persistent memory not loaded at boot"
                    waits=c.snapshot()["first_waits"]
                    assert c.first_view(source,c.first_deadline())==c.cache[source]
                    assert c.snapshot()["first_waits"]==waits, "Cached first view waited for worker"
                native=engine.text.text.Text(source,slow=False)
                api.show("ia_fix8_probe_text",what=native)
                try:
                    api.pause(.2,hard=True,with_none=False)
                    if reopening:
                        assert list(native.text)==[c.cache[source]], "Reopened native first display is not translated"
                    else:
                        c.prioritize_current([source])
                        until=time.time()+120
                        while list(native.text)==[source] and time.time()<until:
                            api.pause(.15,hard=True,with_none=False)
                    value=native.text[0]
                    assert len(native.text)==1 and value!=source and re.search(pattern,value,re.I), repr(value)
                    assert c.ready(source) and c.cache[source]==value
                    until=time.time()+10
                    while not painted(native) and time.time()<until:
                        api.pause(.12,hard=True,with_none=False)
                    assert painted(native), "Translated native Text was not rendered"
                    accepted[source]=value
                finally:
                    api.hide("ia_fix8_probe_text")
            if not reopening:
                assert c.connection is not None, "Worker did not connect"
                # Check the normal heartbeat snapshot, not a test-written cache.
                snapshot=os.path.join(config.basedir,"IA Traductora RenPy","prepared-cache-v1.jsonl")
                until=time.time()+60
                saved=False
                while time.time()<until:
                    try:
                        with io.open(snapshot,"r",encoding="utf-8") as inp:
                            header=json.loads(inp.readline())
                            records=dict(json.loads(line) for line in inp if line.strip())
                        saved=(header.get("schema")=="ia-renpy-prepared-v1" and all(records.get(s)==t for s,t in accepted.items()))
                    except (IOError,ValueError,TypeError):
                        saved=False
                    if saved:break
                    api.pause(.25,hard=True,with_none=False)
                assert saved, "Real OPUS translations were not saved during normal play"'''
SOURCE_MARKER=r'''                f.write(b"FIX8_744_BOOT_VERTICAL_PASS")'''
REAL_MARKER=r'''                f.write(b"FIX8_744_REAL_REOPEN_PASS" if reopening else b"FIX8_744_REAL_OPUS_VERTICAL_PASS")'''

def replace_exact(text, old, new):
    if text.count(old)!=1:
        raise RuntimeError("Native fixture changed; review Fix8 packaged contract")
    return text.replace(old,new,1)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def command(exe,*args):
    p=subprocess.run([str(exe),*map(str,args)],capture_output=True,timeout=240)
    if p.returncode:
        raise RuntimeError("Fix8 packaged installer operation failed: "+str(p.returncode))

def wait_sessions(side):
    deadline=time.monotonic()+90
    while time.monotonic()<deadline:
        if not list(side.glob("session-*.json")):
            return
        time.sleep(.25)
    raise RuntimeError("Fix8 worker session did not stop")

def launch(launcher,root,side,env,reopening):
    ok=root/"fix8-native-ok.txt"
    err=root/"fix8-native-error.txt"
    for p in (ok,err,root/"traceback.txt",root/"errors.txt"):
        if p.exists():p.unlink()
    diag=side/"client-startup.txt"
    # A new boot must publish its own startup receipt.
    if diag.exists():diag.unlink()
    mode=dict(env,IA_RENPY_FIX8_REOPEN="1" if reopening else "0")
    expected=b"FIX8_744_REAL_REOPEN_PASS" if reopening else b"FIX8_744_REAL_OPUS_VERTICAL_PASS"
    proc=subprocess.Popen([str(launcher)],cwd=root,env=mode)
    try:
        deadline=time.monotonic()+420
        while time.monotonic()<deadline:
            if diag.exists() and "IA_RENPY_BOOT_FALLO_" in diag.read_text(errors="replace"):
                raise RuntimeError(diag.read_text(errors="replace"))
            for p in (err,root/"traceback.txt",root/"errors.txt"):
                if p.exists():raise RuntimeError(p.read_text("utf-8",errors="replace")[-12000:])
            if ok.exists() and ok.read_bytes()==expected:
                status=diag.read_text("ascii")
                assert "IA_RENPY_HOOKS_LISTOS" in status and "RENPY_VERSION=7.4.4.1439" in status
                if not reopening:
                    assert "IA_RENPY_MOTOR_CONECTADO" in status
                try:proc.wait(timeout=20)
                except subprocess.TimeoutExpired:pass
                print(expected.decode("ascii"),flush=True)
                break
            if proc.poll() not in (None,0):raise RuntimeError("Native original EXE failed")
            time.sleep(.25)
        else:
            raise RuntimeError("Missing Fix8 real native acceptance marker")
    finally:
        if proc.poll() is None:
            subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True)
            proc.wait(timeout=15)
    wait_sessions(side)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--sdk-root",type=Path,required=True)
    p.add_argument("--servidor",type=Path,required=True)
    args=p.parse_args()
    exe=args.servidor.resolve()
    if not exe.is_file():raise RuntimeError("New Servidor.exe missing")
    candidates=[x for x in args.sdk_root.rglob("renpy.exe") if (x.parent/"renpy").is_dir() and (x.parent/"lib").is_dir()]
    if len(candidates)!=1:raise RuntimeError("Official 7.4.4 SDK layout not unique")
    script=replace_exact(replace_exact(SCRIPT,SOURCE_BLOCK,REAL_BLOCK),SOURCE_MARKER,REAL_MARKER)
    script=replace_exact(script,'define config.save_directory = "IARenPyFix8BootLab"','define config.save_directory = "IARenPyFix8PackagedLab"')
    with tempfile.TemporaryDirectory(prefix="ia-renpy-744-real-",ignore_cleanup_errors=True) as folder:
        root=Path(folder)/"Game Copy";root.mkdir()
        sdk=candidates[0].parent
        for name in ("renpy","lib"):shutil.copytree(sdk/name,root/name)
        for name in ("renpy.exe","renpy.py"):shutil.copy2(sdk/name,root/name)
        launcher=root/"renpy.exe"
        game=root/"game";game.mkdir()
        original=game/"script.rpy";original.write_text(script,encoding="utf-8")
        saves=game/"saves";saves.mkdir()
        sentinel=saves/"ia-preserve.bin";sentinel.write_bytes(b"original-synthetic-save")
        before={path:sha(path) for path in (launcher,root/"renpy.py",original,sentinel)}
        side=root/"IA Traductora RenPy";hook=game/"ia_servidor_renpy"/"boot.rpy"
        command(exe,"--renpy-inspect","--game",launcher)
        command(exe,"--renpy-install","--game",launcher)
        receipt=json.loads((side/"owner-v1.json").read_text("utf-8"))
        assert receipt["profile"]=="modern"
        assert sha(side/"client.py")==sha(ASSETS/"client.py")==receipt["client_sha256"]
        assert sha(hook)==sha(ASSETS/"boot.rpy")==receipt["boot_sha256"]
        for name in ("client-startup.txt","memory-v1.sqlite3","prepared-cache-v1.jsonl"):
            if (side/name).exists():raise RuntimeError("Install unexpectedly started client or seeded memory")
        assert not list(side.glob("session-*.json"))
        env=os.environ.copy()
        env.update(RENPY_DISABLE_JOYSTICK="1",RENPY_SKIP_MAIN_MENU="1",RENPY_PERFORMANCE_TEST="0")
        env.pop("PYTHONUTF8",None);env.pop("PYTHONIOENCODING",None)
        launch(launcher,root,side,env,False)
        dbpath=side/"memory-v1.sqlite3"
        if not dbpath.is_file():raise RuntimeError("Persistent OPUS database missing")
        with sqlite3.connect(dbpath) as db:
            for source in ("Thank you for your help.","\u304a\u306f\u3088\u3046\u3054\u3056\u3044\u307e\u3059\u3002"):
                rows=db.execute("SELECT output FROM memory WHERE original=?",(source,)).fetchall()
                assert rows and any(out!=source for out, in rows), "Real OPUS memory row absent"
        launch(launcher,root,side,env,True)
        assert all(sha(path)==digest for path,digest in before.items())
        command(exe,"--renpy-recover","--game",launcher)
        assert not hook.parent.exists(), "Recovery left active boot"
        assert all(sha(path)==digest for path,digest in before.items())
        assert dbpath.is_file() and (side/"prepared-cache-v1.jsonl").is_file()
        print("FIX8_744_PACKAGED_OPUS_F10_MEMORY_RESTORE_PASS",flush=True)

if __name__=="__main__":
    main()
