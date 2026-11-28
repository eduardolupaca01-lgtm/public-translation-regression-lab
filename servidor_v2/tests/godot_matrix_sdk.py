"""Download only exact official Godot release assets, verify before extraction."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

VERSIONS={
 "4.0.4":(53086948,794649841),
 "4.1.4":(55070494,819991135),
 "4.2.2":(48710790,894856756),
 "4.3":(57381972,1073228327),
 "4.4.1":(69065928,1206040900),
 "4.5.1":(76685794,1355592535),
 "4.6.3":(79844616,1255918323),
 "4.7.2":(86013866,1281349702),
}
def download(version,folder):
    folder=Path(folder).resolve()
    folder.mkdir(parents=True,exist_ok=True)
    prefix="Godot_v"+version+"-stable"
    base="https://github.com/godotengine/godot-builds/releases/download/"+version+"-stable/"
    names=(prefix+"_win64.exe.zip",prefix+"_export_templates.tpz")
    expected={}
    if version!="4.0.4":
        sums=folder/"SHA512-SUMS.txt"
        subprocess.run(["curl.exe","--fail","-LsS","--retry","2","--max-time","180",base+sums.name,"-o",str(sums)],check=True)
        for line in sums.read_text("utf8").splitlines():
            m=re.fullmatch(r"([0-9a-fA-F]{128})\s+\*?(.+)",line.strip())
            if m and m[2] in names:
                if m[2] in expected:raise RuntimeError("duplicate checksum")
                expected[m[2]]=m[1].lower()
        if set(expected)!=set(names):raise RuntimeError("official checksums missing")
    for name,size in zip(names,VERSIONS[version]):
        target=folder/name
        subprocess.run(["curl.exe","--fail","-LsS","--retry","2","--max-time","900",base+name,"-o",str(target)],check=True)
        if target.stat().st_size!=size:raise RuntimeError("release asset length differs")
        with target.open("rb") as f:sha512=hashlib.file_digest(f,"sha512").hexdigest()
        if name in expected and sha512!=expected[name]:raise RuntimeError("official SHA512 differs")
        if version=="4.0.4" and name==names[0]:
            with target.open("rb") as f:digest=hashlib.file_digest(f,"sha256").hexdigest()
            if digest!="21231ea4e3d2898bd610ebc3883a023eb0214510fe1eecf659f8997b6852282a":raise RuntimeError("4.0.4 editor pin differs")
        print("GODOT_MATRIX_ASSET",version,name,"upstream_sha512" if name in expected else "legacy_release_length_and_version",sha512,flush=True)
    editor=folder/(prefix+"_win64.exe")
    with zipfile.ZipFile(folder/names[0]) as z:
        choices=[x for x in z.infolist() if Path(x.filename).name==editor.name]
        if len(choices)!=1:raise RuntimeError("editor layout")
        with z.open(choices[0]) as src,editor.open("xb") as dst:shutil.copyfileobj(src,dst)
    version_text=subprocess.check_output([str(editor),"--version"],text=True,errors="replace").strip()
    if not version_text.startswith(version+".stable"):raise RuntimeError("editor version differs: "+version_text)
    return editor,folder/names[1]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--version",choices=VERSIONS,required=True)
    p.add_argument("--folder",type=Path,required=True)
    a=p.parse_args()
    editor,templates=download(a.version,a.folder)
    with open(os.environ["GITHUB_ENV"],"a",encoding="utf8") as f:
        f.write("GODOT43="+str(editor)+"\nGODOT43_TEMPLATES="+str(templates)+"\n")
if __name__=="__main__":main()
