"""R28 stock IL2CPP Windows QA. No model, overlay, hooks or secrets."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE=Path(__file__).resolve().parent
for part in ("r24","r25","r16"):
    sys.path.insert(0,str(HERE.parent/part))
import materialize as m
import scene_route
import qa_profile
import popup_evidence
import native_keyboard
import pause_evidence
from visual_ocr import VisualReader, preflight, search_variants, assess_region, recognized_words, read_menu_bands
from windows_input import WinDesktop
from visual_probe import win_window,frame

def env_for_game():
    allowed={"SYSTEMROOT","WINDIR","SYSTEMDRIVE","COMSPEC","TEMP","TMP",
             "USERPROFILE","LOCALAPPDATA","APPDATA","HOMEDRIVE","HOMEPATH",
             "USERNAME","USERDOMAIN","PROGRAMDATA","PROGRAMFILES",
             "PROGRAMFILES(X86)","COMMONPROGRAMFILES","PUBLIC","ALLUSERSPROFILE",
             "NUMBER_OF_PROCESSORS","PROCESSOR_ARCHITECTURE","OS"}
    env={k:v for k,v in os.environ.items() if k.upper() in allowed}
    win=Path(os.environ["SystemRoot"])
    env["PATH"]=str(win/"System32")+";"+str(win)
    return env

def save_state():
    return qa_profile.snapshot(qa_profile.current_profile(False))

class Driver:
    def __init__(self,proc,root,session,menu_hint=None,pause_hint=None):
        self.proc,self.root,self.session=proc,root,session
        self.menu_hint=menu_hint
        self.pause_hint=pause_hint
        self.pause_signal=False
        self.desktop=WinDesktop(proc.pid)
        self.keyboard=native_keyboard.Keyboard(self.desktop)
        self.reader=VisualReader(root,os.environ)

    def capture(self):
        if self.proc.poll() is not None:
            raise RuntimeError("player-exited:"+str(self.proc.returncode))
        window=win_window(self.proc.pid)
        if not window:
            return None
        self.hwnd,self.bounds=window
        self.desktop.require(self.hwnd)
        img=frame(self.bounds,"windows")
        self.desktop.require(self.hwnd)
        return img

    def record_observation(self,img,stage,hits,region,name):
        self.desktop.require(self.hwnd)
        event={"stage":stage,"labels":hits,"opposite_labels":[],
               "frame_sha256":hashlib.sha256(img.tobytes()).hexdigest(),
               "client_size":[img.width,img.height],"search_region":list(region),
               "ocr_variant":name}
        self.session["observations"].append(event)
        if stage=="main-menu":
            self.menu_hint=event
        elif stage in ("gameplay-pause","pause-reopened"):
            self.pause_hint=event
        print("UNITY_R28_OBSERVED "+json.dumps(event,ensure_ascii=True),flush=True)
        return hits

    def observe(self,expected,opposite,stage,timeout=150):
        end=time.monotonic()+timeout
        last={}
        best={}
        recent=self.session.setdefault("visual_diagnostics",[])
        while time.monotonic()<end:
            try:
                img=self.capture()
            except RuntimeError as exc:
                if str(exc) not in ("UNITY_R16_NO_REAL_GRAPHICS","wrong-input-window"):
                    raise
                img=None
            if img is None:
                time.sleep(1)
                continue
            hint=self.menu_hint if stage=="main-menu" else (
                self.pause_hint if stage in ("gameplay-pause","pause-reopened") else None)
            if stage in ("gameplay-pause","pause-reopened"):
                if set(expected)!={"resume","settings"} or len(opposite)!=2:
                    raise ValueError("pause-observation-scope")
                result=pause_evidence.read_pause(self.reader,img,expected,
                    dict(zip(expected,opposite)),end)
                self.pause_signal=self.pause_signal or pause_evidence.has_pause_signal(result)
                recent.extend(dict(item,stage=stage) for item in result["diagnostics"])
                del recent[:-12]
                if result["marker"]:
                    self.session["pause_shell_seen"]=True
                if result["opposite"] or result["ambiguous"]:
                    last={"stage":stage,"variant":"native-pause-regions","recognized":list(result["hits"]),
                          "opposite":result["opposite"],"ambiguous":result["ambiguous"]}
                    best=last
                    time.sleep(.6)
                    continue
                if pause_evidence.accepted(result,expected):
                    self.session["pause_source"]=pause_evidence.SOURCE_PROOF
                    return self.record_observation(img,stage,result["hits"],
                        (0,0,img.width,img.height),"native-pause-regions")
            # One immutable captured frame, independent native line regions.
            # Do not synthesize words or combine different screenshots.
            if stage in ("main-menu","gameplay-pause","pause-reopened") and hint:
                band_hits,band_conflict,band_diags=read_menu_bands(
                    self.reader,img,hint,expected,opposite,end)
                recent.extend(dict(item,stage=stage) for item in band_diags)
                del recent[:-12]
                if stage in ("gameplay-pause","pause-reopened") and (band_hits or band_conflict):
                    self.pause_signal=True
                if band_conflict:
                    time.sleep(.6)
                    continue
                if set(band_hits)==set(expected):
                    return self.record_observation(img,stage,band_hits,
                        (0,0,img.width,img.height),"native-single-lines")
            for name,variant,psm,region,scale in search_variants(img,stage,hint):
                # Prevent an expensive full-frame variant from starving all
                # bounded local reads. Never treat a timeout as blank OCR.
                tsv=self.reader.read(variant,psm,min(end,time.monotonic()+12),name)
                if tsv is None:
                    continue
                hits,wrong,ambiguous=assess_region(tsv,expected,opposite,region,scale)
                last={"stage":stage,"variant":name,"region":list(region),
                      "recognized":list(hits),"opposite":sorted(wrong),
                      "ambiguous":sorted(ambiguous),"actual_words":recognized_words(tsv)}
                recent.append(last)
                del recent[:-12]
                score=lambda v:len(v.get("recognized",[]))+len(v.get("opposite",[]))
                if not best or score(last)>=score(best):
                    best=last
                if stage in ("gameplay-pause","pause-reopened") and (hits or wrong or ambiguous):
                    self.pause_signal=True
                if wrong or ambiguous:
                    # A conflicting reading cannot authorize a click.
                    break
                if set(hits)==set(expected):
                    return self.record_observation(img,stage,hits,region,name)
            time.sleep(.6)
        self.session["last_observation"]=last
        self.session["best_observation"]=best
        raise RuntimeError("visual-label-timeout:"+stage)

    def observe_confirmation(self,confirm,continue_text,other_confirm,other_continue,timeout=120):
        end=time.monotonic()+timeout
        recent=self.session.setdefault("visual_diagnostics",[])
        while time.monotonic()<end:
            try:
                img=self.capture()
            except RuntimeError as exc:
                if str(exc) not in ("UNITY_R16_NO_REAL_GRAPHICS","wrong-input-window"):
                    raise
                img=None
            if img is None:
                time.sleep(1)
                continue
            result=popup_evidence.read_popup(self.reader,img,confirm,continue_text,end,other_confirm,other_continue)
            recent.extend(dict(item,stage="new-game-confirmation") for item in result["diagnostics"])
            del recent[:-12]
            if not result["conflict"] and set(result["hits"])=={"warning","confirm","continue"}:
                self.confirm_frame=img.copy()
                self.session["confirmation_source"]=popup_evidence.SOURCE_PROOF
                return self.record_observation(img,"new-game-confirmation",result["hits"],
                    (0,0,img.width,img.height),"native-disjoint-dialog-controls")
            time.sleep(.6)
        raise RuntimeError("native-confirmation-button-unproven")

    def wait_confirmation_gone(self,confirm,continue_text,other_confirm,other_continue,timeout=150):
        end=time.monotonic()+timeout
        misses=0
        recent=self.session.setdefault("visual_diagnostics",[])
        while time.monotonic()<end:
            try:
                img=self.capture()
            except RuntimeError as exc:
                if str(exc) not in ("UNITY_R16_NO_REAL_GRAPHICS","wrong-input-window"):
                    raise
                img=None
            if img is None:
                misses=0
                time.sleep(1)
                continue
            changed=popup_evidence.frame_change(self.confirm_frame,img)
            result=popup_evidence.read_popup(self.reader,img,confirm,continue_text,end,other_confirm,other_continue)
            recent.extend(dict(item,stage="confirmation-departure") for item in result["diagnostics"])
            del recent[:-12]
            if changed>=10 and result["complete"] and not result["conflict"] and not result["hits"]:
                misses+=1
                if misses>=2:
                    self.session["confirmation_closed"]={"pass":True,"consecutive_frames":misses,
                        "mean_pixel_change":round(changed,3),
                        "frame_sha256":hashlib.sha256(img.tobytes()).hexdigest()}
                    return
            else:
                misses=0
            time.sleep(1)
        raise RuntimeError("native-confirmation-did-not-close")

    def click(self,hit):
        x1,y1,x2,y2=hit["bounds"]
        point=(self.bounds[0]+(x1+x2)//2,self.bounds[1]+(y1+y2)//2)
        if not (self.bounds[0]<=point[0]<self.bounds[2] and self.bounds[1]<=point[1]<self.bounds[3]):
            raise ValueError("click-outside-client")
        self.desktop.click(self.hwnd,point,1)

    def press(self,key,mode="scan",hold=.24):
        # Refresh ownership and visible client; never send input blindly.
        img=self.capture()
        if img is None:
            raise RuntimeError("native-key-window-unavailable")
        self.desktop.focus(self.hwnd)
        result=self.keyboard.press(self.hwnd,key,mode,hold)
        result["before_frame_sha256"]=hashlib.sha256(img.tobytes()).hexdigest()
        self.session.setdefault("keyboard_events",[]).append(result)
        self.session["input_source"]=native_keyboard.SOURCE_PROOF
        print("UNITY_R28_KEY "+json.dumps(result,ensure_ascii=True),flush=True)
        return result

    def open_pause(self,expected,opposite,stage):
        self.pause_signal=False
        # Try one physical Escape at a time. Never toggle again once
        # a partial, opposite-language, or unchanged-shell label is seen.
        modes=(("scan",.24),("scan",.38),("virtual-with-scan",.24))
        for mode,hold in modes:
            if not self.pause_signal:
                self.press(0x1b,mode,hold)
            try:
                return self.observe(expected,opposite,stage,timeout=65)
            except RuntimeError as e:
                if not str(e).startswith("visual-label-timeout:"):
                    raise
        self.session["pause_signal_seen"]=self.pause_signal
        raise RuntimeError(("translated" if self.session["label"]=="translated" else "original")
                           +"-native-pause-unproven")

    def wait_menu_gone(self,expected,timeout=100):
        end=time.monotonic()+timeout
        misses=0
        while time.monotonic()<end:
            try:
                img=self.capture()
            except RuntimeError as exc:
                if str(exc) not in ("UNITY_R16_NO_REAL_GRAPHICS","wrong-input-window"):
                    raise
                img=None
            if img is None:
                time.sleep(1)
                continue
            checked=0
            present=False
            stage="main-menu" if "new game" in expected else "gameplay-pause"
            hint=self.menu_hint if stage=="main-menu" else self.pause_hint
            for index,(name,variant,psm,region,scale) in enumerate(search_variants(img,stage,hint)):
                if index>=2:
                    break
                tsv=self.reader.read(variant,psm,min(end,time.monotonic()+12),name)
                if tsv is None:
                    break
                checked+=1
                hits,_,ambiguous=assess_region(tsv,expected,[],region,scale)
                if hits or ambiguous:
                    present=True
                    break
            if checked==2 and not present:
                misses+=1
                if misses>=2:
                    return
            else:
                misses=0
            time.sleep(1)
        raise RuntimeError("menu-did-not-close")

def ui_specs(plan,spanish):
    answers={}
    for row in plan["rows"]:
        key=row["source"].casefold()
        if key in answers and answers[key]!=row["answer"]:
            raise ValueError("conflicting-ui-answer")
        answers[key]=row["answer"]
    original={"new game":"New Game","settings":"Settings","resume":"Resume","continue":"Continue"}
    if not set(original)<=set(answers):
        raise ValueError("required-r27-labels")
    current={k:answers[k] if spanish else v for k,v in original.items()}
    other={k:v if spanish else answers[k] for k,v in original.items()}
    return current,other

def verify_log(log):
    if not log.is_file():
        raise RuntimeError("native-log-missing")
    with log.open("rb") as f:
        f.seek(max(0,log.stat().st_size-4*1024**2))
        text=f.read().decode("utf8",errors="replace")
    if not re.search(r"Initialize engine version:\s*2020\.3\.12f1",text):
        raise RuntimeError("native-engine-log")
    if re.search(r"(CRC Mismatch|CRC check failed|RemoteProviderException|InvalidKeyException|"
                 r"Unable to load AssetBundle|Failed to load AssetBundle|"
                 r"AccessViolationException|NullReferenceException|Unhandled Exception|"
                 r"Crash!!!|Could not allocate memory|Failed to (?:read from|write to)[^\r\n]*save\.chop)",text,re.I):
        raise RuntimeError("native-runtime-error")

def runtime_diagnostics(log):
    """Keep relevant native log evidence even when visual acceptance fails."""
    if not log.is_file():
        return {"log_present":False}
    with log.open("rb") as f:
        f.seek(max(0,log.stat().st_size-4*1024**2))
        lines=f.read().decode("utf8",errors="replace").splitlines()
    relevant=[line[:300] for line in lines if re.search(
        r"Initialize engine version|addressables|assetbundle|catalog|localization|locale|"
        r"exception|error|failed|crash|Save successful|scene loaded",line,re.I)]
    return {"log_present":True,"relevant_tail":relevant[-24:]}

def run_session(player,root,plan,label,report):
    translated=label=="translated"
    gameplay=label in ("original","translated")
    session={"label":label,"pass":False,"observations":[],"actions":[]}
    report["sessions"].append(session)
    log=root/(label+".log")
    args=[str(player),"-screen-width","960","-screen-height","720","-screen-fullscreen","0",
          "-popupwindow","-force-d3d11","-force-driver-type-warp","-logFile",str(log)]
    proc=subprocess.Popen(args,cwd=player.parent,env=env_for_game(),
                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    d=None
    try:
        original=report["sessions"][0]
        hint=next((o for o in original["observations"] if o["stage"]=="main-menu"),None)
        pause_hint=next((o for o in original["observations"] if o["stage"]=="gameplay-pause"),None)
        d=Driver(proc,root,session,hint,pause_hint)
        current,other=ui_specs(plan,translated)
        menu={k:current[k] for k in ("new game","settings")}
        hit=d.observe(menu,[other[k] for k in menu],"main-menu",timeout=180)
        if gameplay:
            d.click(hit["new game"]);session["actions"].append("native-new-game")
            # Fix5 pressed Enter without closing the modal. The title
            # and confirm button share their translated text. Require the
            # warning and both actual button labels on one native frame.
            dialog=d.observe_confirmation(current["new game"],current["continue"],
                                          other["new game"],other["continue"])
            seed=save_state()
            if seed!=report["fixture_seed"]["initial_save_hashes"]:
                raise RuntimeError("fixture-seed-changed-before-confirmation")
            offset=log.stat().st_size
            d.click(dialog["confirm"])
            session["actions"].append("native-new-game-confirm-button-clicked")
            state=popup_evidence.wait_native_start(proc,log,offset,seed,qa_profile.actual_save)
            session["native_start_save_hashes"]=state
            session["native_save_written"]=True
            d.wait_confirmation_gone(current["new game"],current["continue"],
                                     other["new game"],other["continue"])
            session["actions"].append("native-new-game-confirmed")
            verify_log(log)
            pause={k:current[k] for k in ("resume","settings")}
            # Save proof establishes a load request, not scene readiness.
            # Keep actual pause/resume observations mandatory.
            time.sleep(25)
            hit=d.open_pause(pause,[other[k] for k in pause],"gameplay-pause")
            session["actions"].append("native-pause")
            d.click(hit["resume"]);d.wait_menu_gone(pause)
            session["actions"].append("native-resume")
            d.open_pause(pause,[other[k] for k in pause],"pause-reopened")
            session["actions"].append("native-pause-reopen")
        verify_log(log)
        if gameplay:
            if not session.get("native_save_written") or not session.get("confirmation_closed",{}).get("pass"):
                raise RuntimeError("native-game-start-unproven")
            qa_profile.actual_save()
        session["pass"]=True
    except BaseException as e:
        session["failure"]=type(e).__name__+":"+str(e)[:200]
        raise
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill();proc.wait(timeout=10)
        session["player_stopped"]=proc.poll() is not None
        if d is not None:
            session["ocr"]=d.reader.metrics()
        try:
            session["runtime_diagnostics"]=runtime_diagnostics(log)
        except OSError as e:
            session["runtime_diagnostics"]={"read_error":type(e).__name__}
        print("UNITY_R28_SESSION "+json.dumps(session,ensure_ascii=True),flush=True)

def main():
    a=argparse.ArgumentParser()
    a.add_argument("--discovery",type=Path,required=True)
    a.add_argument("--plan",type=Path,required=True)
    a.add_argument("--evidence",type=Path,required=True)
    a.add_argument("--out",type=Path,required=True)
    v=a.parse_args()
    report={"schema":"unity-r28-native-il2cpp-v1","pass":False,"source_run":m.RUN,
            "source_commit":m.COMMIT,"unity":"2020.3.12f1","backend":"il2cpp","arch":"x64",
            "new_neural_inferences":0,"game_executed":False,"native_translation_certified":False,
            "all_versions_certified":False,"full_game_certified":False,"sessions":[]}
    try:
        if not qa_profile.hosted_windows():
            raise RuntimeError("disposable-windows-ci-only")
        if save_state():
            raise RuntimeError("preexisting-save-refused")
        _,plan=m.load_evidence(v.discovery,v.plan,v.evidence)
        with tempfile.TemporaryDirectory(prefix="unity-r28-") as directory:
            root=Path(directory)
            report["ocr_preflight"]=preflight(VisualReader(root,os.environ))
            player,changes=m.prepare_isolated(root,v.discovery,v.plan,v.evidence)
            report["parser_process_released"]=True
            original=m.snapshot(player.parent)
            report["original_files"]=len(original)
            report["exact_r27_bytes"]=True
            changes,scene_proof=scene_route.extend_isolated(root,changes,v.discovery,v.plan,v.evidence)
            report["main_menu_scene_roundtrip"]=scene_proof
            # Preparation must not have mutated the extracted player.
            if m.snapshot(player.parent)!=original:
                raise RuntimeError("scene-preparation-mutated-player")
            report["fixture_seed"]=qa_profile.provision(changes[-1][1])
            seed=report["fixture_seed"]["initial_save_hashes"]
            try:
                report["game_executed"]=True
                run_session(player,root,plan,"original",report)
                if m.snapshot(player.parent)!=original:
                    raise RuntimeError("original-player-drift")
                baseline=report["sessions"][0]
                if (baseline.get("pass") is not True or baseline.get("player_stopped") is not True
                        or not baseline.get("native_save_written")):
                    raise RuntimeError("original-gameplay-baseline-unproven")
                # Only our own verified empty backup may be removed in this
                # disposable hosted profile. The original seed is not overwritten.
                qa_profile.reset_baseline_seed(qa_profile.current_profile(False),seed,
                                               baseline["native_start_save_hashes"])
                report["original_gameplay_baseline"]=True
                report["fixture_seed_restored"]=save_state()==seed
                with m.installed(changes):
                    run_session(player,root,plan,"translated",report)
                    changed=m.snapshot(player.parent)
                    expected=dict(original)
                    for path,_,new in changes:
                        expected[path.relative_to(player.parent).as_posix()]=m.labels.sha(new)
                    if changed!=expected:
                        raise RuntimeError("unrelated-player-drift")
                    report["only_approved_resources_changed"]=True
                    saves=qa_profile.actual_save()
                report["exact_restore"]=m.snapshot(player.parent)==original
                if not report["exact_restore"] or save_state()!=saves:
                    raise RuntimeError("restoration-or-save-drift")
                run_session(player,root,plan,"restored",report)
                report["save_preserved_through_restore"]=save_state()==saves
                report["save_files_observed"]=len(saves)
            finally:
                report["originals_unchanged"]=m.snapshot(player.parent)==original
            report["pass"]=(report["originals_unchanged"] and report.get("exact_restore") is True
                and report.get("main_menu_scene_roundtrip",{}).get("changed_objects")==3
                and report.get("only_approved_resources_changed") is True
                and report.get("save_preserved_through_restore") is True
                and report.get("save_files_observed",0)>=1
                and report.get("original_gameplay_baseline") is True
                and report.get("fixture_seed_restored") is True
                and report["sessions"][1].get("native_save_written") is True
                and report["sessions"][1].get("confirmation_closed",{}).get("pass") is True
                and [s["label"] for s in report["sessions"]]==["original","translated","restored"]
                and all(s["pass"] and s["player_stopped"] for s in report["sessions"]))
            report["native_translation_certified"]=report["pass"]
            if not report["pass"]:
                raise RuntimeError("r28-native-gate")
    except BaseException as e:
        report["pass"]=False;report["native_translation_certified"]=False
        report["failure"]=type(e).__name__+":"+str(e)[:300]
        raise
    finally:
        v.out.write_text(json.dumps(report,indent=2,ensure_ascii=True),encoding="utf8")
        print("UNITY_R28_NATIVE "+json.dumps(report,ensure_ascii=True),flush=True)

if __name__=="__main__":
    main()
