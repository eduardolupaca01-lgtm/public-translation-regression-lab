"""RA07 release gate: review records are pinned in source, not user/game claims.

A reviewed record is necessary, not proof by itself. Do not fabricate it from
synthetic fixtures. The maintainer must inspect the referenced real QA evidence.
"""
import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "unity_ra"
HEX = re.compile(r"[0-9a-f]{64}\Z")
VERSION = re.compile(r"[1-9][0-9]{0,3}\.[0-9]{1,3}\.[0-9]{1,4}(?:[abfp][0-9]{1,5})?(?:c[0-9]{1,5})?\Z")
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}\Z")
RUN = re.compile(r"https://github\.com/eduardolupaca01-lgtm/public-translation-regression-lab/actions/runs/[0-9]+\Z")
CHECKS = frozenset(("actual_unity_player", "loader_started", "native_dialogue",
                    "native_choices", "native_menu", "editable_fields_unchanged",
                    "real_opus_ja_es", "real_opus_en_es", "startup_gate",
                    "cache_reopen", "restore_verified", "originals_unchanged",
                    "license_reviewed"))
FIELDS = {"ID","Version","Backend","Arch","Loader","ArchiveSHA256","AcceptanceSHA256"}
ENGINE_NAMES = {"model.bin","config.json","source.spm","target.spm","shared_vocabulary.json",
                "source_vocabulary.json","target_vocabulary.json","OPUS_LICENSE.txt","vocabulary.json"}

def fail(code):
    raise RuntimeError("IA_UNITY_RA_" + code)

def is_sha(v):
    return isinstance(v,str) and HEX.fullmatch(v) is not None

def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out:fail("JSON_DUPLICATE")
        out[k]=v
    return out

def ordinary(p):
    try:
        s=p.lstat()
        return stat.S_ISREG(s.st_mode) and not getattr(s,"st_file_attributes",0)&0x400
    except OSError:return False

def raw_record(p,cap):
    if not ordinary(p) or not 0<p.stat().st_size<=cap:fail("RECORD_MISSING")
    raw=p.read_bytes()
    if len(raw)>cap:fail("RECORD_LIMIT")
    return raw

def parsed(raw):
    try:return json.loads(raw,object_pairs_hook=unique)
    except (ValueError,UnicodeError):fail("JSON_INVALID")

def sha_file(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def read_catalog(path=None):
    pins=parsed(raw_record(path or ROOT/"certified_profiles.json",65536))
    if not isinstance(pins,list) or len(pins)>8:fail("CATALOG_INVALID")
    ids=set();tuples=set()
    for p in pins:
        if not isinstance(p,dict) or set(p)!=FIELDS or not all(isinstance(v,str) for v in p.values()):fail("CATALOG_INVALID")
        if not ID.fullmatch(p["ID"]) or not VERSION.fullmatch(p["Version"]) or p["Arch"] not in ("x86","x64") or not is_sha(p["ArchiveSHA256"]) or not is_sha(p["AcceptanceSHA256"]):fail("CATALOG_INVALID")
        backend=p["Backend"];loader=p["Loader"]
        if not (backend=="Mono" and loader in ("bepinex5-mono","mono-legacy-review") or backend=="IL2CPP" and loader=="bepinex6-il2cpp"):fail("CATALOG_INVALID")
        t=(p["Version"],backend,p["Arch"])
        if p["ID"] in ids or t in tuples:fail("CATALOG_AMBIGUOUS")
        ids.add(p["ID"]);tuples.add(t)
    return pins

def engine_hashes(checks):
    return {n:h for n,h in checks.items() if n=="IATraductora.exe" or any(
        n=="models/opus_"+lang+"_es/"+f for lang in ("ja","en") for f in ENGINE_NAMES)}

def validate_evidence(pin,archive,checks,records=None):
    root=records or ROOT/"acceptance"
    raw=raw_record(root/(pin["ID"]+".json"),65536)
    if hashlib.sha256(raw).hexdigest()!=pin["AcceptanceSHA256"]:fail("ACCEPTANCE_SHA")
    e=parsed(raw)
    required={"schema","profile","version","backend","arch","loader","archive_sha256","plugin_sha256",
              "fixture_sha256","engine_sha256","run_url","host","checks","review"}
    if not isinstance(e,dict) or set(e)!=required or e["schema"]!="unity-ra-real-acceptance-v1":fail("ACCEPTANCE_SCHEMA")
    for k,p in (("profile","ID"),("version","Version"),("backend","Backend"),("arch","Arch"),("loader","Loader"),("archive_sha256","ArchiveSHA256")):
        if e[k]!=pin[p]:fail("ACCEPTANCE_PROFILE_MISMATCH")
    if e["host"] not in ("windows-10","windows-11","windows-server-2022") or not isinstance(e["run_url"],str) or not RUN.fullmatch(e["run_url"]):fail("ACCEPTANCE_HOST")
    if e["review"]!="reviewed-real-player" or not is_sha(e["fixture_sha256"]) or not is_sha(e["plugin_sha256"]):fail("ACCEPTANCE_REVIEW")
    if not isinstance(e["checks"],dict) or set(e["checks"])!=CHECKS or any(v is not True for v in e["checks"].values()):fail("ACCEPTANCE_CHECKS")
    hashes=engine_hashes(checks)
    if e["engine_sha256"]!=hashes or not hashes or not all(is_sha(v) for v in hashes.values()):fail("ACCEPTANCE_ENGINE_CHANGED")
    for lang in ("ja","en"):
        for name in ("model.bin","source.spm","target.spm","config.json","OPUS_LICENSE.txt"):
            if "models/opus_"+lang+"_es/"+name not in hashes:fail("ACCEPTANCE_ENGINE_INCOMPLETE")
    if "IATraductora.exe" not in hashes:fail("ACCEPTANCE_ENGINE_INCOMPLETE")
    if not ordinary(archive) or archive.stat().st_size>128<<20 or sha_file(archive)!=pin["ArchiveSHA256"]:fail("ACCEPTANCE_ARCHIVE_CHANGED")
    plugin="BepInEx/plugins/UnityRA/UnityRA."+pin["Backend"]+".dll"
    try:
        with zipfile.ZipFile(archive) as z:
            matches=[i for i in z.infolist() if i.filename==plugin]
            if len(matches)!=1 or not 0<matches[0].file_size<=64<<20:fail("ACCEPTANCE_PLUGIN_MISSING")
            with z.open(matches[0]) as f:
                if hashlib.file_digest(f,"sha256").hexdigest()!=e["plugin_sha256"]:fail("ACCEPTANCE_PLUGIN_CHANGED")
    except (OSError,zipfile.BadZipFile):fail("ACCEPTANCE_ARCHIVE_INVALID")

def validate_release(assets,checks,require=False,pins=None,records=None):
    pins=read_catalog() if pins is None else pins
    names={n for n in assets if n.startswith("unity-ra/")}
    expected={"unity-ra/"+p["ID"]+".zip" for p in pins}
    if names!=expected:fail("CERTIFIED_ARCHIVES_INCOMPLETE")
    if require and {p["Backend"] for p in pins}!={"Mono","IL2CPP"}:fail("RELEASE_CERTIFICATION_INCOMPLETE")
    for p in pins:
        validate_evidence(p,assets["unity-ra/"+p["ID"]+".zip"],checks,records)
    return len(pins)
