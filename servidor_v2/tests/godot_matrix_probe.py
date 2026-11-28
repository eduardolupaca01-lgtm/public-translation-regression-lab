"""Version-family acceptance, plus original game-loaded mixed PCKs."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

from godot_exported_probe import (export,extract_template,fixture_script,package,
    verify_fixture,run,sha,launch,wait_closed,memory,inference_count,require_quiet_memory,
    SIDE,BRIDGE,replace_once)

def mixed_script():
    text=fixture_script()
    text=replace_once(text,'    ja = make_label("おはようございます。",65)', '''    var filename=OS.get_executable_path().get_base_dir().path_join("ExtraDialogues.pck")
    if not check(ProjectSettings.load_resource_pack(filename,false),"original game could not load extra PCK"): return
    var message=FileAccess.get_file_as_string("res://extra_dialogue.txt").strip_edges()
    if not check(message=="おはようございます。","extra PCK dialogue missing"): return
    ja = make_label(message,65)''')
    text=replace_once(text,'    en.text="Next scene"','''    var filename2=OS.get_executable_path().get_base_dir().path_join("ExtraScenes.pck")
    if not check(ProjectSettings.load_resource_pack(filename2,false),"second extra PCK missing"): return
    en.text=FileAccess.get_file_as_string("res://next_dialogue.txt").strip_edges()''')
    return text

def generate_extras(editor,root,work):
    source=work/"extras-source";source.mkdir()
    (source/"project.godot").write_text("config_version=5\n",encoding="utf8")
    (source/"extra_dialogue.txt").write_text("おはようございます。",encoding="utf8")
    (source/"next_dialogue.txt").write_text("Next scene",encoding="utf8")
    script='''extends SceneTree
func _initialize():
    var args=OS.get_cmdline_user_args()
    var folder=args[0]
    for item in [["ExtraDialogues.pck","extra_dialogue.txt"],["ExtraScenes.pck","next_dialogue.txt"]]:
        var pack=PCKPacker.new()
        if pack.pck_start(folder.path_join(item[0]))!=OK or pack.add_file("res://"+item[1],"res://"+item[1])!=OK or pack.flush()!=OK:
            quit(1)
            return
    quit()
'''
    (source/"make.gd").write_text(script,encoding="utf8")
    run([editor,"--headless","--path",source,"--script","res://make.gd","--",root])
    for n in ("ExtraDialogues.pck","ExtraScenes.pck"):
        if not (root/n).is_file():raise RuntimeError("original fixture extra PCK missing")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--family",required=True)
    p.add_argument("--mixed",action="store_true")
    a=p.parse_args()
    os.environ["IA_GODOT_TEST_FAMILY"]=a.family
    editor=Path(os.environ["GODOT43"]).resolve()
    templates=Path(os.environ["GODOT43_TEMPLATES"]).resolve()
    bootstrap=Path(os.environ["GODOT43_SERVIDOR"]).resolve()
    worker=Path(os.environ["GODOT43_FIXTURE_WORKER"]).resolve()
    with tempfile.TemporaryDirectory(prefix="godot-family-",ignore_cleanup_errors=True) as tmp:
        work=Path(tmp)
        template=extract_template(templates,work)
        bundle=package(bootstrap,worker,work)
        for embedded in (False,True):
            sub=work/("embedded" if embedded else "external");sub.mkdir()
            exe=export(editor,template,sub,embedded,script=mixed_script() if a.mixed else None,version=a.family)
            if a.mixed:
                generate_extras(editor,exe.parent,sub)
                inspect=run([bootstrap,"--godot-inspect","--game",exe])
                if "pck_adicionales=2" not in inspect or "piloto_instalable=true" not in inspect:raise RuntimeError(inspect)
            verify_fixture(bootstrap,bundle,exe,sub,embedded,version=a.family)
        print("GODOT_R4_FAMILY_NATIVE_PASS",a.family,"mixed" if a.mixed else "standard",flush=True)
if __name__=="__main__":main()
