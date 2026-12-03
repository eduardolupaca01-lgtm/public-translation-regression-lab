#!/usr/bin/env python3
"""Compile genuine Mono adapters; never publish Unity reference assemblies."""
from __future__ import annotations
import argparse
import hashlib
import io
import json
import stat
import subprocess
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from unity_ra_experimental import PINNED_LOADER, PLUGIN, sha, validate_experimental

BASE=Path(__file__).resolve().parent.parent
VERSION="5.4.23.5"
REF_URL="https://unity.bepinex.dev/libraries/2019.4.40.zip"
SOURCE_URL="https://github.com/BepInEx/BepInEx/tree/v"+VERSION
LIMIT=128*1024*1024
LICENSE_PATH=BASE/"tools/licenses/BepInEx-5.4.23.5.LICENSE.txt"
# Exact Git blob identity from the upstream v5.4.23.5 tag, not a keyword guess.
LICENSE_BLOB_SHA1="95d9ddeceb34ca0ec1cc794e13a3af0c18bd53f2"

def verified_loader_license(path=LICENSE_PATH):
    if path.is_symlink() or not path.is_file():raise RuntimeError("RA08_LOADER_LICENSE_MISSING")
    if path.stat().st_size>1024*1024:raise RuntimeError("RA08_LOADER_LICENSE_LIMIT")
    raw=path.read_bytes().replace(b"\r\n",b"\n")
    blob=hashlib.sha1(b"blob "+str(len(raw)).encode("ascii")+b"\0"+raw).hexdigest()
    if blob!=LICENSE_BLOB_SHA1:raise RuntimeError("RA08_LOADER_LICENSE_HASH")
    return raw

def add_loader_notices(payload,loader):
    # Always include the exact upstream BepInEx license even if another
    # dependency already provides a LICENSE file in the release archive.
    for n,b in entries(loader):
        if not n.startswith("BepInEx/core/") and PurePosixPath(n).name.lower().startswith(("license","licence","notice","copying")):
            payload["BepInEx/core/RA08-Upstream-"+PurePosixPath(n).name]=b
    payload["BepInEx/core/RA08-BepInEx-LICENSE.txt"]=verified_loader_license()
    payload["BepInEx/core/RA08-THIRD-PARTY-NOTICES.txt"]=(
        "BepInEx "+VERSION+" (MIT); upstream binaries unmodified.\n"
        "Other bundled dependencies retain their respective licenses; upstream notices preserved.\n"
        "Corresponding source and dependency notices: "+SOURCE_URL+"\n"
        "Release: https://github.com/BepInEx/BepInEx/releases/tag/v"+VERSION+"\n"
        "Unity reference assemblies are not distributed.\n"
        "RA08 is an experimental adapter; real game acceptance has not been established.\n").encode()


def download(url, cap=LIMIT):
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Servidor-RA08-build"}),timeout=90) as response:
        if not response.geturl().startswith("https://"):raise RuntimeError("RA08_HTTPS_REQUIRED")
        data=response.read(cap+1)
    if not 0<len(data)<=cap:raise RuntimeError("RA08_DOWNLOAD_LIMIT")
    return data

def entries(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        total=0;seen=set()
        for f in z.infolist():
            if f.is_dir():continue
            n=f.filename
            pp=PurePosixPath(n)
            if not n or "\\" in n or ":" in n or pp.is_absolute() or str(pp)!=n or ".." in pp.parts or n.casefold() in seen:raise RuntimeError("RA08_ZIP_PATH")
            mode=f.external_attr>>16
            if stat.S_IFMT(mode) not in (0,stat.S_IFREG):raise RuntimeError("RA08_ZIP_TYPE")
            seen.add(n.casefold())
            total+=f.file_size
            if total>256*1024*1024 or f.file_size>64*1024*1024 or len(seen)>5000:raise RuntimeError("RA08_ZIP_LIMIT")
            if f.file_size:yield n,z.read(f)

def write_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    raw=(json.dumps(value,sort_keys=True,separators=(",",":"))+"\n").encode("utf-8")
    path.write_bytes(raw)
    return sha(raw)

def compile_adapter(out,arch,refs,refs_sha):
    loader=download(f"https://github.com/BepInEx/BepInEx/releases/download/v{VERSION}/BepInEx_win_{arch}_{VERSION}.zip",32*1024*1024)
    if sha(loader)!=PINNED_LOADER[arch]:raise RuntimeError("RA08_LOADER_SHA256")
    payload={n:b for n,b in entries(loader) if n in ("winhttp.dll","doorstop_config.ini",".doorstop_version") or n.startswith("BepInEx/core/")}
    if not {"winhttp.dll","doorstop_config.ini","BepInEx/core/BepInEx.dll"}<=set(payload):raise RuntimeError("RA08_LOADER_FILES")
    work=out/"private-build"/arch
    for n,b in payload.items():
        q=work/n;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(b)
    target=work/"plugin"
    subprocess.run(["dotnet","build",str(BASE/"unity_ra_native/mono/UnityRA.Mono.csproj"),"-c","Release","-o",str(target),
                    "-p:GameReferences="+str(refs),"-p:LoaderReferences="+str(work/"BepInEx/core"),
                    "-p:EnableReflectionUI=true","-p:EnableUGUI=false","-p:EnableTMP=false","-p:EnableTextMesh=true",
                    "-p:EnableLegacyInput=false","-p:EnableToolkit=false","-p:EnableNgui=false",
                    "-p:ContinuousIntegrationBuild=true"],check=True)
    dll=(target/"UnityRA.Mono.dll").read_bytes()
    if not dll.startswith(b"MZ") or b"BSJB" not in dll:raise RuntimeError("RA08_PLUGIN_NOT_MANAGED")
    payload[PLUGIN]=dll
    add_loader_notices(payload,loader)
    ident="ra08-mono-"+arch
    archive=out/"archives"/(ident+".zip")
    archive.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive,"x",zipfile.ZIP_DEFLATED) as z:
        for n,b in sorted(payload.items()):
            zi=zipfile.ZipInfo(n,(2026,1,1,0,0,0));zi.compress_type=zipfile.ZIP_DEFLATED;zi.external_attr=(stat.S_IFREG|0o644)<<16
            z.writestr(zi,b)
    archive_sha=sha(archive.read_bytes())
    evidence={"schema":"unity-ra08-experimental-build-v1","profile":ident,"version":"2019.4.40f1","backend":"Mono","arch":arch,"loader":"bepinex5-mono","archive_sha256":archive_sha,"plugin_sha256":sha(dll),"loader_sha256":PINNED_LOADER[arch],"references_sha256":refs_sha,"runtime_tested":False}
    h=write_json(out/"experimental-builds"/(ident+".json"),evidence)
    return {"ID":ident,"Version":"2019.4.40f1","Backend":"Mono","Arch":arch,"Loader":"bepinex5-mono","ArchiveSHA256":archive_sha,"BuildEvidenceSHA256":h}

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path,required=True);a=ap.parse_args()
    verified_loader_license()
    print("RA08_LOADER_LICENSE_VERIFIED_MIT",flush=True)
    out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    refs=out/"private-build"/"references";refs.mkdir(parents=True)
    raw=download(REF_URL)
    refs_sha=sha(raw);print("RA08_REFERENCE_ARCHIVE_SHA256",refs_sha,flush=True)
    seen=set()
    for n,b in entries(raw):
        name=PurePosixPath(n).name
        if not name.lower().endswith(".dll"):continue
        if name.casefold() in seen:raise RuntimeError("RA08_REFERENCE_DUPLICATE")
        seen.add(name.casefold());(refs/name).write_bytes(b)
    if not all((refs/n).is_file() for n in ("UnityEngine.CoreModule.dll","UnityEngine.TextRenderingModule.dll")):raise RuntimeError("RA08_REFERENCE_MODULES")
    pins=[compile_adapter(out,arch,refs,refs_sha) for arch in ("x86","x64")]
    write_json(out/"experimental_profiles.json",pins)
    validate_experimental({"unity-ra/"+q.name:q for q in (out/"archives").glob("*.zip")},out)
    print("RA08_REAL_MANAGED_ADAPTERS_BUILT_NOT_RUNTIME_CERTIFIED",flush=True)
if __name__=="__main__":main()
