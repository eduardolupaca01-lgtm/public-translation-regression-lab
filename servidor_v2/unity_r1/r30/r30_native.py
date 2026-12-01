"""Actual stock IL2CPP execution, extended native prompts and pause text.
Uses the already proven R28 physical keyboard and window-owned controls.
No overlays, injected code, OCR translation, or synthetic game render.
"""
import argparse,ctypes,hashlib,io,json,subprocess,sys,tempfile,time
from ctypes import wintypes as w
from pathlib import Path
import r30_assets as a
# native imports its own QA helpers and the old WinDesktop.
import native as prior
import qa_profile,popup_evidence
from r30_visual import read_frame,popup_regions,pause_details,PAUSE_SOURCE,CHOICE_SOURCE
from choice_reader import ChoiceReader
from visual_ocr import VisualReader,preflight
from evidence import words
m=a.m

class Driver(prior.Driver):
    def __init__(self,proc,root,session,menu_hint=None,pause_hint=None):
        super().__init__(proc,root,session,menu_hint,pause_hint)
        self.reader=ChoiceReader(root,prior.os.environ)
        self.failure_crops=None

    def hover_cancel(self,hit,frame):
        # Only the actually recognized negative button can be hovered.
        # No button-down, submit, click, or destructive action is issued.
        x0,y0,x1,y1=hit["bounds"]
        if not (0<=x0<x1<=frame.width and 0<=y0<y1<=frame.height):
            raise ValueError("r30-hover-bounds")
        point=(self.bounds[0]+(x0+x1)//2,self.bounds[1]+(y0+y1)//2)
        self.desktop.require(self.hwnd)
        if not self.desktop.set_cursor(*point):
            raise RuntimeError("r30-hover-cursor")
        pt=w.POINT()
        if not self.desktop.get_cursor(ctypes.byref(pt)) or (pt.x,pt.y)!=point or not self.desktop.owns(self.desktop.at_point(pt)):
            raise RuntimeError("r30-hover-window")
        self.desktop.require(self.hwnd)
        self.session["choice_hover"]={"role":"continue","click":False,
             "before_frame_sha256":hashlib.sha256(frame.tobytes()).hexdigest(),
             "observed_bounds":hit["bounds"]}
        time.sleep(.6)

    def save_failure_crops(self,frame,boxes):
        # Bounded public-fixture diagnostic exception: only two buttons
        # from a frame in which the stock back-warning and No were read.
        # No full desktop, other game content, saves or model data.
        if self.failure_crops is None:return
        directory=self.failure_crops
        directory.mkdir(exist_ok=False)
        files=[]
        for key in ("confirm","continue"):
            crop=frame.crop(boxes[key])
            if not 0<crop.width*crop.height<=25000:
                raise ValueError("r30-choice-crop-size")
            raw=io.BytesIO();crop.save(raw,format="PNG")
            data=raw.getvalue()
            if not 0<len(data)<=256*1024:raise ValueError("r30-choice-crop-bytes")
            name=self.session["label"]+"-"+key+".png"
            with (directory/name).open("xb") as f:f.write(data)
            files.append({"role":key,"name":name,"bounds":list(boxes[key]),
                          "sha256":hashlib.sha256(data).hexdigest()})
        self.session["failure_choice_crops"]={"frame_sha256":hashlib.sha256(frame.tobytes()).hexdigest(),
                                              "files":files,"public_fixture_only":True}

    def observe_full(self,stage,regions,expected,opposite,timeout=150):
        end=time.monotonic()+timeout;started=time.monotonic();count=0
        recent=self.session.setdefault("extended_diagnostics",[])
        best=self.session.setdefault("extended_best_by_stage",{})
        partial_choice=None
        hovered=False
        while time.monotonic()<end:
            try:img=self.capture()
            except RuntimeError as e:
                if str(e) not in ("UNITY_R16_NO_REAL_GRAPHICS","wrong-input-window"):raise
                img=None
            if img is None:time.sleep(.5);continue
            count+=1
            boxes=regions(img.width,img.height)
            value=read_frame(self.reader,img,boxes,expected,opposite,end)
            recent.extend(dict(v,stage=stage) for v in value["diagnostics"]);del recent[:-24]
            found=sorted(value["hits"])
            old_best=best.get(stage,{})
            if len(found)>=len(old_best.get("recognized",[])):
                best[stage]={"recognized":found,"missing":sorted(set(expected)-set(found)),
                    "frame_sha256":hashlib.sha256(img.tobytes()).hexdigest(),
                    "regions":{k:list(b) for k,b in boxes.items()},
                    "conflict":value["conflict"]}
            if value["conflict"]:
                # A readable opposite-language frame is a real negative result,
                # not an excuse to wait for a later Spanish repaint.
                if any(v["opposite"] for v in value["diagnostics"]):
                    raise RuntimeError("r30-opposite-language:"+stage)
            elif set(value["hits"])==set(expected):
                self.full_frame=img.copy()
                hits=self.record_observation(img,stage,value["hits"],(0,0,img.width,img.height),"r30-full-native-words")
                self.session.setdefault("extended_receipts",[]).append({
                    "stage":stage,"word_counts":{k:len(words(v)) for k,v in expected.items()},
                    "frame_sha256":hashlib.sha256(img.tobytes()).hexdigest(),"captured_frames_examined":count,
                    "seconds_to_verified_frame":round(time.monotonic()-started,3),
                    "whole_words_on_same_frame":True,"exact_punctuation_not_certified":True,
                    "regions":{k:list(b) for k,b in boxes.items()}})
                return hits
            if (stage=="back-to-menu-full-warning" and not value["conflict"]
                    and set(value["hits"])=={"back-warning","continue"}
                    and words(expected["continue"])==["no"]):
                partial_choice=(img.copy(),dict(boxes))
                if not hovered:
                    # The selected sprite is different from the unselected
                    # one. Moving focus is a real native input, not proof.
                    # The next iteration must re-read ALL three labels
                    # on its own captured frame, never combine generations.
                    self.hover_cancel(value["hits"]["continue"],img)
                    hovered=True
            time.sleep(.5)
        if partial_choice is not None:
            self.save_failure_crops(*partial_choice)
        missing=best.get(stage,{}).get("missing",sorted(expected))
        raise RuntimeError("r30-native-text-timeout:"+stage+":missing="+",".join(missing))

def session(player,root,baseline,plan,label,report,width,height,failure_crops=None):
    translated=label=="translated"
    gameplay=label in ("original","translated")
    s={"label":label,"pass":False,"observations":[],"actions":[]};report["sessions"].append(s)
    log=root/(label+".log")
    args=[str(player),"-screen-width",str(width),"-screen-height",str(height),"-screen-fullscreen","0",
          "-popupwindow","-force-d3d11","-force-driver-type-warp","-logFile",str(log)]
    proc=subprocess.Popen(args,cwd=player.parent,env=prior.env_for_game(),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    d=None
    try:
        original=report["sessions"][0]
        mh=next((o for o in original["observations"] if o["stage"]=="main-menu"),None)
        ph=next((o for o in original["observations"] if o["stage"]=="gameplay-pause"),None)
        d=Driver(proc,root,s,mh,ph)
        d.failure_crops=failure_crops
        current,other=prior.ui_specs(baseline,translated)
        extra={v["role"]:v["answer"] if translated else v["source"] for v in plan["rows"]}
        opposite={v["role"]:v["source"] if translated else v["answer"] for v in plan["rows"]}
        menu={k:current[k] for k in ("new game","settings")}
        hit=d.observe(menu,[other[k] for k in menu],"main-menu",timeout=180)
        if gameplay:
            d.click(hit["new game"]);s["actions"].append("native-new-game")
            expected={"warning":extra["warning"],"confirm":current["new game"],"continue":current["continue"]}
            wrong={"warning":opposite["warning"],"confirm":other["new game"],"continue":other["continue"]}
            dialog=d.observe_full("new-game-full-warning",popup_regions,expected,wrong)
            d.confirm_frame=d.full_frame
            seed=prior.save_state()
            if seed!=report["fixture_seed"]["initial_save_hashes"]:raise RuntimeError("r30-seed-drift")
            offset=log.stat().st_size
            d.click(dialog["confirm"])
            state=popup_evidence.wait_native_start(proc,log,offset,seed,qa_profile.actual_save)
            s["native_start_save_hashes"]=state;s["native_save_written"]=True
            d.wait_confirmation_gone(current["new game"],current["continue"],other["new game"],other["continue"])
            s["actions"].append("native-new-game-confirmed")
            prior.verify_log(log);time.sleep(25)
            pause={k:current[k] for k in ("resume","settings")}
            extra_pause=dict(pause,back=extra["back"],**{"pause-title":extra["pause-title"],"pause-message":extra["pause-message"]})
            extra_other={k:other[k] for k in pause}
            extra_other.update(back=opposite["back"],**{"pause-title":opposite["pause-title"],"pause-message":opposite["pause-message"]})
            d.open_pause(pause,[other[k] for k in pause],"gameplay-pause")
            pause_hit=d.observe_full("extended-pause",pause_details,extra_pause,extra_other)
            s["actions"].append("native-pause-full")
            d.click(pause_hit["resume"]);d.wait_menu_gone(pause)
            s["actions"].append("native-resume")
            d.open_pause(pause,[other[k] for k in pause],"pause-reopened")
            pause_hit=d.observe_full("extended-pause-reopened",pause_details,extra_pause,extra_other)
            s["actions"].append("native-pause-reopen")
            # Real second popup is dynamically selected by UIPopup.SetPopup.
            # The negative choice is an invariant "No", not sent to OPUS.
            yes=next(v["answer"] for v in baseline["rows"] if v["source"].casefold()=="yes")
            d.click(pause_hit["back"])
            def back_regions(w,h):
                b=popup_regions(w,h)
                return {"back-warning":b["warning"],"confirm":b["confirm"],"continue":b["continue"]}
            question={"back-warning":extra["back-warning"],"confirm":yes if translated else "Yes","continue":"No"}
            foreign={"back-warning":opposite["back-warning"],"confirm":"Yes" if translated else yes,"continue":"No"}
            modal=d.observe_full("back-to-menu-full-warning",back_regions,question,foreign)
            d.click(modal["continue"])
            d.observe_full("pause-after-cancel",pause_details,extra_pause,extra_other)
            s["actions"].append("native-back-confirmation-cancel")
            qa_profile.actual_save()
        prior.verify_log(log);s["pass"]=True
    except BaseException as e:
        s["failure"]=type(e).__name__+":"+str(e)[:240];raise
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=15)
            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=10)
        s["player_stopped"]=proc.poll() is not None
        if d is not None:s["ocr"]=d.reader.metrics()
        s["runtime_diagnostics"]=prior.runtime_diagnostics(log)
        print("UNITY_R30_SESSION "+json.dumps(s,ensure_ascii=True),flush=True)

def main():
    p=argparse.ArgumentParser()
    for name in ("prior-discovery","prior-plan","prior-report","discovery","plan","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--width",type=int,required=True);p.add_argument("--height",type=int,required=True)
    p.add_argument("--failure-crops",type=Path)
    v=p.parse_args()
    if (v.width,v.height) not in ((960,720),(1024,768)):raise ValueError("r30-resolution")
    report={"schema":"unity-r30-native-v1","pass":False,"r29_run":a.R29_RUN,"resolution":[v.width,v.height],
            "all_versions_certified":False,"full_game_certified":False,"runtime_neural_inference":False,
            "actual_first_painted_frame_certified":False,"inventory_native_certified":False,
            "pause_geometry_source":PAUSE_SOURCE,"choice_geometry_source":CHOICE_SOURCE,"sessions":[]}
    try:
        if not qa_profile.hosted_windows() or prior.save_state():raise RuntimeError("r30-hosted-profile-only")
        _,baseline=m.load_evidence(v.prior_discovery,v.prior_plan,v.prior_report)
        doc=a.labels.read(v.discovery);plan=a.validate_plan(a.labels.read(v.plan),doc,baseline)
        with tempfile.TemporaryDirectory(prefix="unity-r30-") as directory:
            root=Path(directory);report["ocr_preflight"]=preflight(VisualReader(root,prior.os.environ))
            player,changes=m.prepare_isolated(root,v.prior_discovery,v.prior_plan,v.prior_report)
            changes,scene=approval_scene(root,changes,v)
            original=m.snapshot(player.parent)
            changes,proof=a.extend(root,player,changes,v.discovery,v.plan,v.prior_plan)
            report["resource_proof"]=proof;report["original_files"]=len(original)
            if len(original)!=85 or m.snapshot(player.parent)!=original:raise RuntimeError("r30-preparation-drift")
            report["fixture_seed"]=qa_profile.provision(changes[-1][1]);seed=report["fixture_seed"]["initial_save_hashes"]
            try:
                session(player,root,baseline,plan,"original",report,v.width,v.height,v.failure_crops)
                if m.snapshot(player.parent)!=original:raise RuntimeError("r30-original-drift")
                qa_profile.reset_baseline_seed(qa_profile.current_profile(False),seed,report["sessions"][0]["native_start_save_hashes"])
                with m.installed(changes):
                    session(player,root,baseline,plan,"translated",report,v.width,v.height,v.failure_crops)
                    expected=dict(original)
                    for path,_,new in changes:expected[path.relative_to(player.parent).as_posix()]=a.labels.sha(new)
                    if m.snapshot(player.parent)!=expected:raise RuntimeError("r30-unapproved-change")
                    saves=qa_profile.actual_save()
                if m.snapshot(player.parent)!=original or prior.save_state()!=saves:raise RuntimeError("r30-restore-drift")
                session(player,root,baseline,plan,"restored",report,v.width,v.height,v.failure_crops)
                report["save_preserved"]=prior.save_state()==saves
                report["save_files"]=len(saves)
            finally:report["originals_unchanged"]=m.snapshot(player.parent)==original
            report["pass"]=(report["originals_unchanged"] and report.get("save_preserved") is True and report.get("save_files")==2
                  and len(report["sessions"])==3 and all(s["pass"] and s["player_stopped"] for s in report["sessions"])
                  and all(len(s.get("extended_receipts",[]))==5 and "native-back-confirmation-cancel" in s["actions"] for s in report["sessions"][:2]))
            if not report["pass"]:raise RuntimeError("r30-native-gate")
    except BaseException as e:
        report["failure"]=type(e).__name__+":"+str(e)[:300];raise
    finally:
        v.out.write_text(json.dumps(report,ensure_ascii=True,indent=2),encoding="utf8")
        print("UNITY_R30_NATIVE "+json.dumps(report,ensure_ascii=True),flush=True)

def approval_scene(root,changes,v):
    return a.approval.scene_route.extend_isolated(root,changes,v.prior_discovery,v.prior_plan,v.prior_report)
if __name__=="__main__":main()
