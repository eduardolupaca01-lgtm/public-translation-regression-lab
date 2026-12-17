"""Apply only already-cached OPUS translations before SoftPAL starts.

No model loading or neural inference is permitted here. Work is bounded by the
game's 8,093 source entries and the existing SQLite cache. Files are replaced
only while the launcher holds the exclusive game mutex and no game is open.
"""
from pathlib import Path
import base64
import hashlib
import json
import os
import re
import sqlite3
import struct

from softpal_finalize import (
    _clean_candidate, _pac_scenario, _relocation, _regular, _sha,
    _write_exclusive, _atomic_json, _fail,
)
from softpal_batch import convert_one

SCHEMA="ia-softpal-install-v1"
POLICY="bounded-inplace-v1"
MAX_ROWS=100000

def _canonical_path(root,engine):
    root=Path(root).resolve(strict=True)
    if root.is_symlink() or not root.is_dir():_fail()
    expected=root/"IA Traductora"/".local"/"SoftPAL"/"engine"
    if Path(engine).resolve(strict=True)!=expected.resolve(strict=True):
        _fail()
    return root

def _read_cache(folder):
    cache=folder/"cache"/"translation-memory-v2.sqlite3"
    if not cache.exists():return {}
    # The SQLite file is game-specific and belongs to SoftPAL only.
    _regular(cache,32<<20)
    if cache.is_symlink():_fail()
    result={}
    db=sqlite3.connect(cache.as_uri()+"?mode=ro",uri=True,timeout=2.0)
    try:
        count=0
        # Existing installs use legacy escaped key "en\\0"; preserve those
        # exact records rather than retranslate or silently losing the cache.
        for key,source,output in db.execute(
            "SELECT key_sha256, original, translated FROM translations "
            "WHERE source='en' AND schema_version=2"
        ):
            count+=1
            if count>MAX_ROWS:_fail()
            if not isinstance(source,str) or not isinstance(output,str):
                continue
            if not 0<len(source)<=512 or not 0<len(output)<=512:
                continue
            if not isinstance(key,str) or len(key)!=64:continue
            old=hashlib.sha256(("en\\0"+source).encode("utf8")).hexdigest()
            standard=hashlib.sha256(("en\0"+source).encode("utf8")).hexdigest()
            if key not in (old,standard):continue
            if source not in result:result[source]=output
    finally:
        db.close()
    return result

def _prose_reference(script, at):
    """Allow direct message arguments, or the literal-to-call display form
    used by the existing translated overlay. Never rewrite name operands or
    an arbitrary relocated integer. Unknown variants remain unchanged."""
    def word(delta):
        p=at+4*delta
        return _number(script,p) if 12<=p<=len(script)-4 else None
    from softpal_finalize import _number
    direct=(word(-3)==0x1001f and word(-2)==0 and word(-1)==0x1001f
            and word(1)==0x1001f and word(3)==0x1001f
            and word(5)==0x10017 and word(6)==0x20002 and word(7)==0)
    # This restricted form passes an existing relocated literal to a call
    # through the same variable. Do not accept a name assignment followed
    # by another assignment, or an unknown call convention.
    variable=word(-1)
    indirect=(word(-2)==0x10001 and variable is not None
              and variable==0x40000000 and word(1)==0x1001f
              and word(2)==variable and word(3)==0x1000b
              and word(4) is not None and 0<word(4)<0x10000
              and word(5)==0x10021 and word(6)==3)
    return direct or indirect


def _bounded_record(source, translated):
    """No new offsets or larger buffers. Preserve the original NUL, record
    header, line breaks, and byte capacity. Reject uncertain controls."""
    rendered=_clean_candidate(source,translated)
    if rendered is None:return None
    try:
        before=source.decode("cp932","strict")
        after=rendered.decode("cp932","strict")
    except UnicodeError:return None
    controls=r"[%\\\[\]{}@#$^&*|~_`]"
    if re.search(controls,before) or re.search(controls,after):return None
    if any(tag!=b"<br>" for tag in re.findall(rb"<[^<>]*>",source)):return None
    # Each authored line has its own byte budget. Never truncate a Spanish
    # word or a multibyte character to force it into the buffer.
    old_lines=source.split(b"<br>")
    new_lines=rendered.split(b"<br>")
    if len(old_lines)!=len(new_lines) or len(rendered)>len(source):return None
    if any(len(new)>len(old) for old,new in zip(old_lines,new_lines)):return None
    return b"<br>".join(new+b" "*(len(old)-len(new)) for old,new in zip(old_lines,new_lines))


def cached_plan(root,engine,*,baseline=False):
    """Calculate native text files from the original verified English patch."""
    root=_canonical_path(root,engine)
    receipt_path=root/".ia-softpal-install-v1"
    receipt=json.loads(_regular(receipt_path,64<<10).decode("utf8"))
    if receipt.get("schema")!=SCHEMA or receipt.get("state") not in ("ready","installed"):
        _fail()
    name=receipt.get("game_exe")
    if not isinstance(name,str) or Path(name).name!=name or not name.lower().endswith(".exe"):
        _fail()
    if _sha(_regular(root/name,64<<20))!=receipt.get("game_sha256"):
        _fail()
    game_dir=root/"IA Traductora"/".local"/"SoftPAL"
    backup=game_dir/"backup"
    script=_regular(backup/"script.src.original",32<<20)
    table=_regular(backup/"TEXT.DAT.original",32<<20)
    if _sha(script)!=receipt.get("original_script_sha256") or (
        _sha(table)!=receipt.get("original_text_sha256")
    ):
        _fail()
    script_path=root/"data"/"script.src"
    text_path=root/"data"/"TEXT.DAT"
    actual_script=_regular(script_path,32<<20)
    actual_text=_regular(text_path,32<<20)
    if _sha(actual_script)!=receipt.get("new_script_sha256") or (
        _sha(actual_text)!=receipt.get("new_text_sha256")
    ):
        _fail()
    pac=_regular(root/"data.pac",64<<20)
    entries,refs=_relocation(_pac_scenario(pac),script,table)

    # A stale or altered request must not remap a different game edition.
    request=json.loads(_regular(game_dir/"batch"/"request.json",4<<20).decode("utf8"))
    if request.get("schema")!="ia-softpal-prepare-v1" or (
        request.get("script_sha256")!=_sha(script)
        or request.get("text_sha256")!=_sha(table)
    ):
        _fail()
    indexed=request.get("entries")
    if not isinstance(indexed,list) or len(indexed)!=len(entries):_fail()
    for i,entry in enumerate(indexed):
        if not isinstance(entry,dict) or entry.get("index")!=i:_fail()
        try:original=base64.b64decode(entry["raw_b64"],validate=True)
        except (ValueError,KeyError,TypeError):_fail()
        if original!=entries[i]:_fail()
    cache={} if baseline else _read_cache(game_dir)
    output_text=bytearray(table)
    allowed={idx:off for at,idx,off in refs if _prose_reference(script,at)}
    count=0
    rejected_layout=0
    rejected_context=len(entries)-len(allowed)
    for i,source in enumerate(entries):
        if baseline:break
        if i not in allowed:continue
        try:word=source.decode("cp932","strict")
        except UnicodeError:continue
        translation=cache.get(word)
        if translation is None:
            # SoftPAL stores authored <br> and decorative glyphs inside ONE
            # scenario record, but OPUS caches the linguistic segments
            # independently. Reassemble from cached parts WITHOUT invoking
            # a translation model or waiting for a full 8093-line pass.
            missing=[False]
            def cache_miss(lang,text):
                missing[0]=True
                raise RuntimeError("IA_SOFTPAL_CACHE_MISS")
            translation=convert_one(
                word,cache_miss,
                lambda key,lang,text:cache.get(text),
                lambda key,lang,text,output:None,
                lambda lang,text,output:None,
            )
            # Never display a half-Spanish/half-English sentence because one
            # of its cached OPUS segments is still missing.
            if missing[0]:translation=None
        if translation is None:continue
        rendered=_bounded_record(source,translation)
        if rendered is None:
            rejected_layout+=1
            continue
        off=allowed[i]+4
        if output_text[off:off+len(source)]!=source or output_text[off+len(source)]!=0:_fail()
        output_text[off:off+len(source)]=rendered
        count+=1
    # Migration from the legacy appended-table policy may deliberately
    # reduce the installed count; the SQLite memory is never deleted.
    # A missing cache must not silently undo a previous patch.
    if not baseline:
        if receipt.get("patch_policy")==POLICY and count<int(receipt.get("translated",0)):_fail()
        if not cache and int(receipt.get("translated",0))>0:_fail()
    return (root,receipt_path,receipt,script_path,text_path,script,
            bytes(output_text),count,len(entries),len(cache),rejected_layout,rejected_context)

def apply_cache(root,engine,*,baseline=False):
    (root,receipt_path,receipt,script_path,text_path,
     script,text,count,total,cache_rows,rejected_layout,rejected_context)=cached_plan(root,engine,baseline=baseline)
    game_dir=root/"IA Traductora"/".local"/"SoftPAL"
    batch=game_dir/"batch"
    result_path=batch/"cache.result.json"
    def report(applied,reason):
        _atomic_json(result_path,{
            "schema":"ia-softpal-cache-result-v1",
            "applied":applied,"cache_rows":cache_rows,
            "entries":total,"reason":reason,"policy":POLICY,
            "rejected_layout":rejected_layout,"rejected_context":rejected_context,
        })
    if count==0 and receipt.get("state")=="ready" and not baseline:
        report(0,"no-valid-cached-translations")
        return 0
    script_sha=_sha(script)
    text_sha=_sha(text)
    if (script_sha==receipt["new_script_sha256"] and
        text_sha==receipt["new_text_sha256"]):
        report(count,"baseline" if baseline else "already-applied")
        return count
    stage_script=batch/"script.stage"
    stage_text=batch/"text.stage"
    if stage_script.exists() or stage_text.exists():
        _fail()
    _write_exclusive(stage_script,script)
    try:
        _write_exclusive(stage_text,text)
    except BaseException:
        stage_script.unlink(missing_ok=True)
        raise
    receipt["previous_script_sha256"]=receipt["new_script_sha256"]
    receipt["previous_text_sha256"]=receipt["new_text_sha256"]
    receipt["new_script_sha256"]=script_sha
    receipt["new_text_sha256"]=text_sha
    receipt["patch_policy"]=POLICY
    receipt["translated"]=count
    receipt["skipped"]=total-count
    receipt["state"]="prepared"
    _atomic_json(receipt_path,receipt)
    # If replacing either file fails, 'prepared' prevents a mixed game launch.
    os.replace(stage_script,script_path)
    os.replace(stage_text,text_path)
    receipt["state"]="installed" if count else "ready"
    receipt.pop("previous_script_sha256",None)
    receipt.pop("previous_text_sha256",None)
    _atomic_json(receipt_path,receipt)
    report(count,"baseline" if baseline else "applied")
    return count
