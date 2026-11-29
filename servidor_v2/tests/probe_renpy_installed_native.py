"""Exact reported Ren'Py 7.3.2.320, actual installed boot, original EXE.
Preflight: original archive-only fixture and real hook initialization.
Final acceptance: genuine packaged OPUS via the game process itself.
No player files, no game-specific substitutions or seeded translations.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pickle
import shutil
import subprocess
import tempfile
import time
import zlib

ASSETS=Path(__file__).resolve().parents[1]/"cmd/servidor/renpy_assets"
SIDE="IA Traductora RenPy"
SCRIPT=r'''
define config.name = "Servidor R45 Native 7.3.2 Probe"
define config.save_directory = "ServidorR45Native732Lab"
define config.sound = False

screen main_menu():
    tag menu
    textbutton "New Game" id "ia_native_start" action Start() xalign .5 yalign .7

label main_menu:
    python:
        import os
        import sys
        import time
        import traceback
        try:
            import renpy as engine
            import pygame
            mod=sys.modules.get("_ia_servidor_renpy_r1")
            if mod is None or mod.active_client.hud is None:
                raise RuntimeError("Native HUD not installed in main menu")
            c=mod.active_client
            hud=c.hud
            api=engine.exports
            api.show_screen("main_menu")
            # A real title uses _enter_menu(), which suppresses ordinary
            # overlays. Do not change that native game state in this test.
            if not engine.store.suppress_overlay:
                raise RuntimeError("Native main-menu overlay suppression not exercised")
            api.pause(.3,hard=True,with_none=False)
            scenes=engine.game.context().scene_lists
            if not hud.title or hud.label is not None or hud.lines:
                raise RuntimeError("Idle title unexpectedly displayed unsolicited progress")
            if hud.layer not in engine.config.top_layers or hud.layer not in engine.config.transient_layers:
                raise RuntimeError("HUD not on isolated transient top layer")
            # The actual rollback copy must drop the HUD and its client
            # references, without changing any existing scene layers.
            copied=engine.game.context().rollback_copy().scene_lists
            if copied.layers.get(hud.layer):
                raise RuntimeError("HUD leaked into rollback scene copy")
            if not engine.store.suppress_overlay:
                raise RuntimeError("HUD changed original overlay suppression")
            pending=c.snapshot()["pending"]
            if os.environ.get("IA_RENPY_EXPECT_PRELOADED")!="1" and pending<=0:
                raise RuntimeError("Title did not open while queue was active")
            def f10():
                pygame.event.post(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_F10,mod=0,unicode=u"",repeat=False))
                api.pause(.35,hard=True,with_none=False)
                pygame.event.post(pygame.event.Event(pygame.KEYUP,key=pygame.K_F10,mod=0,unicode=u"",repeat=False))
            f10()
            if not hud.expanded or not any("Pendientes:" in line for line in hud.lines) or hud.label is None or hud.label.get_layout() is None:
                raise RuntimeError("F10 did not open native diagnostic")
            f10()
            if hud.expanded or hud.lines or hud.label is not None:
                raise RuntimeError("F10 did not restore clean native title")
            with open(os.environ["IA_RENPY_NATIVE_TITLE_RESULT"],"wb") as report:
                report.write(("NATIVE_TITLE_F10_PASS "+str(pending)).encode("ascii"))
            gate=hud.gate
            if gate is None:raise RuntimeError("Native Start gate not installed")
            mode=os.environ["IA_RENPY_GATE_MODE"]
            # Call the genuine Start action while the native main_menu
            # screen is actually displayed. Its original control exception
            # transfers to gameplay after a second press or the deadline.
            action=engine.store.Start()
            action()
            if gate.pending is None:raise RuntimeError("Native Start returned without a gate or jump")
            if not 0<gate.info()["remaining"]<=25:
                raise RuntimeError("Initial wait not bounded")
            api.pause(.4,hard=True,with_none=False)
            if gate.pending is None:raise RuntimeError("Initial wait disappeared without native Start")
            if not any("Inicio:" in line for line in hud.lines) or not any("Nueva partida otra vez" in line for line in hud.lines) or hud.label is None or hud.label.get_layout() is None:
                raise RuntimeError("MV-style countdown missing in native title")
            if mode=="timeout":
                until=time.time()+30
                while time.time()<until:api.pause(.2,hard=True,with_none=False)
                raise RuntimeError("Initial wait did not automatically continue")
            else:
                action()
                raise RuntimeError("Second native Start did not continue")
        except engine.game.JumpOutException:
            raise
        except Exception:
            with open(os.environ["IA_RENPY_NATIVE_ERROR"],"wb") as report:
                report.write(traceback.format_exc().encode("utf-8","backslashreplace"))
    return

screen ia_unvisited_screen():
    text "Inventory is empty."
    if True:
        textbutton "Open settings" action NullAction()

label ia_inventory_only:
    $ renpy.notify("Quest completed.")
    "This archived dialogue is never played."
    "Thank you for your help."
    menu:
        "Open the archived door":
            "A second archived dialogue."
    return

label start:
    if not renpy.os.environ.get("IA_RENPY_NATIVE_MODE"):
        "Welcome to the village."
        "The sun rises above the mountains."
        "The journey begins at the old gate."
        "A familiar voice calls from the garden."
        "The morning breeze feels refreshing."
        "Your companion waits by the fountain."
        "The path leads to a quiet forest."
        "The lantern lights the entrance."
        "The bridge stretches across the river."
        "A letter lies on the wooden table."
        "A friendly traveler offers directions."
        "The shopkeeper opens the store."
        "The old tower stands in the distance."
        "The birds sing among the trees."
        "The first chapter begins here."
        "The door opens slowly."
    python:
        import os
        import sys
        import traceback
        import time
        import re
        import __builtin__ as py_builtins
        try:
            import renpy as engine
            module=sys.modules.get("_ia_servidor_renpy_r1")
            if module is None or getattr(module,"active_client",None) is None:
                raise RuntimeError("Installed boot did not activate")
            if not isinstance(module.__name__,py_builtins.str):
                raise RuntimeError("Boot did not use native interpreter module name")
            if str(engine.version_only)!="7.3.2.320":
                raise RuntimeError("Unexpected SDK version "+str(engine.version_only))
            native=engine.text.text.Text
            # The underlying 7.3.2 package exposes the native interaction
            # functions through exports rather than the script-store facade.
            api=engine.exports
            for method in ("show","hide","pause"):
                if not callable(getattr(api,method,None)):
                    raise RuntimeError("Native display API unavailable: "+method)
            def native_value(obj):
                value=obj.text
                if isinstance(value,(py_builtins.list,py_builtins.tuple)):
                    if len(value)!=1:raise RuntimeError("Unexpected native text sequence")
                    value=value[0]
                return value
            def publish_render_evidence(marker):
                # Unlike Ren'Py's buffered log, this fixture-owned receipt is
                # closed and published atomically after all display checks.
                path=os.environ["IA_RENPY_NATIVE_RENDER_RESULT"]
                temp=path+".tmp"
                with open(temp,"wb") as report:
                    report.write(marker.encode("ascii"))
                    report.flush()
                    os.fsync(report.fileno())
                os.rename(temp,path)
            def present_and_refresh(obj,original,deliver=None):
                # Observe the real render call rather than get_layout after
                # another interaction: 7.3.2 text_tick rotates layout caches.
                # No test-triggered redraw, no synthetic render or layout.
                paints=[]
                old_render=native.render
                def observe(instance,width,height,st,at):
                    surface=old_render(instance,width,height,st,at)
                    if instance is obj:
                        w,h=surface.get_size()
                        if w>0 and h>0 and instance.get_layout() is not None:
                            paints.append(native_value(instance))
                    return surface
                native.render=observe
                try:
                    api.show("ia_probe_text",what=obj)
                    until=time.time()+5
                    while not paints and time.time()<until:
                        api.pause(.12,hard=True,with_none=False)
                    if not paints:raise RuntimeError("Native Text was not rendered")
                    if deliver is not None:
                        if native_value(obj)!=original or original not in paints:
                            raise RuntimeError("Unexpected prepared value in cold fixture")
                        deliver()
                    until=time.time()+90
                    while time.time()<until:
                        value=native_value(obj)
                        if value!=original and value in paints:return value
                        api.pause(.12,hard=True,with_none=False)
                    value=native_value(obj)
                    if value==original:
                        raise RuntimeError("Native periodic text refresh did not apply result")
                    raise RuntimeError("Translated native Text was not rendered; actual paints="+repr(paints[-8:])+"; current="+repr(value))
                finally:
                    native.render=old_render
                    api.hide("ia_probe_text")
            if getattr(native.set_text,"__module__","")!=module.__name__:
                raise RuntimeError("Native Text hook missing")
            if not engine.config.say_menu_text_filter:
                raise RuntimeError("Say/menu hook missing")
            mode=os.environ["IA_RENPY_NATIVE_MODE"]
            c=module.active_client
            gate=c.hud.gate
            gate_mode=os.environ["IA_RENPY_GATE_MODE"]
            if gate is None or gate.pending is not None:
                raise RuntimeError("Native Start gate remained active in gameplay")
            if mode=="preflight":
                wanted="TIMEOUT" if gate_mode=="timeout" else "SKIP"
                if gate.last_reason!=wanted:
                    raise RuntimeError("Wrong native Start continuation: "+gate.last_reason)
                if wanted=="TIMEOUT" and not 24.5<=gate.last_elapsed<=27.5:
                    raise RuntimeError("Wrong native Start timeout duration: "+repr(gate.last_elapsed))
                if wanted=="SKIP" and gate.last_elapsed>=25:
                    raise RuntimeError("Second selection did not bypass wait")
                if c.snapshot()["pending"]<=0:
                    raise RuntimeError("Gameplay waited for whole inventory")
            elif gate.last_reason not in ("READY","SKIP","TIMEOUT"):
                raise RuntimeError("Unexpected native Start continuation: "+gate.last_reason)
            with open(os.environ["IA_RENPY_NATIVE_GATE_RESULT"],"wb") as report:
                report.write(("NATIVE_START_GATE_"+gate.last_reason+"_PASS "+str(c.snapshot()["pending"])).encode("ascii"))
            expected_inventory=(u"This archived dialogue is never played.",u"Open the archived door",u"A second archived dialogue.",u"Inventory is empty.",u"Open settings",u"Quest completed.")
            if not c.snapshot()["scan_complete"] or not all(s in c.seen for s in expected_inventory):
                raise RuntimeError("Native inventory did not discover archived dialogue, screen and notification: "+repr([s for s in expected_inventory if s not in c.seen]))
            if c.snapshot()["scan"]["archived_scripts"]<1:
                raise RuntimeError("Native archive inventory not recorded")
            if mode=="preflight":
                # Actual native constructors while no worker binary exists.
                begin=time.time()
                for i in range(200):
                    native(u"Cold undiscovered display text %d."%i)
                if time.time()-begin>2.0:
                    raise RuntimeError("Native constructors blocked without worker")
                # Detect actual display API/callback problems before spending
                # time packaging the real models.
                cold=u"Cold native text "+u"awaiting translation."
                translated=u"Texto nativo listo."
                obj=native(cold,slow=False)
                if native_value(obj)!=cold or not c.waiting(cold):
                    raise RuntimeError("Cold native refresh fixture not queued")
                value=present_and_refresh(obj,cold,lambda:c.remember(cold,translated))
                if value!=translated:
                    raise RuntimeError("Native periodic refresh returned wrong text")
                publish_render_evidence("NATIVE_PREBUILD_RENDER_AND_PERIODIC_REFRESH_PASS")
            # Gameplay starts from the title even with unfinished inventory.
            api.pause(.25,hard=True,with_none=False)
            if c.hud.title or c.hud.lines!=(u"IA Traductora | F10",):
                raise RuntimeError("Compact gameplay HUD missing")
            # Real native slicing reproducer: a longer translation arrives
            # after offsets exist. Protect the original until its next line.
            old=u"{color=#f00}Nurse?{/color}"
            expected=u"{color=#f00}La enfermera esta aqui?{/color}"
            if mode=="real":old=u"{color=#f00}Where is the nurse?{/color}"
            obj=native(old,slow=False)
            initial=native_value(obj)
            obj.start=0;obj.end=len(initial);obj.update()
            api.show("ia_sliced_probe",what=obj)
            try:
                api.pause(.12,hard=True,with_none=False)
                if obj.get_layout() is None:raise RuntimeError("Original sliced text did not render")
                if mode=="preflight":
                    c.remember(old,expected)
                    try:obj.tokenize([u"{color=#f00}Text{/c"])
                    except Exception as exc:
                        if "Open text tag" not in str(exc):raise
                    else:raise RuntimeError("Native parser did not reproduce open-tag failure")
                else:
                    until=time.time()+90
                    while not c.ready(old) and time.time()<until:api.pause(.1,hard=True,with_none=False)
                    if not c.ready(old):raise RuntimeError("Real styled dialogue not translated")
                    expected=c.cache[old]
                api.pause(.5,hard=True,with_none=False)
                if native_value(obj)!=initial or obj.start!=0 or obj.end!=len(initial):
                    raise RuntimeError("Displayed sliced dialogue changed after cache arrival")
                # update() kills the native layout but does not invalidate
                # an already cached display render. Request a real redraw.
                obj.update()
                engine.display.render.redraw(obj,0)
                until=time.time()+3
                while obj.get_layout() is None and time.time()<until:
                    api.pause(.12,hard=True,with_none=False)
                if obj.get_layout() is None:raise RuntimeError("Frozen sliced text did not render")
                replacement=native(initial,slow=False,replaces=obj)
                if native_value(replacement)!=initial or replacement.end!=obj.end:
                    raise RuntimeError("Replacement inherited stale offsets with changed text")
                replacement.update()
            finally:api.hide("ia_sliced_probe")
            full=engine.config.say_menu_text_filter(old)
            if full!=expected or module.control_signature(full)!=module.control_signature(old):
                raise RuntimeError("Early full dialogue translation or controls lost")
            shown=[]
            def show_line(who,what):
                text=native(what,slow=False)
                shown.append(text);return text
            engine.character.display_say(None,full,show_line,False,False,False,None,None,"nestled",True,{},False,[], "say")
            if not shown or native_value(shown[-1])!=full or shown[-1].end!=len(full):
                raise RuntimeError("Native Character offsets did not use complete accepted text")
            if mode=="preflight":
                race=u"{b}First line.{w}Next line.{/b}"
                translated=u"{b}Primera frase larga.{w}Segunda frase.{/b}"
                def deliver_during_show(who,what):
                    c.remember(race,translated)
                    return show_line(who,what)
                engine.character.display_say(None,race,deliver_during_show,False,False,False,None,None,"nestled",True,{},False,[], "say")
                if native_value(shown[-1])!=race or shown[-1].end!=len(race):
                    raise RuntimeError("Late cache race changed native dialogue")
                if engine.config.say_menu_text_filter(race)!=translated:
                    raise RuntimeError("Complete paused dialogue not available on replay")
            with open(os.environ["IA_RENPY_NATIVE_DIALOGUE_RESULT"],"wb") as report:
                report.write(b"NATIVE_SLICED_DIALOGUE_AND_TAGS_PASS")
            # Genuine Character.__call__ and display_say. No replay,
            # backtracking, or waiting in Text.set_text. Cold strings are
            # deliberately absent from the source inventory.
            import threading
            import pygame
            if mode=="real":
                until=time.time()+90
                while not c.connection and time.time()<until:api.pause(.1,hard=True,with_none=False)
                if not c.connection:raise RuntimeError("Motor unavailable for first-view test")
            first_cases=[(u"Good morning, "+u"my friend.",u"Buenos dias, amigo.",u"buen|d.+" ),
                         (u"Where is the "+u"train station?",u"Donde esta la estacion?",u"estaci"),
                         (u"{color=#f00}Thank you "+u"very much.{/color}",u"{color=#f00}Muchas gracias.{/color}",u"gracias")]
            def native_character_once(source,expected,pattern):
                shown=[];posted=[False];started=time.time();timer=None
                def show_first(who,what,**kw):
                    obj=native(what,slow=False)
                    shown.append((what,obj))
                    api.show("ia_first_dialogue",what=obj)
                    return obj
                def finish_first():
                    if posted[0]:return
                    if (shown and shown[-1][1].get_layout() is not None) or time.time()-started>8:
                        posted[0]=True
                        pygame.event.post(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_RETURN,mod=0,unicode=u"",repeat=False))
                # In a real reopen the result may already exist. In the
                # first launch/preflight the test must start from cold memory.
                if os.environ.get("IA_RENPY_EXPECT_PRELOADED")!="1" and c.ready(source):
                    raise RuntimeError("First-view fixture unexpectedly warm")
                if mode=="preflight":
                    timer=threading.Timer(.08,lambda:c.remember(source,expected));timer.start()
                engine.config.periodic_callbacks.append(finish_first)
                try:
                    speaker=engine.character.Character(None,show_function=show_first,slow=False,afm=False,ctc=None,ctc_pause=None)
                    speaker(source,interact=True,_call_done=False,_with_none=False)
                finally:
                    engine.config.periodic_callbacks.remove(finish_first)
                    api.hide("ia_first_dialogue")
                    if timer is not None:timer.join(2)
                    pygame.event.post(pygame.event.Event(pygame.KEYUP,key=pygame.K_RETURN,mod=0,unicode=u"",repeat=False))
                if not shown or len(shown)!=1:
                    raise RuntimeError("Dialogue was not presented exactly once")
                value,obj=shown[0]
                if value==source or not re.search(pattern,value,re.I) or module.control_signature(value)!=module.control_signature(source):
                    raise RuntimeError("First native dialogue remained untranslated: "+repr(value))
                if native_value(obj)!=value or obj.end!=len(value):
                    raise RuntimeError("First-view native offsets not calculated from accepted complete text")
            for source,expected,pattern in first_cases:native_character_once(source,expected,pattern)
            # Force a result to arrive only after the actual native dialogue
            # begins. It must render a separate complete translation on the
            # SAME presentation, with the original object's offsets intact.
            if mode=="preflight":
                late=u"A message with "+u"a delayed answer."
                translated=u"Un mensaje con una respuesta tardia."
                seen=[];posted=[False];before=c.snapshot()["late_applied"];started=time.time()
                def late_show(who,what):
                    obj=native(what,slow=False);seen.append(obj)
                    api.show("ia_late_dialogue",what=obj)
                    return obj
                timer=threading.Timer(.7,lambda:c.remember(late,translated));timer.start()
                def finish_late():
                    if posted[0]:return
                    if c.snapshot()["late_applied"]>before or time.time()-started>6:
                        posted[0]=True
                        pygame.event.post(pygame.event.Event(pygame.KEYDOWN,key=pygame.K_RETURN,mod=0,unicode=u"",repeat=False))
                engine.config.periodic_callbacks.append(finish_late)
                try:
                    engine.character.display_say(None,late,late_show,True,False,False,None,None,"nestled",True,{},False,[],"say",checkpoint=False)
                finally:
                    engine.config.periodic_callbacks.remove(finish_late)
                    timer.join(2);api.hide("ia_late_dialogue")
                    pygame.event.post(pygame.event.Event(pygame.KEYUP,key=pygame.K_RETURN,mod=0,unicode=u"",repeat=False))
                if len(seen)!=1 or native_value(seen[0])!=late or seen[0].end!=len(late):
                    raise RuntimeError("Late visual translation mutated native dialogue")
                if c.snapshot()["late_applied"]!=before+1:
                    raise RuntimeError("Late translation never rendered in the same native dialogue")
            with open(os.environ["IA_RENPY_NATIVE_FIRST_VIEW_RESULT"],"wb") as report:
                report.write(b"NATIVE_FIRST_VIEW_WITHOUT_REPLAY_PASS")
            if mode=="real":
                reopening=os.environ.get("IA_RENPY_EXPECT_PRELOADED")=="1"
                source=u"Thank you for your help."
                if reopening:
                    first=native(source)
                    cached=c.cache.get(source)
                    if c.snapshot()["preloaded"]<1 or not cached or native_value(first)!=cached or not re.search(u"gracias|agradezco|ayuda|asistencia",native_value(first),re.I):
                        raise RuntimeError("Persisted dialogue unavailable at reopen")
                else:
                    # Unvisited archived dialogue is translated by the scan,
                    # never by calling a text constructor from this fixture.
                    until=time.time()+150
                    while not c.ready(source) and time.time()<until:
                        api.pause(.2,hard=True,with_none=False)
                    if not c.ready(source):
                        raise RuntimeError("Archived dialogue not translated by background inventory")
                deadline=time.time()+90
                # Observe the production automatic startup, without calling
                # get_session() to start or reconnect it from the test.
                while time.time()<deadline and not c.connection:
                    time.sleep(.25)
                if not c.connection:
                    raise RuntimeError("Packaged worker did not connect automatically")
                # No separate desktop window is part of the protocol.
                import ctypes
                user=ctypes.WinDLL("user32",use_last_error=True)
                user.FindWindowW.argtypes=[ctypes.c_wchar_p,ctypes.c_wchar_p]
                user.FindWindowW.restype=ctypes.c_void_p
                if user.FindWindowW(None,u"IA Traductora - Ren'Py"):
                    raise RuntimeError("Unexpected external IA Traductora window")
                pairs=[(u"Thank you for your help.",u"gracias|agradezco|ayuda|asistencia"),
                       (u"\u304a\u306f\u3088\u3046\u3054\u3056\u3044\u307e\u3059\u3002",u"buenos|buen|d\u00edas|d\u00eda|hola"),
                       (u'{b}"Thank you for your help."{/b}',u"gracias|agradezco|ayuda|asistencia")]
                cold_count=0
                for original,pattern in pairs:
                    begin=time.time()
                    displayable=native(original,slow=False)
                    if time.time()-begin>.25:
                        raise RuntimeError("Native text constructor waited on translation")
                    if native_value(displayable)==original:cold_count+=1
                    value=present_and_refresh(displayable,original)
                    if value==original or not re.search(pattern,value,re.I):
                        raise RuntimeError("Native text was not translated: "+repr(value))
                    if "{" in original and ("{b}" not in value or "{/b}" not in value or value.count('"')!=2):
                        raise RuntimeError("Formatting/quotes lost")
                if not reopening and not cold_count:
                    raise RuntimeError("No previously unprepared dynamic text exercised real periodic refresh")
                publish_render_evidence("NATIVE_REAL_RENDER_AND_PERIODIC_REFRESH_PASS")
                source=u"Thank you for your help."
                target=engine.config.say_menu_text_filter(source)
                if target==source or not re.search(u"gracias|agradezco|ayuda|asistencia",target,re.I):
                    raise RuntimeError("Say/menu filter did not translate")
                from renpy.display.behavior import Input
                if Input(default=source).content!=source:
                    raise RuntimeError("Player input modified")
                if not reopening:
                    until=time.time()+180
                    while time.time()<until:
                        p=c.snapshot()
                        if p["pending"]==0 and p["snapshot_current"]:break
                        api.pause(.2,hard=True,with_none=False)
                    p=c.snapshot()
                    if p["pending"] or not p["snapshot_current"] or p["transport_failed"]:
                        raise RuntimeError("Background queue/snapshot incomplete or stale: "+repr(p))
            report=open(os.environ["IA_RENPY_NATIVE_RESULT"],"wb")
            try:report.write(("NATIVE_INSTALLED_732_"+mode.upper()+"_OK").encode("ascii"))
            finally:report.close()
        except Exception:
            report=open(os.environ["IA_RENPY_NATIVE_ERROR"],"wb")
            try:report.write(traceback.format_exc().encode("utf-8","backslashreplace"))
            finally:report.close()
    $ renpy.quit()
    return
'''
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def archive(path,name,content):
    # Original synthetic data only. Official RPA-3.0 format with two-item
    # index tuples; the native SDK owns loading the compiled .rpyc.
    key=0x12345678
    head=("RPA-3.0 %016x %08x\n"%(0,key)).encode("ascii")
    index={name:[(len(head)^key,len(content)^key)]}
    head=("RPA-3.0 %016x %08x\n"%(len(head)+len(content),key)).encode("ascii")
    path.write_bytes(head+content+zlib.compress(pickle.dumps(index,protocol=2)))

def command(exe,*args):
    p=subprocess.run([str(exe),*map(str,args)],capture_output=True,timeout=180)
    if p.returncode:raise RuntimeError("Installer/SDK command failed: "+str(p.returncode)+" "+p.stderr.decode("utf-8","replace")[-1500:])

def diagnostics(root,result):
    for path in [result/"error.txt",result/"render-result.txt",root/"traceback.txt",root/"errors.txt",root/"log.txt",root/SIDE/"client-startup.txt",root/SIDE/"worker-startup.json",root/SIDE/"status.json",root/SIDE/"client-progress.json",root/SIDE/"window-status.json"]:
        if path.is_file():print(path.name,path.read_text("utf-8-sig",errors="replace")[-12000:],flush=True)

def verify_render_evidence(result,real):
    expected="NATIVE_REAL_RENDER_AND_PERIODIC_REFRESH_PASS" if real else "NATIVE_PREBUILD_RENDER_AND_PERIODIC_REFRESH_PASS"
    path=result/"render-result.txt"
    if not path.is_file() or path.stat().st_size!=len(expected):
        raise RuntimeError("Missing actual native render/refresh evidence")
    if path.read_text("ascii")!=expected:
        raise RuntimeError("Incorrect native render/refresh evidence for this mode")
    return expected

def wait_marker(proc,root,result,expected,seconds=180):
    deadline=time.monotonic()+seconds
    try:
        while time.monotonic()<deadline:
            if (result/"error.txt").is_file() or (root/"traceback.txt").is_file() or (root/"errors.txt").is_file():
                diagnostics(root,result);raise RuntimeError("Actual native boot failed")
            p=result/"result.txt"
            if p.is_file() and p.read_text("ascii")==expected:
                print(expected,flush=True)
                try:proc.wait(timeout=15)
                except subprocess.TimeoutExpired:pass
                return
            if proc.poll() not in (None,0):break
            time.sleep(.25)
        diagnostics(root,result);raise RuntimeError("Native installed hook result missing")
    finally:
        if proc.poll() is None:
            subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True)
            proc.wait(timeout=15)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--sdk-root",type=Path,required=True)
    parser.add_argument("--servidor",type=Path)
    args=parser.parse_args()
    candidates=[p for p in args.sdk_root.rglob("renpy.exe") if (p.parent/"renpy").is_dir() and (p.parent/"lib").is_dir()]
    if len(candidates)!=1:raise RuntimeError("Official 7.3.2 SDK layout not unique")
    with tempfile.TemporaryDirectory(prefix="ia-renpy-732-",ignore_cleanup_errors=True) as folder:
        base=Path(folder);root=base/"Game Copy";root.mkdir()
        sdk=candidates[0].parent
        for name in ("renpy","lib"):shutil.copytree(sdk/name,root/name)
        for name in ("renpy.exe","renpy.py"):shutil.copy2(sdk/name,root/name)
        launcher=root/"renpy.exe"
        game=root/"game";game.mkdir()
        original=game/"script.rpy";original.write_text(SCRIPT,encoding="ascii")
        env=os.environ.copy()
        for k in ("PYTHONUTF8","PYTHONIOENCODING"):env.pop(k,None)
        env.pop("RENPY_SKIP_MAIN_MENU",None)
        # Exact 7.3.2 CI renderer workaround; applies to this temporary
        # fixture only. No production environment or game config is changed.
        env.update(RENPY_DISABLE_JOYSTICK="1",RENPY_PERFORMANCE_TEST="0",RENPY_RENDERER="sw")
        # Compile using the SDK itself. No injected or reconstructed game AST.
        proc=subprocess.Popen([str(launcher),str(root),"compile"],cwd=root,env=env)
        try:
            if proc.wait(timeout=90)!=0:raise RuntimeError("SDK compile failed")
        finally:
            if proc.poll() is None:
                subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True)
        compiled=game/"script.rpyc"
        end=time.monotonic()+30
        while not compiled.is_file() and time.monotonic()<end:time.sleep(.25)
        if not compiled.is_file():raise RuntimeError("No compiled original fixture")
        # Allow the delegated interpreter to close all source/cache handles.
        time.sleep(2)
        archive(game/"archive.rpa","script.rpyc",compiled.read_bytes())
        original.unlink();compiled.unlink()
        for n in range(4):archive(game/("data%d.rpa"%n),"fixture%d.txt"%n,b"synthetic resource")
        if list(game.rglob("*.rpy")) or list(game.rglob("*.rpyc")):raise RuntimeError("Fixture is not archive-only")
        saves=game/"saves";saves.mkdir(exist_ok=True)
        sentinel=saves/"ia-preserve.bin";sentinel.write_bytes(b"original-save-fixture")
        before={p:sha(p) for p in list(game.glob("*.rpa"))+[launcher,sentinel]}
        side=root/SIDE
        hook=game/"ia_servidor_renpy"/"boot.rpy"
        if args.servidor:
            command(args.servidor,"--renpy-inspect","--game",launcher)
            command(args.servidor,"--renpy-install","--game",launcher)
            mode="real"
        else:
            # Source preflight checks the authentic boot loader and native hooks
            # without pretending the absent OPUS worker translates.
            side.mkdir()
            shutil.copyfile(ASSETS/"client.py",side/"client.py")
            hook.parent.mkdir()
            shutil.copyfile(ASSETS/"boot.rpy",hook)
            (side/"owner-v1.json").write_text(json.dumps({"schema":"ia-servidor-renpy-v1","client_sha256":sha(side/"client.py"),"boot_sha256":sha(hook),"profile":"modern","game_rel":"game"}),encoding="utf-8")
            mode="preflight"
        # Installation alone must leave the game and worker unopened.
        for name in ("prepare-request.json","client-progress.json","memory-v1.sqlite3","window-status.json"):
            if (side/name).exists():raise RuntimeError("Installer started game or worker: "+name)
        if list(side.glob("session-*.json")):raise RuntimeError("Installer started a session")
        print("NATIVE_INSTALL_ONLY_PASS",flush=True)
        def launch_and_verify(reopen=False,gate_mode="skip"):
            result=base/("reopen-results" if reopen else "timeout-results" if gate_mode=="timeout" else "results");result.mkdir()
            run_env=dict(env,IA_RENPY_NATIVE_MODE=mode,
                       IA_RENPY_GATE_MODE=gate_mode,IA_RENPY_EXPECT_PRELOADED="1" if reopen else "0",
                       IA_RENPY_NATIVE_GATE_RESULT=str(result/"gate-result.txt"),
                       IA_RENPY_NATIVE_DIALOGUE_RESULT=str(result/"dialogue-result.txt"),
                       IA_RENPY_NATIVE_FIRST_VIEW_RESULT=str(result/"first-view-result.txt"),
                       IA_RENPY_NATIVE_RESULT=str(result/"result.txt"),
                       IA_RENPY_NATIVE_ERROR=str(result/"error.txt"),
                       IA_RENPY_NATIVE_TITLE_RESULT=str(result/"title-result.txt"),
                       IA_RENPY_NATIVE_RENDER_RESULT=str(result/"render-result.txt"))
            # Exactly as the user opens the game: original EXE, no arguments.
            proc=subprocess.Popen([str(launcher)],cwd=root,env=run_env)
            wait_marker(proc,root,result,"NATIVE_INSTALLED_732_"+mode.upper()+"_OK",420)
            title=(result/"title-result.txt").read_text("ascii")
            if not title.startswith("NATIVE_TITLE_F10_PASS "):
                raise RuntimeError("Missing actual native title/F10 evidence")
            print(title,flush=True)
            gate_result=(result/"gate-result.txt").read_text("ascii")
            if not args.servidor:
                expected="NATIVE_START_GATE_TIMEOUT_PASS " if gate_mode=="timeout" else "NATIVE_START_GATE_SKIP_PASS "
                if not gate_result.startswith(expected) or int(gate_result.split()[-1])<=0:
                    raise RuntimeError("Missing native bounded wait/skip evidence: "+gate_result)
            elif not gate_result.startswith(("NATIVE_START_GATE_READY_PASS ","NATIVE_START_GATE_SKIP_PASS ","NATIVE_START_GATE_TIMEOUT_PASS ")):
                raise RuntimeError("Missing real native Start evidence: "+gate_result)
            print(gate_result,flush=True)
            if (result/"dialogue-result.txt").read_bytes()!=b"NATIVE_SLICED_DIALOGUE_AND_TAGS_PASS":
                raise RuntimeError("Missing native sliced-dialogue regression evidence")
            print("NATIVE_SLICED_DIALOGUE_AND_TAGS_PASS",flush=True)
            if (result/"first-view-result.txt").read_bytes()!=b"NATIVE_FIRST_VIEW_WITHOUT_REPLAY_PASS":
                raise RuntimeError("Missing actual first-view dialogue evidence")
            print("NATIVE_FIRST_VIEW_WITHOUT_REPLAY_PASS",flush=True)
            status=(side/"client-startup.txt").read_text("ascii")
            if "IA_RENPY_HOOKS_LISTOS" not in status or "RENPY_VERSION=7.3.2.320" not in status:
                raise RuntimeError("Missing production boot diagnostics")
            try:render_marker=verify_render_evidence(result,bool(args.servidor))
            except (RuntimeError,OSError,UnicodeError):
                diagnostics(root,result);raise
            print(render_marker,flush=True)
            if any(sha(p)!=v for p,v in before.items()):raise RuntimeError("Original archive/launcher/save changed")
            if args.servidor:
                if "IA_RENPY_MOTOR_CONECTADO" not in status:raise RuntimeError("Missing real connection diagnostic")
                if (side/"window-status.json").exists():raise RuntimeError("External progress window was started")
                if not (side/"memory-v1.sqlite3").is_file():raise RuntimeError("Missing real translation memory")
                progress=json.loads((side/"client-progress.json").read_text("utf-8"))
                if not progress["scan_complete"] or progress["inventory"]<6 or progress["discovered"]<6:
                    raise RuntimeError("Missing real native scan/progress evidence")
                end=time.monotonic()+90
                while list(side.glob("session-*.json")) and time.monotonic()<end:time.sleep(.25)
                if list(side.glob("session-*.json")):raise RuntimeError("Worker did not stop")
        launch_and_verify()
        if not args.servidor:
            launch_and_verify(gate_mode="timeout")
        if args.servidor:
            import sqlite3
            source="Thank you for your help."
            owner=json.loads((side/"owner-v1.json").read_text("utf-8"))
            model={n:h for n,h in owner["engine_sha256"].items() if n.startswith(("models/opus_en_es/","models/opus_ja_es/"))}
            identity=hashlib.sha256(("surface-v2-models:"+json.dumps(model,sort_keys=True)).encode("utf-8")).hexdigest()
            with sqlite3.connect(side/"memory-v1.sqlite3") as db:
                rows=db.execute("SELECT output FROM memory WHERE model=? AND original=?",(identity,source)).fetchall()
                if len(rows)!=1 or rows[0][0]==source:
                    raise RuntimeError("Unvisited archived dialogue missing in persistent memory")
                expected=rows[0][0]
            snapshot=side/"prepared-cache-v1.jsonl"
            if not snapshot.is_file() or snapshot.stat().st_size>32*1024*1024:
                raise RuntimeError("Normal-play snapshot missing or oversized")
            with snapshot.open("r",encoding="utf-8") as inp:
                header=json.loads(inp.readline())
                if header.get("schema")!="ia-renpy-prepared-v1" or header.get("model")!=identity:
                    raise RuntimeError("Prepared snapshot model identity differs from SQLite")
                targets=[pair[1] for pair in map(json.loads,inp) if isinstance(pair,list) and len(pair)==2 and pair[0]==source]
            if targets!=[expected]:
                raise RuntimeError("Prepared snapshot omitted or changed the actual committed dialogue")
            print("NATIVE_RENPY_R10_EXACT_PREPARED_SNAPSHOT_PASS",flush=True)
            launch_and_verify(reopen=True)
            print("NATIVE_RENPY_BACKGROUND_TITLE_F10_AND_REOPEN_PASS",flush=True)
            command(args.servidor,"--renpy-recover","--game",launcher)
            if hook.exists() or any(sha(p)!=v for p,v in before.items()):raise RuntimeError("Native recovery did not preserve original")
            print("NATIVE_INSTALLED_732_REAL_OPUS_AND_RECOVERY_PASS",flush=True)
if __name__=="__main__":main()
