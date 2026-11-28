"""Run the actual production boot on an original synthetic 7.4.4 game.
No player data, network, OPUS executable or inference is needed for this gate.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

ASSETS=Path(__file__).resolve().parents[1]/"cmd"/"servidor"/"renpy_assets"
SCRIPT=r'''
define config.name = "IA RenPy Fix8 boot laboratory"
define config.save_directory = "IARenPyFix8BootLab"
define config.screen_width = 1280
define config.screen_height = 720
init 998 python hide:
    import sys
    import types
    import renpy as engine
    engine.config.sound=False
    # Reproduce a Python 2 title with an importable compatibility builtins.
    if sys.version_info[0]==2:
        import __builtin__ as native
        shim=types.ModuleType(b"builtins")
        shim.__dict__.update(native.__dict__)
        shim.__name__=b"builtins"
        shim.str=unicode
        sys.modules[b"builtins"]=shim
label main_menu:
    return
label start:
    python:
        import os
        import sys
        import renpy as engine
        try:
            assert str(engine.version_only)=="7.4.4.1439"
            mod=sys.modules.get("_ia_servidor_renpy_r1")
            assert mod is not None and mod.active_client is not None
            c=mod.active_client
            hud=c.hud
            assert hud is not None
            import time
            import weakref
            import __builtin__ as native_builtins
            native_class=engine.text.text.Text
            paints={}
            old_render=native_class.render
            def observe(instance,width,height,st,at):
                surface=old_render(instance,width,height,st,at)
                w,h=surface.get_size()
                if w>0 and h>0 and instance.get_layout() is not None:
                    paints[id(instance)]=(weakref.ref(instance),native_builtins.tuple(instance.text))
                return surface
            native_class.render=observe
            def painted(instance):
                item=paints.get(id(instance))
                return item is not None and item[0]() is instance and item[1]==native_builtins.tuple(instance.text)
            c.remember(u"Hello world",u"Hola mundo")
            assert c.first_view(u"Hello world",c.first_deadline())==u"Hola mundo"
            native=engine.text.text.Text(u"Hello world")
            assert list(native.text)==[u"Hola mundo"]
            # Native render is only legal inside an interaction. Exercise
            # the actual keyboard and top layer rather than calling render
            # directly from a script statement.
            import pygame
            api=engine.exports
            api.pause(.3,hard=True,with_none=False)
            assert not hud.expanded
            until=time.time()+5
            while (not hud.rows or not painted(hud.label)) and time.time()<until:
                api.pause(.12,hard=True,with_none=False)
            assert hud.rows and painted(hud.label), "Compact HUD was not rendered"
            assert all(type(t) is native_builtins.unicode for row in hud.rows for t in row.text)
            initial_count=c.snapshot()["discovered"]
            for row in hud.rows:row.set_text(row.text_parameter,substitute=False)
            assert c.snapshot()["discovered"]==initial_count
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_F10,mod=0,unicode=u"",repeat=False))
            api.pause(.4,hard=True,with_none=False)
            pygame.event.post(pygame.event.Event(pygame.KEYUP,key=pygame.K_F10,mod=0,unicode=u"",repeat=False))
            assert hud.expanded
            until=time.time()+5
            while (not hud.rows or not all(painted(row) for row in hud.rows)) and time.time()<until:
                api.pause(.12,hard=True,with_none=False)
            panel=hud.panel
            assert len(hud.rows)==len(hud.lines)>1
            assert list(panel.child.children)==list(hud.rows)
            assert panel.child.style.box_layout=="vertical"
            assert panel.style.xmaximum<=615
            assert all(painted(row) for row in hud.rows), "Expanded HUD was not rendered"
            assert all(type(t) is native_builtins.unicode for row in hud.rows for t in row.text)
            assert all(list(row.text)==[line] for row,line in zip(hud.rows,hud.lines))
            offsets=panel.child.offsets
            assert len(offsets)==len(hud.rows)
            assert all(offsets[i][1]<offsets[i+1][1] for i in range(len(offsets)-1))
            api.pause(.1,hard=True,with_none=False)
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_F10,mod=0,unicode=u"",repeat=False))
            api.pause(.4,hard=True,with_none=False)
            pygame.event.post(pygame.event.Event(pygame.KEYUP,key=pygame.K_F10,mod=0,unicode=u"",repeat=False))
            assert not hud.expanded and hud.lines==(u"IA Traductora | F10",)
            native_class.render=old_render
            with open(os.path.join(config.basedir,"fix8-native-ok.txt"),"wb") as f:
                f.write(b"FIX8_744_BOOT_VERTICAL_PASS")
        except Exception:
            import traceback
            with open(os.path.join(config.basedir,"fix8-native-error.txt"),"wb") as f:
                f.write(traceback.format_exc().encode("utf-8","backslashreplace"))
    $ renpy.quit()
    return
'''

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--sdk-root",type=Path,required=True)
    args=p.parse_args()
    exes=[x for x in args.sdk_root.rglob("renpy.exe") if (x.parent/"renpy").is_dir() and (x.parent/"lib").is_dir()]
    if len(exes)!=1:raise RuntimeError("Official SDK layout not unique")
    with tempfile.TemporaryDirectory(prefix="ia-renpy-fix8-",ignore_cleanup_errors=True) as d:
        root=Path(d);game=root/"game";game.mkdir()
        side=root/"IA Traductora RenPy";side.mkdir()
        hook=game/"ia_servidor_renpy";hook.mkdir()
        (game/"script.rpy").write_text(SCRIPT,encoding="utf-8")
        shutil.copyfile(ASSETS/"boot.rpy",hook/"boot.rpy")
        shutil.copyfile(ASSETS/"client.py",side/"client.py")
        sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
        (side/"owner-v1.json").write_text(json.dumps({"schema":"ia-servidor-renpy-v1","client_sha256":sha(side/"client.py"),"boot_sha256":sha(hook/"boot.rpy"),"profile":"modern","game_rel":"game"}),encoding="utf-8")
        env=os.environ.copy()
        env.update(RENPY_DISABLE_JOYSTICK="1",RENPY_SKIP_MAIN_MENU="1",RENPY_PERFORMANCE_TEST="0")
        env.pop("PYTHONUTF8",None);env.pop("PYTHONIOENCODING",None)
        proc=subprocess.Popen([str(exes[0]),str(root)],cwd=str(exes[0].parent),env=env)
        try:
            deadline=time.monotonic()+120
            while time.monotonic()<deadline:
                diag=side/"client-startup.txt"
                if diag.exists() and "IA_RENPY_BOOT_FALLO_" in diag.read_text(errors="replace"):
                    raise RuntimeError(diag.read_text(errors="replace"))
                for name in ("fix8-native-error.txt","traceback.txt","errors.txt"):
                    if (root/name).exists():raise RuntimeError((root/name).read_text(errors="replace"))
                ok=root/"fix8-native-ok.txt"
                if ok.exists() and ok.read_bytes()==b"FIX8_744_BOOT_VERTICAL_PASS":
                    assert "IA_RENPY_HOOKS_LISTOS" in diag.read_text(errors="replace")
                    print("FIX8_744_BOOT_VERTICAL_PASS",flush=True);return
                if proc.poll() is not None and proc.returncode!=0:raise RuntimeError("Native launcher failed")
                time.sleep(.25)
            raise RuntimeError("Native 7.4.4 boot/vertical HUD marker missing")
        finally:
            if proc.poll() is None:
                subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True)
                proc.wait(timeout=15)
if __name__=="__main__":
    main()
