"""Exact MT v1.05 presentation preference. Never modify save slots or binaries.

The verified settings loader uses system.WindowMode and passes 0 to the
captioned-window path, 1 to monitor-sized borderless, 2 to exclusive mode.
Only an existing, unambiguous JSON field is changed, with an exact backup.
"""
import json,os,re
from pathlib import Path
from lpkg import atomic,regular,dir_safe,digest,require

def unique_pairs(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError("SETTINGS_DUPLICATE_KEY")
        out[k]=v
    return out

def parse(raw):
    return json.loads(raw.decode("utf-8-sig"),object_pairs_hook=unique_pairs,parse_constant=lambda _: (_ for _ in ()).throw(ValueError("SETTINGS_INVALID_NUMBER")))

def window_patch(raw):
    obj=parse(raw)
    require(isinstance(obj,dict) and isinstance(obj.get("system"),dict),"SETTINGS_SCHEMA")
    mode=obj["system"].get("WindowMode")
    require(type(mode) in (int,float) and mode in (0,1,2),"SETTINGS_MODE")
    if mode!=2:return raw,mode
    # Preserve all other bytes (including BOM, formatting and values).
    rx=rb'("WindowMode"\s*:\s*)2(?:\.0+)?(?=\s*[,}])'
    require(len(re.findall(rx,raw))==1,"SETTINGS_FIELD_AMBIGUOUS")
    result=re.sub(rx,rb'\g<1>0',raw,count=1)
    obj["system"]["WindowMode"]=0
    require(parse(result)==obj,"SETTINGS_ONLY_MODE")
    return result,mode

def prefer_window(side,enabled,guard,profile=None):
    """Persist the explicitly selected display preference; preserve original
    settings in a content-addressed backup and never block game startup."""
    if not enabled:return {"status":"user-kept-mode"}
    try:
        guard()
        profile=Path(profile or os.environ["USERPROFILE"])
        base=profile/"Saved Games"/"MushokuTensei"
        p=base/"settings.json"
        if not p.exists():return {"status":"no-existing-settings"}
        require(all(dir_safe(x) for x in (profile,profile/"Saved Games",base,side)) and regular(p) and p.stat().st_size<=256*1024,"SETTINGS_PATH")
        raw=p.read_bytes();updated,mode=window_patch(raw)
        if raw==updated:return {"status":"already-compatible","previous":mode,"current":mode}
        b=side/("settings-original-"+digest(raw)+".bak")
        if b.exists() or b.is_symlink():require(regular(b) and b.read_bytes()==raw,"SETTINGS_FOREIGN_BACKUP")
        else:
            with b.open("xb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
        guard();require(p.read_bytes()==raw,"SETTINGS_CHANGED")
        atomic(p,updated);require(p.read_bytes()==updated,"SETTINGS_WRITE_VERIFY")
        return {"status":"windowed-preference-saved","previous":mode,"current":0,"backup":b.name}
    except (ValueError,KeyError,TypeError,OSError) as e:
        return {"status":"unchanged-settings-unverified","detail":str(e)[:120]}
