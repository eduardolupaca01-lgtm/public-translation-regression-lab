"""Native DFU R34 replay: two Say windows and the formerly English prompt.
Prior R32 output is installed by its exact existing bridge, then the
disposable fixture alone receives two additional native locale payloads.
"""
import argparse,json,os,re,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r25","r25_win","r26"):
    sys.path.insert(0,str(HERE.parent/part))
import native_gameplay as n
from run_windows import preflight
from windows_ocr import FileReader,scoped_reader
from frozen_bridge import load,validate_document,seed
import integrated as r
import quest_extension as ext
import plan as p
from player import ordinary,inspect,digest
from loose_catalog import _write_new

def words_for(text,patterns):
    tokens=re.findall(r"[\w]+",text,re.UNICODE);result=[]
    for pattern in patterns:
        matches=[t for t in tokens if re.search(pattern,ext.fold(t))]
        if not matches:raise ValueError("r34-native-anchor:"+pattern)
        if matches[0] not in result:result.append(matches[0])
    return tuple(result)

def specs(raw,intro,old_plan,rows,translated):
    result=n.message_specs(raw,intro,old_plan,translated,translated)
    if not translated:return result
    by={(row["quest"],row["id"]):row for row in rows}
    intro_row=by["_BRISIEN",1025];page=by["_TUTOR__",1012];spell=by["_TUTOR__",1025]
    def say(value,patterns):
        target=" ".join(value["answers"])
        return (value["quest"]+"."+str(value["id"]),target,words_for(target,patterns))
    new_intro=say(intro_row,(r"daggerfall",r"torment",r"cueva|caverna"))
    new_page=say(page,(r"escape",r"wasd",r"arma|ataqu"))
    out=[]
    for mid,expected,other,anchors,before,language in result:
        if mid==1010:before=(new_intro,)
        if mid==1013:before=(new_intro,new_page)
        if mid==1025:
            expected=" ".join(spell["answers"]);other=" ".join(spell["paragraphs"])
            anchors=words_for(expected,(r"hechiz|conjur|sortileg",r"backspace",r"libro|grimorio"))
            language="es"
        out.append((mid,expected,other,anchors,before,language))
    return out

def verify_dismissed(session,rows):
    by={(r["quest"],r["id"]):r for r in rows};seen=session.get("dismissed_native_messages",[])
    if [x["message"] for x in seen]!=["_BRISIEN.1025","_TUTOR__.1012"]:
        raise ValueError("r34-native-say-order")
    results=[]
    for value,key,patterns in zip(seen,(("_BRISIEN",1025),("_TUTOR__",1012)),
        ((r"daggerfall",r"torment",r"cueva|caverna"),(r"escape",r"wasd",r"arma|ataqu")),strict=True):
        row=by[key];expected=" ".join(row["answers"]);other=" ".join(row["paragraphs"])
        proof=n.g.text_evidence(value["ocr_text"],expected,other,words_for(expected,patterns),threshold=.62)
        if not proof["accepted"] or value.get("choice_pair_absent") is not True or value["native_parchment_score"]<.80:
            raise ValueError("r34-native-say-language")
        results.append({"message":value["message"],"language":"es","frame_sha256":value["frame_sha256"],**proof})
    return results

def replay(v,report):
    if os.name!="nt":raise RuntimeError("r34-windows-required")
    doc=p.discovery(p.read(v.discovery));candidate=p.translated(doc,p.read(v.plan))
    bridge=validate_document(load(v.bridge),p.R32_RUN,p.R32_COMMIT)
    previous=p.read(v.r32,2*1024*1024)
    if (previous.get("schema"),previous.get("run"),previous.get("commit"),previous.get("pass"))!=(
        "unity-r32-final-qa-v1",p.R32_RUN,p.R32_COMMIT,True):
        raise ValueError("r34-r32-native-provenance")
    if previous.get("preview_sha256")!=bridge["preview_sha256"] or previous.get("worker_sha256")!=bridge["proof"]["worker_sha256"] or previous.get("mono_native",{}).get("frozen_output_sha256")!=bridge["proof"]["installed_sha256"]:
        raise ValueError("r34-r32-bridge-link")
    report["plan_sha256"]=p.sha(candidate)
    with tempfile.TemporaryDirectory(prefix="unity-r34-native-") as d:
        root=Path(d);ocr=root/"ocr";ocr.mkdir()
        reader=FileReader(os.environ["R25_TESSERACT_EXE"],os.environ["R25_TESSDATA_DIR"],ocr,n.g.readings,os.environ)
        preflight(reader,report)
        archive=root/"classic.zip";assets=root/"classic"
        n.g.native.acquire_data(archive);n.g.native.extract(archive,assets)
        player,_=n.g.native.acquire_mode("windows-profile",root)
        info=inspect(player)
        if (info["version"],info["backend"],info["arch"])!=("2019.4.40f1","mono","x64"):raise ValueError("r34-player-profile")
        game=player.parent;gamefiles,_=n.g.native.stage_data(player,assets);arena=gamefiles/"ARENA2"
        raws=ext.source_files(game);raw=raws["_TUTOR__"];intro=raws["_BRISIEN"]
        if ext.discover(raws)!=doc["mono"]:raise ValueError("r34-runtime-source")
        original=n.snapshot(game);report["original_files"]=len(original)
        env=n.g.native.system_environment(os.environ);targets=None
        installed=False;changed=False;added=False
        old_plan=bridge["plans"]["quest"]
        old_locale=r.quest.render(raw,old_plan)
        payloads=ext.payloads(raws,old_plan,old_locale,candidate["mono"])
        story=r.target_path(game).with_name("_BRISIEN-LOC.txt")
        try:
            profiles=n.g.native.settings(player,gamefiles,root,"windows-profile")
            with scoped_reader(n.g,reader):
                n.run_session(player,root,profiles,arena,specs(raw,intro,old_plan,candidate["mono"],False),env,"original",report)
            if not n.unchanged(game,original):raise RuntimeError("r34-original-drift")
            n.remove_owned_profile(player,root,profiles)
            targets=seed(player,bridge);installed=True
            if targets["quest"].read_bytes()!=old_locale or story.exists() or story.is_symlink():
                raise ValueError("r34-prior-or-foreign-locale")
            r.base.menu.replace_exact(targets["quest"],old_locale,payloads["_TUTOR__"]);changed=True
            _write_new(story,payloads["_BRISIEN"]);added=True
            report["translated_locale_sha256"]={k:ext.sha(v) for k,v in payloads.items()}
            profiles=n.g.native.settings(player,gamefiles,root,"windows-profile")
            with scoped_reader(n.g,reader):
                n.run_session(player,root,profiles,arena,specs(raw,intro,old_plan,candidate["mono"],True),env,"translated",report)
            session=report["sessions"][-1];report["new_say_evidence"]=verify_dismissed(session,candidate["mono"])
            if session["spanish_ids"]!=list(n.EXTENDED_IDS):raise RuntimeError("r34-missing-spanish-prompt")
            if story.read_bytes()!=payloads["_BRISIEN"] or targets["quest"].read_bytes()!=payloads["_TUTOR__"]:
                raise RuntimeError("r34-runtime-locale-drift")
            if any(digest(targets[k])!=bridge["proof"]["installed_sha256"][k] for k in ("catalog","menu")):
                raise RuntimeError("r34-prior-runtime-drift")
        finally:
            # Never overwrite a foreign edit or delete an unowned file.
            if added:
                if not ordinary(story) or story.read_bytes()!=payloads["_BRISIEN"]:raise RuntimeError("r34-story-rollback-held")
                story.unlink();added=False
            if changed:
                r.base.menu.replace_exact(targets["quest"],payloads["_TUTOR__"],old_locale);changed=False
            if installed:
                if r.restore(player)["state"]!="restored":raise RuntimeError("r34-base-restore")
            report["originals_restored"]=n.unchanged(game,original) and not story.exists() and not r.target_path(game).exists()
        if not report["originals_restored"]:raise RuntimeError("r34-originals-drift")
        n.remove_owned_profile(player,root,profiles)
        profiles=n.g.native.settings(player,gamefiles,root,"windows-profile")
        with scoped_reader(n.g,reader):
            n.run_session(player,root,profiles,arena,specs(raw,intro,old_plan,candidate["mono"],False),env,"restored",report)
        sessions=report["sessions"]
        report["pass"]=(n.unchanged(game,original) and [s["label"] for s in sessions]==["original","translated","restored"]
            and all(s["pass"] and s["player_stopped"] for s in sessions)
            and sessions[1]["spanish_ids"]==list(n.EXTENDED_IDS) and len(report["new_say_evidence"])==2)
        report["ocr"]=reader.metrics()
        if not report["pass"]:raise RuntimeError("r34-native-gate")
def main():
    a=argparse.ArgumentParser()
    for name in ("discovery","plan","bridge","r32","out"):a.add_argument("--"+name,type=Path,required=True)
    v=a.parse_args();report={"schema":"unity-r34-native-mono-v1","pass":False,"sessions":[],"preflight":[],
        "all_versions_certified":False,"full_game_certified":False,"new_neural_inferences":0}
    try:replay(v,report)
    except BaseException as e:report["failure"]=type(e).__name__+":"+str(e)[:200];raise
    finally:
        p.write(v.out,report)
        print("UNITY_R34_NATIVE_MONO "+json.dumps({k:x for k,x in report.items() if k!="sessions"}|
            {"sessions":[{k:x for k,x in s.items() if k in ("label","pass","observed_ids","spanish_ids","failure")} for s in report["sessions"]]},ensure_ascii=True),flush=True)
if __name__=="__main__":main()
