"""Chop Chop 0.8-alpha test-only profile. Never provision end-user saves.

The public development build logs errors for an absent save.chop, opening
the native developer console over menu labels. Seed an empty inventory at
the real first location, using the publisher's Save.cs format. A hosted
Windows runner only; reject existing saves and all linked paths.
"""
import hashlib
import json
import os
import re
from pathlib import Path

import materialize as m

BEACH="2f386bbc670c05145834a0f9c7d55798"
BEACH_ASSET="Assets/ScriptableObjects/SceneData/Locations/Beach.asset"
SAVE_NAMES=("save.chop","save.chop.bak")
MAX_SAVE=1024*1024


def hosted_windows():
    return (os.name=="nt" and os.environ.get("GITHUB_ACTIONS")=="true"
            and os.environ.get("RUNNER_ENVIRONMENT")=="github-hosted")


def ordinary_dir(path,create=False):
    if os.path.lexists(path):
        if not m.ordinary(path,True):
            raise ValueError("fixture-profile-linked-directory")
    elif create:
        path.mkdir()
        if not m.ordinary(path,True):
            raise ValueError("fixture-profile-directory")


def profile_path(local,user,create=False):
    local,user=Path(local),Path(user)
    if not local.is_absolute() or not user.is_absolute():
        raise ValueError("fixture-profile-absolute")
    expected=user/"AppData"/"Local"
    for path in (user,user/"AppData",local):
        if not m.ordinary(path,True):
            raise ValueError("fixture-profile-root")
    if local.resolve(strict=True)!=expected.resolve(strict=True):
        raise ValueError("fixture-profile-identity")
    root=local.parent
    for part in ("LocalLow","Unity Open Projects","Chop Chop"):
        root=root/part
        ordinary_dir(root,create)
    return root


def snapshot(profile):
    result={}
    for name in SAVE_NAMES:
        path=Path(profile)/name
        if os.path.lexists(path):
            if not m.ordinary(path) or path.stat().st_nlink!=1 or path.stat().st_size>MAX_SAVE:
                raise ValueError("nonordinary-fixture-save")
            result[name]=m.digest(path)
    return result


def require_location(graph):
    if BEACH not in graph.string_keys:
        raise ValueError("fixture-beach-key-not-found")
    locations=[graph.location(i) for i in graph.buckets[graph.string_keys[BEACH]]]
    exact=[item for item in locations
           if item["internal_id"].replace("\\","/").casefold()==BEACH_ASSET.casefold()]
    if len(exact)!=1:
        raise ValueError("fixture-beach-address-not-found:"+repr(locations)[:240])
    return exact[0]["entry"]


def seed_payload():
    return json.dumps({"_locationId":BEACH,"_itemStacks":[]},
                      separators=(",",":")).encode("utf8")


def validate_save(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_SAVE:
        raise ValueError("fixture-save-empty-or-large")
    obj=json.loads(raw.decode("utf-8-sig"))
    if (not isinstance(obj,dict) or set(obj)!={"_locationId","_itemStacks"}
            or not isinstance(obj["_locationId"],str)
            or not re.fullmatch(r"[a-f0-9]{32}",obj["_locationId"])
            or not isinstance(obj["_itemStacks"],list)):
        raise ValueError("fixture-save-shape")
    return obj


def write_seed(profile):
    profile=Path(profile)
    if not m.ordinary(profile,True) or snapshot(profile):
        raise ValueError("preexisting-save-refused")
    # No overwrite, no deletion of preexisting profile contents.
    raw=seed_payload()
    validate_save(raw)
    with (profile/"save.chop").open("xb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    result=snapshot(profile)
    if result!={"save.chop":hashlib.sha256(raw).hexdigest()}:
        raise RuntimeError("fixture-seed-drift")
    return result


def current_profile(create=False):
    if not hosted_windows():
        raise RuntimeError("github-hosted-windows-profile-only")
    return profile_path(os.environ["LOCALAPPDATA"],os.environ["USERPROFILE"],create)


def provision(catalog_raw):
    # Never run on a user's PC or a self-hosted runner.
    profile=current_profile(False)
    if snapshot(profile):
        raise ValueError("preexisting-save-refused")
    entry=require_location(m.Catalog(catalog_raw))
    profile=current_profile(True)
    state=write_seed(profile)
    return {"synthetic_fixture_only":True,"hosted_windows_only":True,
            "location_guid":BEACH,"catalog_entry":entry,
            "initial_save_hashes":state,"preexisting_save":False}


def actual_save():
    profile=current_profile(False)
    files=snapshot(profile)
    if "save.chop" not in files:
        raise RuntimeError("native-save-not-created")
    raw=(profile/"save.chop").read_bytes()
    value=validate_save(raw)
    if value["_locationId"]!=BEACH:
        raise ValueError("native-save-location-drift")
    return files


def reset_baseline_seed(profile,seed,observed):
    """Restore only our known disposable seed after the original control run.

    Never overwrite a save. The pinned native New Game flow writes the same
    empty-inventory Beach JSON and creates an empty backup. If any byte is
    different, refuse to remove anything. Caller has stopped the player.
    """
    profile=Path(profile)
    seed_hash=hashlib.sha256(seed_payload()).hexdigest()
    empty_hash=hashlib.sha256(b"").hexdigest()
    wanted={"save.chop":seed_hash,"save.chop.bak":empty_hash}
    if (not m.ordinary(profile,True) or seed!={"save.chop":seed_hash}
            or observed!=wanted or snapshot(profile)!=wanted):
        raise ValueError("baseline-save-reset-refused")
    (profile/"save.chop.bak").unlink()
    if snapshot(profile)!=seed:
        raise RuntimeError("baseline-save-reset-drift")
    return seed
