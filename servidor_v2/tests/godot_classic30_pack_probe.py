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
ASSET="Godot_v3.0.6-stable_linux_headless.64.zip"
ASSET_SIZE=22472237
URL="https://github.com/godotengine/godot-builds/releases/download/3.0.6-stable/"+ASSET

def official_headless(work):
    archive=work/ASSET
    subprocess.run(["curl","--fail","-LsS","--retry","2","--max-time","180",URL,"-o",str(archive)],check=True)
    if archive.stat().st_size!=ASSET_SIZE:
        raise RuntimeError("Official headless release length differs")
    # The legacy release has no upstream checksum. Log the digest of
    # the exact official HTTPS asset, never claim it is a published pin.
    print("GODOT_30_OFFICIAL_HEADLESS_SHA512",hashlib.sha512(archive.read_bytes()).hexdigest(),flush=True)
    binary=work/"godot-headless"
    with zipfile.ZipFile(archive) as z:
        members=[x for x in z.infolist() if not x.is_dir() and "linux_headless.64" in Path(x.filename).name]
        if len(members)!=1:raise RuntimeError("Official headless archive layout differs")
        with z.open(members[0]) as src,binary.open("xb") as dst:shutil.copyfileobj(src,dst)
    binary.chmod(0o700)
    p=subprocess.run([str(binary),"--version"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace",timeout=30)
    if p.returncode not in (0,255) or not any(t==VERSION+".stable" or t.startswith(VERSION+".stable.") for t in p.stdout.split()):
        raise RuntimeError("Wrong headless runtime: "+p.stdout)
    p=subprocess.run([str(binary),"--help"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace",timeout=30)
    if "--export" not in p.stdout:raise RuntimeError("Official binary lacks editor export support")
    return binary

def export_pack(output,work):
    editor=official_headless(work)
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
    # Use the official Linux headless *editor* with an absolute output
    # path, capture to a file and wait for the actual process, not a pipe.
    with log.open("wb") as out:
        proc=subprocess.Popen([str(editor),"--path",str(project),"--verbose","--export","Classic PCK",str(pack)],cwd=project,stdout=out,stderr=subprocess.STDOUT)
        try:
            code=proc.wait(timeout=180)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
            raise RuntimeError("Official 3.0 headless export timed out:\n"+log.read_text("utf8",errors="replace")[-16000:])
    text=log.read_text("utf8",errors="replace")
    print(text[-16000:],flush=True)
    if code!=0 or not pack.is_file() or "Project export failed" in text or "SCRIPT ERROR" in text or "Parse Error" in text:
        raise RuntimeError("Official 3.0 PCK export failed, exit "+str(code))
    with pack.open("rb") as f:header=f.read(88)
    if len(header)!=88 or struct.unpack_from("<4I",header)!=(0x43504447,1,3,0) or not struct.unpack_from("<I",header,84)[0]:
        raise RuntimeError("Official 3.0 export header mismatch")
    if fixture_source_fingerprint(project)!=sources:raise RuntimeError("Export altered original fixture source")
    receipt={"schema":"ia-godot-30-official-qa-pack-v1","version":VERSION,"commit":os.environ["GITHUB_SHA"],
             "sources":sources,"pck_sha256":sha(pack),"pck_size":pack.stat().st_size}
    (output/"receipt.json").write_text(json.dumps(receipt,sort_keys=True),encoding="utf8")
    print("GODOT_30_OFFICIAL_PCK_EXPORT_PASS",receipt["pck_sha256"],flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    output=args.out.resolve()
    output.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="godot-30-export-") as tmp:
        export_pack(output,Path(tmp))
if __name__=="__main__":main()
