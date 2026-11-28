"""Build the *original* synthetic Godot 3.0 PCK with its official headless editor.

This is a test fixture, not a translator release. 3.0's Windows editor can
hang when exporting in CI; Godot 3.0 docs support exporting a standalone
PCK and running it with the matching original platform release template.
No custom project.binary, no simulated engine, and no test assertions skipped.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import zipfile

from godot_classic_windows_probe import prepare_source, fixture_source_fingerprint, sha

VERSION="3.0.6"
ASSETS={
    "headless":("Godot_v3.0.6-stable_linux_headless.64.zip",22472237,"linux_headless.64"),
    "x11":("Godot_v3.0.6-stable_x11.64.zip",20875474,"x11.64"),
}
URL="https://github.com/godotengine/godot-builds/releases/download/3.0.6-stable/"

def official_editor(work,kind):
    asset,size,member_token=ASSETS[kind]
    archive=work/asset
    subprocess.run(["curl","--fail","-LsS","--retry","2","--max-time","180",URL+asset,"-o",str(archive)],check=True)
    if archive.stat().st_size!=size:
        raise RuntimeError("Official editor release length differs")
    # The legacy release has no upstream checksum. Log the digest of
    # the exact official HTTPS asset, never claim it is a published pin.
    digest=hashlib.sha512(archive.read_bytes()).hexdigest()
    if kind=="headless" and digest!="a5a09d1dc8d44b47e6188356e0f510a297a302ebd3400654cbf927cc0a4af0d16d671ae5f6e9473d4905d475670988416666316d1f00d8943b5d45ecfae5e632":
        raise RuntimeError("Official headless asset differs from previously observed SHA512")
    print("GODOT_30_OFFICIAL_EDITOR_SHA512",kind,digest,flush=True)
    binary=work/("godot-"+kind)
    with zipfile.ZipFile(archive) as z:
        members=[x for x in z.infolist() if not x.is_dir() and member_token in Path(x.filename).name]
        if len(members)!=1:raise RuntimeError("Official headless archive layout differs")
        with z.open(members[0]) as src,binary.open("xb") as dst:shutil.copyfileobj(src,dst)
    binary.chmod(0o700)
    p=subprocess.run([str(binary),"--version"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace",timeout=30)
    if p.returncode not in (0,255) or not any(t==VERSION+".stable" or t.startswith(VERSION+".stable.") for t in p.stdout.split()):
        raise RuntimeError("Wrong headless runtime: "+p.stdout)
    p=subprocess.run([str(binary),"--help"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace",timeout=30)
    if "--export" not in p.stdout:raise RuntimeError("Official binary lacks editor export support")
    return binary

def editor_environment(work):
    # 3.0.6 EditorSettings.create() changes into each XDG base directory
    # before creating its godot subfolder. Modern clean runners need not
    # have ~/.cache at all. Prepare private, writable bases explicitly.
    env=dict(os.environ,LIBGL_ALWAYS_SOFTWARE="1",GALLIUM_DRIVER="llvmpipe",LP_NUM_THREADS="2")
    for key,sub in (("HOME","home"),("XDG_CONFIG_HOME","config"),("XDG_DATA_HOME","data"),("XDG_CACHE_HOME","cache")):
        folder=work/sub
        folder.mkdir()
        env[key]=str(folder)
    for rel in ("config/godot/projects","data/godot/templates","cache/godot"):
        (work/rel).mkdir(parents=True,exist_ok=True)
    print("GODOT_30_PRIVATE_EDITOR_DIRS_READY",flush=True)
    return env

def export_attempt(output,work,kind):
    editor=official_editor(work,kind)
    env=editor_environment(work)
    project=work/"project"
    prepare_source(project,VERSION,exported=True)
    sources=fixture_source_fingerprint(project)
    (project/"export_presets.cfg").write_text('''[preset.0]
name="Classic PCK"
platform="Windows Desktop"
runnable=false
custom_features=""
export_filter="all_resources"
include_filter=""
exclude_filter=""
export_path=""
[preset.0.options]
binary_format/64_bits=true
texture_format/s3tc=true
texture_format/etc=false
texture_format/etc2=false
''',encoding="utf8")
    pack=output/"Game.pck"
    log=work/"export.log"
    command=[str(editor),"--path",str(project),"--verbose","--export","Classic PCK",str(pack)]
    if kind=="x11":
        if not shutil.which("xvfb-run"):raise RuntimeError("Xvfb is missing on the QA runner")
        command=["xvfb-run","-a","-s","-screen 0 1280x720x24"]+command
    with log.open("wb") as out:
        proc=subprocess.Popen(command,cwd=project,env=env,stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            code=proc.wait(timeout=180)
        except subprocess.TimeoutExpired:
            import signal
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            proc.wait(timeout=10)
            raise RuntimeError("Official 3.0 "+kind+" export timed out:\n"+log.read_text("utf8",errors="replace")[-16000:])
    text=log.read_text("utf8",errors="replace")
    print(text[-16000:],flush=True)
    if code!=0 or not pack.is_file() or "Project export failed" in text or "SCRIPT ERROR" in text or "Parse Error" in text:
        raise RuntimeError("Official 3.0 PCK export failed, exit "+str(code))
    with pack.open("rb") as f:header=f.read(88)
    if len(header)!=88 or struct.unpack_from("<4I",header)!=(0x43504447,1,3,0) or not struct.unpack_from("<I",header,84)[0]:
        raise RuntimeError("Official 3.0 export header mismatch")
    if fixture_source_fingerprint(project)!=sources:raise RuntimeError("Export altered original fixture source")
    receipt={"schema":"ia-godot-30-official-qa-pack-v1","version":VERSION,"commit":os.environ["GITHUB_SHA"],
             "sources":sources,"pck_sha256":sha(pack),"pck_size":pack.stat().st_size,"editor_kind":kind}
    (output/"receipt.json").write_text(json.dumps(receipt,sort_keys=True),encoding="utf8")
    print("GODOT_30_OFFICIAL_PCK_EXPORT_PASS",receipt["pck_sha256"],flush=True)

def export_pack(output,work):
    # Both official editors are the exact 3.0.6 version. If the old
    # headless renderer fails its preview/exit path, try the official X11
    # editor on software GL, in a completely independent scratch tree.
    # Never pass a failed export or reuse a partial PCK.
    for kind in ("headless","x11"):
        attempt=work/kind
        attempt.mkdir()
        result=attempt/"output"
        result.mkdir()
        try:
            export_attempt(result,attempt,kind)
        except (RuntimeError,subprocess.SubprocessError) as exc:
            print("GODOT_30_OFFICIAL_EXPORT_ATTEMPT_FAILED",kind,str(exc),flush=True)
            if kind=="x11":raise
            continue
        for name in ("Game.pck","receipt.json"):
            shutil.copyfile(result/name,output/name)
        print("GODOT_30_ORIGINAL_PACK_TRANSFER_READY",kind,flush=True)
        return
    raise RuntimeError("No successful official Godot 3.0 export")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    output=args.out.resolve()
    output.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="godot-30-export-") as tmp:
        export_pack(output,Path(tmp))
if __name__=="__main__":main()
