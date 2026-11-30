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
from evidence import locate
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
    profile=Path(os.environ["LOCALAPPDATA"]).parent/"LocalLow"/"Unity Open Projects"/"Chop Chop"
    out={}
    for name in ("save.chop","save.chop.bak"):
        p=profile/name
        if p.exists():
            if not m.ordinary(p):
                raise ValueError("nonordinary-fixture-save")
            out[name]=m.digest(p)
    return out

class Driver:
    def __init__(self,proc,root,session):
        self.proc,self.root,self.session=proc,root,session
        self.desktop=WinDesktop(proc.pid)
        self.counter=0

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

    def read(self,img,scale,psm):
        self.counter+=1
        p=self.root/("ocr-"+str(self.counter)+".png")
        out=p.with_suffix("")
        try:
            (img if scale==1 else img.resize((img.width*scale,img.height*scale))).save(p)
            args=[os.environ["R25_TESSERACT_EXE"],str(p),str(out),"-l","eng+spa",
                  "--tessdata-dir",os.environ["R25_TESSDATA_DIR"],"--psm",str(psm),"tsv"]
            r=subprocess.run(args,capture_output=True,timeout=35,
                             env={**os.environ,"OMP_THREAD_LIMIT":"1"})
            tsv=out.with_suffix(".tsv")
            if r.returncode or not tsv.is_file():
                raise RuntimeError("ocr-transport")
            return tsv.read_text(encoding="utf8")
        finally:
            p.unlink(missing_ok=True)
            out.with_suffix(".tsv").unlink(missing_ok=True)

    def observe(self,expected,opposite,stage,timeout=150):
        end=time.monotonic()+timeout
        last={}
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
            hits,wrong={},set()
            for scale,psm in ((1,11),(2,11),(2,6)):
                text=self.read(img,scale,psm)
                for key,phrase in expected.items():
                    hit=locate(text,phrase,img.width,img.height,scale)
                    if hit and key not in hits:
                        hits[key]=hit
                for phrase in opposite:
                    if locate(text,phrase,img.width,img.height,scale):
                        wrong.add(phrase)
                if set(hits)==set(expected) and not wrong:
                    break
            last={"recognized":list(hits),"opposite":sorted(wrong)}
            if set(hits)==set(expected) and not wrong:
                self.desktop.require(self.hwnd)
                event={"stage":stage,"labels":hits,"opposite_labels":[],
                       "frame_sha256":hashlib.sha256(img.tobytes()).hexdigest(),
                       "client_size":[img.width,img.height]}
                self.session["observations"].append(event)
                print("UNITY_R28_OBSERVED "+json.dumps(event,ensure_ascii=True),flush=True)
                return hits
            time.sleep(.6)
        self.session["last_observation"]=last
        raise RuntimeError("visual-label-timeout:"+stage)

    def click(self,hit):
        x1,y1,x2,y2=hit["bounds"]
        point=(self.bounds[0]+(x1+x2)//2,self.bounds[1]+(y1+y2)//2)
        if not (self.bounds[0]<=point[0]<self.bounds[2] and self.bounds[1]<=point[1]<self.bounds[3]):
            raise ValueError("click-outside-client")
        self.desktop.click(self.hwnd,point,1)

    def press(self,key):
        if key not in (0x1b,0x09):
            raise ValueError("unapproved-key")
        self.desktop.press(self.hwnd,key)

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
            t=self.read(img,2,11)
            if not any(locate(t,p,img.width,img.height,2) for p in expected.values()):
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
    original={"new game":"New Game","settings":"Settings","resume":"Resume"}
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
                 r"Crash!!!|Could not allocate memory)",text,re.I):
        raise RuntimeError("native-runtime-error")

def run_session(player,root,plan,label,report):
    translated=label=="translated"
    session={"label":label,"pass":False,"observations":[],"actions":[]}
    report["sessions"].append(session)
    log=root/(label+".log")
    args=[str(player),"-screen-width","960","-screen-height","720","-screen-fullscreen","0",
          "-popupwindow","-force-d3d11","-force-driver-type-warp","-logFile",str(log)]
    proc=subprocess.Popen(args,cwd=player.parent,env=env_for_game(),
                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        d=Driver(proc,root,session)
        current,other=ui_specs(plan,translated)
        menu={k:current[k] for k in ("new game","settings")}
        hit=d.observe(menu,[other[k] for k in menu],"main-menu",timeout=180)
        if translated:
            d.click(hit["new game"]);session["actions"].append("native-new-game")
            d.wait_menu_gone(menu)
            pause={k:current[k] for k in ("resume","settings")}
            time.sleep(12)
            for attempt in range(3):
                img=d.capture()
                if img is None:
                    time.sleep(5)
                    continue
                d.press(0x1b)
                try:
                    hit=d.observe(pause,[other[k] for k in pause],"gameplay-pause",timeout=45)
                    break
                except RuntimeError as e:
                    if not str(e).startswith("visual-label-timeout:"):
                        raise
            else:
                raise RuntimeError("native-pause-unproven")
            session["actions"].append("native-pause")
            d.click(hit["resume"]);d.wait_menu_gone(pause)
            session["actions"].append("native-resume")
            d.press(0x1b)
            d.observe(pause,[other[k] for k in pause],"pause-reopened",timeout=60)
            session["actions"].append("native-pause-reopen")
        verify_log(log)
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
        if os.name!="nt" or os.environ.get("GITHUB_ACTIONS")!="true":
            raise RuntimeError("disposable-windows-ci-only")
        if save_state():
            raise RuntimeError("preexisting-save-refused")
        doc,plan=m.load_evidence(v.discovery,v.plan,v.evidence)
        with tempfile.TemporaryDirectory(prefix="unity-r28-") as directory:
            root=Path(directory)
            player,changes=m.prepare(root,doc,plan)
            original=m.snapshot(player.parent)
            report["original_files"]=len(original)
            report["exact_r27_bytes"]=True
            try:
                report["game_executed"]=True
                run_session(player,root,plan,"original",report)
                if m.snapshot(player.parent)!=original:
                    raise RuntimeError("original-player-drift")
                with m.installed(changes):
                    run_session(player,root,plan,"translated",report)
                    changed=m.snapshot(player.parent)
                    expected=dict(original)
                    for path,_,new in changes:
                        expected[path.relative_to(player.parent).as_posix()]=m.labels.sha(new)
                    if changed!=expected:
                        raise RuntimeError("unrelated-player-drift")
                    report["only_approved_resources_changed"]=True
                    saves=save_state()
                report["exact_restore"]=m.snapshot(player.parent)==original
                if not report["exact_restore"] or save_state()!=saves:
                    raise RuntimeError("restoration-or-save-drift")
                run_session(player,root,plan,"restored",report)
                report["save_preserved_through_restore"]=save_state()==saves
                report["save_files_observed"]=len(saves)
            finally:
                report["originals_unchanged"]=m.snapshot(player.parent)==original
            report["pass"]=(report["originals_unchanged"] and report.get("exact_restore") is True
                and report.get("only_approved_resources_changed") is True
                and report.get("save_preserved_through_restore") is True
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
