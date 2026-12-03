"""RA08 build evidence authorizes a trial, never game certification."""
import hashlib
import json
import re
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent/"unity_ra"
DIGEST=re.compile(r"^[0-9a-f]{64}$")
PINNED_LOADER={
    "x86":"37651c79e40d6f909572a4f461ac25350bb3ef8fe7fbd29f1aa8791a33b84c82",
    "x64":"82f9878551030f54657792c0740d9d51a09500eeae1fba21106b0c441e6732c4",
}
FIELDS={"ID","Version","Backend","Arch","Loader","ArchiveSHA256","BuildEvidenceSHA256"}
PLUGIN="BepInEx/plugins/UnityRA/UnityRA.Mono.dll"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def fail(reason):
    raise RuntimeError("IA_UNITY_RA_EXPERIMENTAL_"+reason)

def unique_object(pairs):
    d={}
    for k,v in pairs:
        if k in d:fail("DUPLICATE_KEY")
        d[k]=v
    return d

def parse(raw):
    return json.loads(raw,object_pairs_hook=unique_object)

def read_experimental_catalog(root=ROOT):
    pins=parse((root/"experimental_profiles.json").read_bytes())
    if not isinstance(pins,list) or len(pins)!=2:fail("CATALOG")
    seen=set()
    for pin in pins:
        if not isinstance(pin,dict) or set(pin)!=FIELDS or not all(isinstance(v,str) for v in pin.values()):fail("FIELDS")
        a=pin["Arch"]
        if a not in PINNED_LOADER or a in seen or pin["ID"]!="ra08-mono-"+a or pin["Version"]!="2019.4.40f1" or pin["Backend"]!="Mono" or pin["Loader"]!="bepinex5-mono":fail("PROFILE")
        if not all(DIGEST.fullmatch(pin[k]) for k in ("ArchiveSHA256","BuildEvidenceSHA256")):fail("HASH")
        seen.add(a)
    return pins

def validate_experimental(assets, root=ROOT):
    pins=read_experimental_catalog(root)
    if set(k for k in assets if k.startswith("unity-ra/"))!={"unity-ra/"+pin["ID"]+".zip" for pin in pins}:fail("ARCHIVES")
    for pin in pins:
        ident=pin["ID"]
        raw=(root/"experimental-builds"/(ident+".json")).read_bytes()
        if sha(raw)!=pin["BuildEvidenceSHA256"]:fail("BUILD_EVIDENCE")
        e=parse(raw)
        expected={"schema":"unity-ra08-experimental-build-v1","profile":ident,"version":pin["Version"],"backend":"Mono","arch":pin["Arch"],"loader":pin["Loader"],"archive_sha256":pin["ArchiveSHA256"],"loader_sha256":PINNED_LOADER[pin["Arch"]],"runtime_tested":False}
        if not isinstance(e,dict) or set(e)!=set(expected)|{"plugin_sha256","references_sha256"} or any(e.get(k)!=v for k,v in expected.items()) or e["runtime_tested"] is not False:fail("BUILD_RECORD")
        if not all(isinstance(e[k],str) and DIGEST.fullmatch(e[k]) for k in ("plugin_sha256","references_sha256")):fail("BUILD_HASH")
        path=assets["unity-ra/"+ident+".zip"]
        if digest(path)!=e["archive_sha256"]:fail("ARCHIVE_HASH")
        with zipfile.ZipFile(path) as z:
            if sha(z.read(PLUGIN))!=e["plugin_sha256"]:fail("PLUGIN_HASH")
    return pins
