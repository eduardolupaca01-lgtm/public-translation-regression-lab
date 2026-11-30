"""R25 native Windows and extended gameplay acceptance on disposable CI.

Do not rebuild the approved R24 driver or translation. Use its original
publisher assets, proof, and verifier. Windows tests original -> installed ->
restored in the same extracted player; Linux extends the actual tutorial.
"""
import argparse,contextlib,hashlib,json,os,re,shutil,subprocess,sys,tempfile,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r24"))
import gameplay as g
from player import inspect,ordinary,digest,inside
from qa_audio import isolated_audio
from visual_probe import clean_environment
from windows_input import WindowsDriver

MODES={"windows-profile":"x64","windows-x86":"x86","linux-extended":"x64"}
SPANISH_ANCHORS={
    1010:("tutorial actualizado","jugabilidad","quieres usar"),
    1013:("inventario","armadura","F6"),
    1015:("arma","Z","ataques"),
    1020:("descansar","salud","magia"),
    1030:("juego","Escape","avanzado"),
}
EXTENDED_IDS=(1010,1013,1015,1020,1025,1030)
EXPECTED_TRANSLATED=(1010,1013,1015,1020,1030)

def original_prompt(raw,message_id):
    """Read the unmodified authored 1025 prompt, not a new translation."""
    if message_id!=1025 or not 0<len(raw)<=256*1024:raise ValueError("prompt-source")
    lines=raw.decode("utf-8-sig").splitlines()
    if lines.count("Quest: _TUTOR__")!=1 or lines.count("QRC:")!=1 or lines.count("QBN:")!=1:
        raise ValueError("prompt-identity")
    qrc,qbn=lines.index("QRC:"),lines.index("QBN:")
    if qrc>=qbn:raise ValueError("prompt-sections")
    hits=[i for i in range(qrc+1,qbn) if re.fullmatch(r"Message:\s*1025",lines[i].strip())]
    if len(hits)!=1:raise ValueError("prompt-id")
    body=[]
    for line in lines[hits[0]+1:qbn]:
        if not line.strip():break
        if not line.strip().startswith("<ce>"):raise ValueError("prompt-body")
        body.append(line.strip()[4:].strip())
    if not body or len(body)>24:raise ValueError("prompt-length")
    if not any(re.fullmatch(r"prompt\s+1025\s+yes\s+_yes4_\s+no\s+_no_",x.strip()) for x in lines[qbn+1:]):
        raise ValueError("prompt-action")
    return " ".join(" ".join(body).split())

def message_specs(raw,intro_raw,plan,translated,extended):
    source=g.quest.parse(raw)
    intro=g.centered_message(intro_raw,"_BRISIEN",1025)
    page1=g.centered_message(raw,"_TUTOR__",1012)
    known_intro=("_BRISIEN.1025",intro,("daggerfall","storm","cave"))
    known_page1=("_TUTOR__.1012",page1,("keybinds","controls","weapon"))
    ids=EXTENDED_IDS if extended and translated else ((1010,1013) if translated else (1010,))
    specs=[]
    for mid in ids:
        before=(known_intro,) if mid==1010 else (known_intro,known_page1) if mid==1013 else ()
        if mid==1025:
            expected=original_prompt(raw,mid)
            other=" ".join(plan["messages"]["1030"])
            anchors=("spells","backspace","spellbook")
            language="en"
        else:
            original=" ".join(source[mid][1]);answer=" ".join(plan["messages"][str(mid)])
            expected,other=(answer,original) if translated else (original,answer)
            anchors=SPANISH_ANCHORS[mid] if translated else ("updated tutorial","basics of gameplay","want to use")
            language="es" if translated else "en"
        if not all(re.search(r"\b"+re.escape(" ".join(g.normalized(a)))+r"\b"," ".join(g.normalized(expected))) for a in anchors):
            # Every anchor must originate in the fixed plan or source.
            raise ValueError("anchor-source:"+str(mid))
        specs.append((mid,expected,other,anchors,before,language))
    return specs

def flow(driver,specs,report):
    driver.create_character()
    for i,(mid,expected,other,anchors,before,language) in enumerate(specs):
        driver.dialogue(mid,expected,other,anchors,timeout=360 if i==0 else 130,before=before)
        report["dialogues"][-1]["expected_language"]=language
        if i<len(specs)-1:
            driver.choose_pair("yes","no","advance-"+str(mid))
    # Preserve R24's stricter no-exception and actual native readiness.
    sig=driver.check()
    if not g.native.ready(sig):raise RuntimeError("native-readiness-lost")
    report["native_ready"]=True
    report["exceptions"]=sig["exceptions"]
    report["portable_settings_used"]=sig["portable_settings_used"]
    if os.name=="nt" and not sig["portable_settings_used"]:raise RuntimeError("wrong-portable-profile")
    report["observed_ids"]=[x["message"] for x in report["dialogues"]]
    report["spanish_ids"]=[x["message"] for x in report["dialogues"] if x["expected_language"]=="es"]
    if report["observed_ids"]!=[s[0] for s in specs]:raise RuntimeError("dialogue-sequence")
    report["pass"]=True

def run_session(player,root,profiles,arena,specs,env,label,report):
    paths=g.native.log_paths(player,root,profiles)
    platform="windows" if os.name=="nt" else "linux"
    graphics=["-force-d3d11","-force-driver-type-warp"] if platform=="windows" else ["-force-glcore"]
    args=[str(player),"-screen-width","960","-screen-height","720","-screen-fullscreen","0",
        "-popupwindow","-logFile",str(paths["engine"]),*graphics]
    session={"label":label,"wizard":[],"dialogues":[],"pass":False,"expected_ids":[s[0] for s in specs]}
    report["sessions"].append(session)
    with paths["stdout"].open("xb") as stdout:
        proc=subprocess.Popen(args,cwd=player.parent,env=env,stdout=stdout,stderr=subprocess.STDOUT)
        try:
            driver=(WindowsDriver if platform=="windows" else g.Driver)(proc,arena,paths,root,session)
            flow(driver,specs,session)
        except BaseException as e:
            session["failure"]=type(e).__name__+":"+str(e)[:200]
            if "driver" in locals():
                try:driver.failure_diagnostics()
                except Exception as de:session["diagnostic_error"]=type(de).__name__+":"+str(de)[:120]
            raise
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=15)
                except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=10)
            session["player_stopped"]=proc.poll() is not None
            print("UNITY_R25_SESSION "+json.dumps(session,ensure_ascii=True),flush=True)

def remove_owned_profile(player,root,profiles):
    # Only known disposable paths, after the player is fully stopped.
    for p in profiles:
        if not ordinary(p,True):raise ValueError("unsafe-profile")
        p.resolve(strict=True).relative_to(root.resolve(strict=True))
        shutil.rmtree(p)
    for p in (player.parent/"Portable.txt",root/"unity-engine.log",root/"stdout.log"):
        if not ordinary(p):raise ValueError("missing-session-file")
        p.resolve(strict=True).relative_to(root.resolve(strict=True));p.unlink()

def snapshot(game):
    result={}
    for p in game.rglob("*"):
        if p.is_symlink():raise ValueError("publisher-linked-file")
        if p.is_file():
            if not ordinary(p):raise ValueError("publisher-nonordinary-file")
            result[p.relative_to(game).as_posix()]=digest(p)
    if len(result)<975:raise ValueError("publisher-inventory")
    return result

def unchanged(game,tracked):
    return all(ordinary(game/name) and digest(game/name)==h for name,h in tracked.items())

def main():
    a=argparse.ArgumentParser();a.add_argument("--platform-mode",choices=MODES,required=True)
    a.add_argument("--out",type=Path,required=True);v=a.parse_args()
    windows=v.platform_mode.startswith("windows")
    if (os.name=="nt")!=windows:raise RuntimeError("platform-mismatch")
    report={"schema":"unity-r25-gameplay-v1","platform_mode":v.platform_mode,"pass":False,"sessions":[],
        "unity":"2019.4.40f1","backend":"mono","arch":MODES[v.platform_mode],
        "all_versions_certified":False,"full_game_certified":False,
        "new_neural_inferences":0,"source_evidence_run":46468865301}
    try:
        with tempfile.TemporaryDirectory(prefix="unity-r25-") as d:
            root=Path(d);archive=root/"classic.zip";assets=root/"classic"
            g.native.acquire_data(archive);data=g.native.extract(archive,assets)
            native_mode=v.platform_mode if windows else "linux-copy"
            player,menu=g.native.acquire_mode(native_mode,root)
            if windows:
                identity=inspect(player)
                if (identity["version"],identity["arch"],identity["backend"])!=("2019.4.40f1",MODES[v.platform_mode],"mono"):
                    raise ValueError("actual-player-identity")
            game=player.parent;gamefiles,inventory=g.native.stage_data(player,assets);arena=gamefiles/"ARENA2"
            raw=inside(game,g.quest.SUFFIX).read_bytes();intro_raw=inside(game,g.BRISIEN_REL).read_bytes()
            record=json.loads((g.HERE/"approved_answers.json").read_text(encoding="utf8"))
            plan=g.approved_plan(raw,record)
            target=game/g.quest.DEST
            if target.exists() or target.is_symlink():raise RuntimeError("preexisting-localization")
            target.parent.mkdir(parents=True,exist_ok=True)
            tracked=snapshot(game)
            report.update({"data_files":inventory["data_files"],"tracked_original_files":len(tracked),
                "world_assets_verified":data["world_assets_verified"],
                "archive_sha256":data["archive_sha256"],
                "model_provenance_run":record["run_id"],"plan_source_sha256":g.quest.sha(raw)})
            installed=False;profiles=None
            try:
                with (contextlib.nullcontext(g.native.system_environment(os.environ)) if windows else
                      isolated_audio(root,clean_environment("linux",root),report)) as env:
                    if windows:
                        profiles=g.native.settings(player,gamefiles,root,native_mode)
                        run_session(player,root,profiles,arena,message_specs(raw,intro_raw,plan,False,False),env,"original",report)
                        if not unchanged(game,tracked):raise RuntimeError("original-game-drift")
                        remove_owned_profile(player,root,profiles)
                    if g.quest.publish(game,raw,plan)!="installed":raise RuntimeError("install")
                    installed=True
                    if target.read_bytes()!=g.quest.render(raw,plan):raise RuntimeError("installed-bytes")
                    report["installed_sidecar_sha256"]=digest(target)
                    profiles=g.native.settings(player,gamefiles,root,native_mode)
                    run_session(player,root,profiles,arena,message_specs(raw,intro_raw,plan,True,not windows),env,"translated",report)
                    if g.quest.restore(game,raw,plan)!="restored" or target.exists():raise RuntimeError("restore")
                    installed=False;report["exact_sidecar_restored"]=True
                    if not unchanged(game,tracked):raise RuntimeError("translated-original-drift")
                    if windows:
                        remove_owned_profile(player,root,profiles)
                        profiles=g.native.settings(player,gamefiles,root,native_mode)
                        run_session(player,root,profiles,arena,message_specs(raw,intro_raw,plan,False,False),env,"restored",report)
            finally:
                if installed:
                    report["exact_sidecar_restored"]=g.quest.restore(game,raw,plan)=="restored" and not target.exists()
                report["originals_unchanged"]=unchanged(game,tracked)
            expected_labels=["original","translated","restored"] if windows else ["translated"]
            expected_spanish=[1010,1013] if windows else list(EXPECTED_TRANSLATED)
            sessions=report["sessions"]
            report["pass"]=(report.get("exact_sidecar_restored") is True and report["originals_unchanged"] and
                [s["label"] for s in sessions]==expected_labels and
                all(s["pass"] and s["player_stopped"] for s in sessions) and
                next(s for s in sessions if s["label"]=="translated")["spanish_ids"]==expected_spanish)
            if not report["pass"]:raise RuntimeError("r25-native-gameplay-gate")
    except BaseException as e:
        report["pass"]=False;report["failure"]=type(e).__name__+":"+str(e)[:200];raise
    finally:
        v.out.write_text(json.dumps(report,ensure_ascii=True,indent=2),encoding="utf8")
        # The per-session logs hold detailed bounded evidence; summary only.
        print("UNITY_R25_NATIVE_GAMEPLAY "+json.dumps({k:v for k,v in report.items() if k!="sessions"}|
            {"sessions":[{k:v for k,v in x.items() if k in ("label","pass","observed_ids","spanish_ids","native_ready","player_stopped","failure")} for x in report["sessions"]]},ensure_ascii=True),flush=True)

if __name__=="__main__":main()
