"""Secretless replay of the exact frozen Servidor output on a real player."""
import argparse,json,os,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r25","r25_win"):sys.path.insert(0,str(HERE.parent/part))
import native_gameplay as n
from run_windows import preflight
from windows_ocr import FileReader,scoped_reader
from frozen_bridge import load,validate_document,seed
import integrated as r

def main():
    a=argparse.ArgumentParser();a.add_argument("--bridge",type=Path,required=True);a.add_argument("--out",type=Path,required=True);v=a.parse_args()
    if os.name!="nt":raise RuntimeError("windows-required")
    report={"schema":"unity-r26-frozen-native-v1","pass":False,"sessions":[],"preflight":[],
        "backend":"mono","unity":"2019.4.40f1","arch":"x64","all_versions_certified":False}
    reader=None
    try:
        doc=validate_document(load(v.bridge),os.environ["GITHUB_RUN_ID"],os.environ["GITHUB_SHA"])
        with tempfile.TemporaryDirectory(prefix="unity-r26-native-") as d:
            root=Path(d);audio_root=root/"ocr";audio_root.mkdir()
            reader=FileReader(os.environ["R25_TESSERACT_EXE"],os.environ["R25_TESSDATA_DIR"],audio_root,n.g.readings,os.environ)
            preflight(reader,report)
            archive=root/"classic.zip";assets=root/"classic"
            n.g.native.acquire_data(archive);data=n.g.native.extract(archive,assets)
            player,menu=n.g.native.acquire_mode("windows-profile",root)
            game=player.parent;gamefiles,inventory=n.g.native.stage_data(player,assets);arena=gamefiles/"ARENA2"
            raw=r.source_bytes(game);intro=n.inside(game,n.g.BRISIEN_REL).read_bytes()
            tracked=n.snapshot(game)
            report["tracked_original_files"]=len(tracked)
            report["data_files"]=inventory["data_files"]
            report["archive_sha256"]=data["archive_sha256"]
            report["frozen_output_sha256"]=doc["proof"]["installed_sha256"]
            report["preview_sha256"]=doc["preview_sha256"]
            env=n.g.native.system_environment(os.environ)
            try:
                targets=seed(player,doc)
                report["exact_frozen_output_installed"]=True
                profiles=n.g.native.settings(player,gamefiles,root,"windows-profile")
                with scoped_reader(n.g,reader):
                    n.run_session(player,root,profiles,arena,n.message_specs(raw,intro,doc["plans"]["quest"],True,True),env,"translated",report)
                if any(n.digest(p)!=doc["proof"]["installed_sha256"][k] for k,p in targets.items()):
                    raise RuntimeError("frozen-output-runtime-drift")
                if r.restore(player)["state"]!="restored":raise RuntimeError("native-restore")
                report["restored"]=not targets["catalog"].exists() and not targets["quest"].exists() and n.unchanged(game,tracked)
                if not report["restored"]:raise RuntimeError("native-original-drift")
                n.remove_owned_profile(player,root,profiles)
                profiles=n.g.native.settings(player,gamefiles,root,"windows-profile")
                with scoped_reader(n.g,reader):
                    n.run_session(player,root,profiles,arena,n.message_specs(raw,intro,doc["plans"]["quest"],False,False),env,"restored",report)
            finally:
                state=r.status(player)["state"]
                if state in ("installed","pending"):r.restore(player)
                report["originals_unchanged"]=n.unchanged(game,tracked)
            sessions=report["sessions"]
            report["pass"]=(report.get("restored") is True and report["originals_unchanged"] and report.get("exact_frozen_output_installed") is True
                and [s["label"] for s in sessions]==["translated","restored"]
                and all(s["pass"] and s["player_stopped"] for s in sessions)
                and sessions[0]["spanish_ids"]==list(n.EXPECTED_TRANSLATED)
                and sessions[1]["observed_ids"]==[1010] and not sessions[1]["spanish_ids"])
            if not report["pass"]:raise RuntimeError("r26-native-gate")
    except BaseException as error:
        report["failure"]=type(error).__name__+":"+str(error)[:220]
        report["pass"]=False;raise
    finally:
        if reader is not None:report["ocr"]=reader.metrics()
        v.out.write_text(json.dumps(report,ensure_ascii=True,indent=2),encoding="utf8")
        print("UNITY_R26_NATIVE_BRIDGE "+json.dumps({k:x for k,x in report.items() if k!="sessions"}|
            {"sessions":[{k:x for k,x in s.items() if k in ("label","pass","observed_ids","spanish_ids","failure")} for s in report["sessions"]]},ensure_ascii=True),flush=True)
if __name__=="__main__":main()
