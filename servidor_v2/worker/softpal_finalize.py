"""SoftPAL verified post-session publisher.

OPUS runs concurrently with the first gameplay session. This module holds
the original process HANDLE, waits for the game to exit, then acquires the
same game mutex used by SoftPAL IA.exe before touching script.src/TEXT.DAT.
It never writes a file while that launcher still owns the game mutex.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import unicodedata
import secrets

ERR="IA_SOFTPAL_PUBLICACION_NO_VERIFICADA"
NATIVE={"♪":b"\x81\xf4","？":b"\x81\x48","―":b"\x81\x5c",
        "（":b"\x81\x69","）":b"\x81\x6a","　":b"\x81\x40"}
MARKERS=("%d","%s","%02d","%03d","\\n","\\t","[","]","{","}")

def _fail():
    raise ValueError(ERR)

def _regular(path,limit):
    item=path.lstat()
    if (not stat.S_ISREG(item.st_mode) or
        getattr(item,"st_file_attributes",0)&0x400 or not 0<item.st_size<=limit):
        _fail()
    return path.read_bytes()

def _sha(blob):return hashlib.sha256(blob).hexdigest()
def _number(raw,at):return struct.unpack_from("<I",raw,at)[0]

def _pac_scenario(raw):
    if len(raw)<0x808 or raw[:4]!=b"PAC ":_fail()
    count=_number(raw,8)
    if not 3<=count<=2048:_fail()
    end=0x800+40*count
    if end+4>len(raw):_fail()
    current=end+4
    previous=0
    scenario=None
    for i in range(count):
        pos=0x800+40*i
        record=raw[pos:pos+40]
        if _number(record,0)!=previous:_fail()
        label=record[4:36].partition(b"\0")[0]
        if not label or len(label)>31 or not re.fullmatch(rb"[A-Za-z0-9_.-]+",label):
            _fail()
        size=_number(record,36)
        if size<1 or current+size>len(raw):_fail()
        if label.upper()==b"SCRIPT.SRC":
            if scenario is not None:_fail()
            scenario=raw[current:current+size]
        previous=current
        current+=size
    if current+4!=len(raw) or scenario is None:_fail()
    return scenario

def _relocation(original,patched,table):
    if (len(original)<32 or len(original)!=len(patched) or
        len(original)%4 or original[:4]!=b"Sv20" or patched[:4]!=b"Sv20" or
        len(table)<20 or table[:12]!=b"_TEXT_LIST__"):
        _fail()
    count=_number(table,12)
    if not 0<count<=100000:_fail()
    cursor=16
    for i in range(count):
        if cursor+5>len(table) or _number(table,cursor)!=i:_fail()
        cursor+=4
        end=table.find(b"\0",cursor)
        if end<=cursor or end-cursor>8192:_fail()
        cursor=end+1
    source_limit=cursor
    addresses={}
    entries=[]
    while cursor<len(table):
        if cursor+5>len(table) or _number(table,cursor)!=0:_fail()
        off=cursor
        cursor+=4
        end=table.find(b"\0",cursor)
        if end<=cursor or end-cursor>8192:_fail()
        addresses[off]=len(entries)
        entries.append(table[cursor:end])
        cursor=end+1
        if len(entries)>100000:_fail()
    if not entries:_fail()
    refs=[]
    seen=set()
    for i in range(0,len(original),4):
        old=_number(original,i)
        new=_number(patched,i)
        if old==new:continue
        if old>=source_limit or new not in addresses:_fail()
        index=addresses[new]
        if index in seen:_fail()
        seen.add(index)
        refs.append((i,index,new))
    if len(refs)!=len(entries):_fail()
    return entries,refs

def _native_only(text):
    out=[]
    for c in text:
        if 32<=ord(c)<=126:continue
        if c not in NATIVE:return None
        out.append(NATIVE[c])
    return b"".join(out)

def _tags(blob):
    # Tags are byte-identical placeholders; no script opcode may change.
    if b">" in re.sub(rb"<[^<>\r\n\x00]{1,80}>",b"",blob):
        return None
    result=re.findall(rb"<[^<>\r\n\x00]{1,80}>",blob)
    if b"<" in re.sub(rb"<[^<>\r\n\x00]{1,80}>",b"",blob):
        return None
    return result

def _ascii_spanish(text):
    text=(text.replace("¿","").replace("¡","").replace("“",'"')
        .replace("”",'"').replace("„",'"').replace("‘","'")
        .replace("’","'").replace("–","-").replace("—","-")
        .replace("…","..."))
    out=bytearray()
    for c in text:
        if c in NATIVE:out.extend(NATIVE[c]);continue
        clean=unicodedata.normalize("NFKD",c)
        ascii_chars=clean.encode("ascii","ignore")
        if not ascii_chars or not all(32<=x<=126 for x in ascii_chars):
            return None
        out.extend(ascii_chars)
    return bytes(out)

def _clean_candidate(source,translation):
    if len(source)<1 or len(source)>128 or not isinstance(translation,str):
        return None
    if not 0<len(translation)<=512:return None
    try:original=source.decode("cp932","strict")
    except UnicodeError:return None
    if _native_only(original) is None:return None
    candidate=_ascii_spanish(translation)
    if candidate is None or not 0<len(candidate)<=128 or candidate==source:
        return None
    if _tags(source) is None or _tags(candidate)!=_tags(source):
        return None
    if any(source.count(m.encode())!=candidate.count(m.encode()) for m in MARKERS):
        return None
    orig_symbols=_native_only(original)
    symbols=bytearray()
    i=0
    while i<len(candidate):
        if candidate[i]>=128:
            if i+1>=len(candidate):return None
            pair=candidate[i:i+2]
            if pair not in NATIVE.values():return None
            symbols.extend(pair)
            i+=2
        else:i+=1
    if bytes(symbols)!=orig_symbols:return None
    return candidate

def _write_exclusive(path,data):
    with path.open("xb") as f:
        f.write(data);f.flush();os.fsync(f.fileno())

def _atomic_json(path,record):
    tmp=path.parent/(".ia-"+secrets.token_hex(12)+".tmp")
    try:
        _write_exclusive(tmp,json.dumps(record,ensure_ascii=False,separators=(",",":")).encode("utf8"))
        os.replace(tmp,path)
    finally:
        if tmp.exists():tmp.unlink()

def commit(game_root):
    """Apply a completed OPUS result ONLY under a held, exclusive game mutex."""
    root=Path(game_root).resolve(strict=True)
    batch=root/"IA Traductora"/".local"/"SoftPAL"/"batch"
    backup=batch.parent/"backup"
    receipt_path=root/".ia-softpal-install-v1"
    receipt=json.loads(_regular(receipt_path,65536).decode("utf8"))
    if receipt.get("schema")!="ia-softpal-install-v1" or receipt.get("state")!="ready":
        _fail()
    game_name=receipt.get("game_exe")
    if (not isinstance(game_name,str) or not game_name.lower().endswith(".exe")
        or Path(game_name).name!=game_name or game_name in (".","..")):
        _fail()
    if _sha(_regular(root/game_name,64<<20))!=receipt.get("game_sha256"):
        _fail()
    script_path=root/"data"/"script.src"
    text_path=root/"data"/"TEXT.DAT"
    script=_regular(script_path,32<<20)
    table=_regular(text_path,32<<20)
    if (_sha(script)!=receipt.get("original_script_sha256") or
        _sha(table)!=receipt.get("original_text_sha256")):_fail()
    if (_sha(_regular(backup/"script.src.original",32<<20))!=_sha(script) or
        _sha(_regular(backup/"TEXT.DAT.original",32<<20))!=_sha(table)):
        _fail()
    request_raw=_regular(batch/"request.json",4<<20)
    result=json.loads(_regular(batch/"results.json",4<<20).decode("utf8"))
    request=json.loads(request_raw.decode("utf8"))
    if (request.get("schema")!="ia-softpal-prepare-v1" or
        request.get("script_sha256")!=_sha(script) or
        request.get("text_sha256")!=_sha(table) or
        result.get("schema")!="ia-softpal-results-v1" or
        result.get("request_sha256")!=_sha(request_raw) or
        result.get("script_sha256")!=_sha(script) or
        result.get("text_sha256")!=_sha(table)):
        _fail()
    original=_pac_scenario(_regular(root/"data.pac",64<<20))
    entries,refs=_relocation(original,script,table)
    expected=request.get("entries")
    if not isinstance(expected,list) or len(expected)!=len(entries):
        _fail()
    # Validate source IDs: none of the referenced English texts may change
    # while OPUS is running, and the worker cannot supply unrelated text.
    import base64
    for i,item in enumerate(expected):
        if not isinstance(item,dict) or item.get("index")!=i:_fail()
        try:raw=base64.b64decode(item["raw_b64"],validate=True)
        except (KeyError,ValueError,TypeError):_fail()
        if raw!=entries[i]:_fail()
    translations={}
    arr=result.get("translations")
    if not isinstance(arr,list) or len(arr)>len(entries) or result.get("translated")!=len(arr):
        _fail()
    if result.get("skipped")!=len(entries)-len(arr):_fail()
    for item in arr:
        if not isinstance(item,dict):_fail()
        index=item.get("index")
        if not isinstance(index,int) or not 0<=index<len(entries) or index in translations:
            _fail()
        translations[index]=item.get("translated")
    new_text=bytearray(table)
    new_script=bytearray(script)
    new_addresses={}
    for index,raw in enumerate(entries):
        if index not in translations:continue
        rendered=_clean_candidate(raw,translations[index])
        if rendered is None:continue
        addr=len(new_text)
        if addr+5+len(rendered)>0xffffffff:_fail()
        new_text+=b"\0\0\0\0"+rendered+b"\0"
        new_addresses[index]=addr
    if not new_addresses:_fail()
    for offset,index,previous in refs:
        if index not in new_addresses:continue
        if _number(new_script,offset)!=previous:_fail()
        struct.pack_into("<I",new_script,offset,new_addresses[index])
    new_script=bytes(new_script)
    new_text=bytes(new_text)
    stage_script=batch/"script.stage"
    stage_text=batch/"text.stage"
    _write_exclusive(stage_script,new_script)
    _write_exclusive(stage_text,new_text)
    receipt["new_script_sha256"]=_sha(new_script)
    receipt["new_text_sha256"]=_sha(new_text)
    receipt["translated"]=len(new_addresses)
    receipt["skipped"]=len(entries)-len(new_addresses)
    receipt["state"]="prepared"
    _atomic_json(receipt_path,receipt)
    # A partially committed game cannot be launched; its receipt remains
    # "prepared" so the existing verified Restore operation can recover it.
    os.replace(stage_script,script_path)
    os.replace(stage_text,text_path)
    receipt["state"]="installed"
    _atomic_json(receipt_path,receipt)
    return len(new_addresses)

class GameLifetime:
    """Open the Windows game HANDLE before OPUS starts; never trust a reused PID."""
    def __init__(self,pid,mutex_name):
        import ctypes
        self.ctypes=ctypes
        self.win=ctypes.WinDLL("kernel32",use_last_error=True)
        self.win.OpenProcess.restype=ctypes.c_void_p
        self.win.CreateMutexW.restype=ctypes.c_void_p
        self.win.WaitForSingleObject.restype=ctypes.c_ulong
        self.pid=int(pid)
        self.name=mutex_name
        self.handle=self.win.OpenProcess(0x00100000,0,self.pid)
        if not self.handle:
            raise ValueError("IA_SOFTPAL_SESION_JUEGO_CERRADA")
    def is_alive(self):
        import ctypes
        if not self.handle:return False
        result=self.win.WaitForSingleObject(ctypes.c_void_p(self.handle),0)
        if result==258:return True  # WAIT_TIMEOUT: exact game process alive
        if result==0:return False    # WAIT_OBJECT_0: exact game exited
        raise ValueError("IA_SOFTPAL_SESION_INACCESIBLE")
    def wait_and_publish(self,root):
        import ctypes
        try:
            # All OPUS work happens while the game is available to play.
            result=self.win.WaitForSingleObject(ctypes.c_void_p(self.handle),0xffffffff)
            if result!=0:_fail()
            mutex=self.win.CreateMutexW(None,False,self.name)
            if not mutex:_fail()
            try:
                result=self.win.WaitForSingleObject(ctypes.c_void_p(mutex),0xffffffff)
                if result not in (0,0x80):_fail()
                try:return commit(root)
                finally:self.win.ReleaseMutex(ctypes.c_void_p(mutex))
            finally:self.win.CloseHandle(ctypes.c_void_p(mutex))
        finally:
            self.win.CloseHandle(ctypes.c_void_p(self.handle))
            self.handle=None
    def close(self):
        if self.handle:
            self.win.CloseHandle(self.ctypes.c_void_p(self.handle))
            self.handle=None
