"""Read-only, bounded visibility probe for the launched WOLF private process.
Counts only known source/target strings; no memory dump, injection or writes.
A match indicates residency, never a verified draw call.
"""
import re,time
from pathlib import Path

def patterns(pairs):
    out=[]
    for source,target in pairs[:24]:
        row=[]
        for text in (source,target):
            sig=[]
            if isinstance(text,str) and 18<=len(text)<=240 and '\0' not in text:
                for codec in ('utf8','utf-16-le','cp932','cp1252'):
                    try:
                        b=text.encode(codec)
                        if b not in sig:sig.append(b)
                    except UnicodeError:pass
            row.append(tuple(sig))
        if row[0]:out.append(tuple(row))
    return out

def match_chunk(data,signatures,source,target):
    for i,(a,b) in enumerate(signatures):
        if i not in source and any(x in data for x in a):source.add(i)
        if i not in target and any(x in data for x in b):target.add(i)

def probe(pid,exe,pairs,byte_limit=64<<20,seconds=1.8):
    import ctypes,os,psutil
    from ctypes import wintypes as w
    signatures=patterns(pairs);src=set();dst=set();used=0
    report={'state':'unavailable','samples':len(signatures),'source':0,'target':0,'both':0,'bytes':0}
    if not signatures or os.name!='nt':return report
    try:
        if Path(psutil.Process(pid).exe()).resolve()!=Path(exe).resolve():return report
        k=ctypes.WinDLL('kernel32',use_last_error=True)
        k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
        k.CloseHandle.argtypes=[w.HANDLE]
        class MBI(ctypes.Structure):
            _fields_=[('BaseAddress',ctypes.c_void_p),('AllocationBase',ctypes.c_void_p),('AllocationProtect',w.DWORD),('PartitionId',w.WORD),('RegionSize',ctypes.c_size_t),('State',w.DWORD),('Protect',w.DWORD),('Type',w.DWORD)]
        k.VirtualQueryEx.argtypes=[w.HANDLE,ctypes.c_void_p,ctypes.POINTER(MBI),ctypes.c_size_t];k.VirtualQueryEx.restype=ctypes.c_size_t
        k.ReadProcessMemory.argtypes=[w.HANDLE,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_size_t,ctypes.POINTER(ctypes.c_size_t)];k.ReadProcessMemory.restype=w.BOOL
        handle=k.OpenProcess(0x0400|0x0010,False,pid) # query and read only
        if not handle:return report
        try:
            addr=0;end=time.monotonic()+seconds;buf=ctypes.create_string_buffer(1<<20);got=ctypes.c_size_t();m=MBI();tail=b''
            while addr<0x100000000 and used<byte_limit and time.monotonic()<end:
                if not k.VirtualQueryEx(handle,addr,ctypes.byref(m),ctypes.sizeof(m)):break
                start=m.BaseAddress or 0;size=m.RegionSize;next_addr=start+size
                if not size or next_addr<=addr:break
                if m.State==0x1000 and m.Type in (0x20000,0x40000) and m.Protect&0xff in (2,4,8,0x20,0x40,0x80) and not m.Protect&0x100:
                    off=0;tail=b''
                    while off<size and used<byte_limit and time.monotonic()<end:
                        n=min(len(buf),size-off,byte_limit-used)
                        got.value=0
                        if k.ReadProcessMemory(handle,start+off,buf,n,ctypes.byref(got)) and got.value:
                            chunk=tail+buf.raw[:got.value];match_chunk(chunk,signatures,src,dst)
                            tail=chunk[-1024:];used+=got.value
                        else:tail=b''
                        off+=n
                        if len(src)==len(signatures) and len(dst)==len(signatures):break
                addr=next_addr
                if len(src)==len(signatures) and len(dst)==len(signatures):break
            report.update(state='sampled',source=len(src),target=len(dst),both=len(src&dst),bytes=used)
        finally:k.CloseHandle(handle)
    except (OSError,ValueError,psutil.Error,AttributeError):report['state']='unavailable'
    return report



# WOLF Evtext scene hints: bounded match of known file names, not dialogue,
# not raw dumps. A resident path is a queue hint, never draw/read proof.
_SCENE_ASCII=re.compile(rb'(?i)(?<![a-z0-9_-])evtext2?[\\/]([a-z0-9_-]{1,80}\.txt)(?![a-z0-9_.-])')
_SCENE_UTF16=re.compile(rb'(?i)(?<![a-z0-9_-]\x00)e\x00v\x00t\x00e\x00x\x00t\x00(?:2\x00)?[\\/]\x00((?:[a-z0-9_-]\x00){1,80}\.\x00t\x00x\x00t\x00)(?![a-z0-9_.-]\x00)')


_MAP_ASCII=re.compile(rb'(?i)(?<![a-z0-9_-])mapdata[\\/]([a-z0-9_-]{1,80}\.mps)(?![a-z0-9_.-])')
_MAP_UTF16=re.compile(rb'(?i)(?<![a-z0-9_-]\x00)m\x00a\x00p\x00d\x00a\x00t\x00a\x00[\\/]\x00((?:[a-z0-9_-]\x00){1,80}\.\x00m\x00p\x00s\x00)(?![a-z0-9_.-]\x00)')


def scene_names(data,allowed):
    out=set()
    for pattern,wide in ((_SCENE_ASCII,False),(_SCENE_UTF16,True),(_MAP_ASCII,False),(_MAP_UTF16,True)):
        for m in pattern.finditer(data):
            name=m[1].decode('utf-16-le' if wide else 'ascii').casefold()
            if name in allowed:out.add(name)
    return out


def scene_observation(pid,exe,targets,byte_limit=48<<20,seconds=0.9,resident=True):
    """Sample only the exact launched private process. No hooks, no writes,
    no save decoding, no file handles opened by us to the original game.
    Return one known name or an ambiguous/unavailable state.
    """
    import os
    if os.name!='nt' or not targets:return 'unavailable',None
    import ctypes,psutil
    from ctypes import wintypes as w
    try:
        proc=psutil.Process(int(pid))
        if not proc.is_running() or Path(proc.exe()).resolve()!=Path(exe).resolve():return 'unavailable',None
        # Duplicate basenames across folders are ambiguous; do not guess
        # which reader instance was active.
        names={}
        for p in targets:names.setdefault(p.name.casefold(),[]).append(p.resolve())
        allowed={k:v[0] for k,v in names.items() if len(v)==1}
        try:
            paths={Path(f.path).resolve() for f in proc.open_files()}
            hit={n for n,p in allowed.items() if p in paths}
        except (OSError,psutil.Error):hit=set()
        if len(hit)==1:return 'open_file',next(iter(hit))
        if len(hit)>1:return 'ambiguous',None
        if not resident:return 'handles_only',None
        k=ctypes.WinDLL('kernel32',use_last_error=True)
        k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
        k.CloseHandle.argtypes=[w.HANDLE]
        class MBI(ctypes.Structure):
            _fields_=[('BaseAddress',ctypes.c_void_p),('AllocationBase',ctypes.c_void_p),('AllocationProtect',w.DWORD),('PartitionId',w.WORD),('RegionSize',ctypes.c_size_t),('State',w.DWORD),('Protect',w.DWORD),('Type',w.DWORD)]
        k.VirtualQueryEx.argtypes=[w.HANDLE,ctypes.c_void_p,ctypes.POINTER(MBI),ctypes.c_size_t];k.VirtualQueryEx.restype=ctypes.c_size_t
        k.ReadProcessMemory.argtypes=[w.HANDLE,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_size_t,ctypes.POINTER(ctypes.c_size_t)];k.ReadProcessMemory.restype=w.BOOL
        handle=k.OpenProcess(0x0400|0x0010,False,pid)
        if not handle:return 'unavailable',None
        try:
            addr=used=0;end=time.monotonic()+seconds;buf=ctypes.create_string_buffer(1<<20);got=ctypes.c_size_t();m=MBI();hit=set()
            while addr<0x800000000000 and used<byte_limit and time.monotonic()<end:
                if not k.VirtualQueryEx(handle,addr,ctypes.byref(m),ctypes.sizeof(m)):break
                start=m.BaseAddress or 0;size=m.RegionSize;next_addr=start+size
                if not size or next_addr<=addr:break
                # Exclude mapped executable images and inaccessible/guard pages.
                if m.State==0x1000 and m.Type in (0x20000,0x40000) and m.Protect&0xff in (2,4,8,0x20,0x40,0x80) and not m.Protect&0x100:
                    off=0;tail=b''
                    while off<size and used<byte_limit and time.monotonic()<end:
                        n=min(len(buf),size-off,byte_limit-used);got.value=0
                        if k.ReadProcessMemory(handle,start+off,buf,n,ctypes.byref(got)) and got.value:
                            chunk=tail+buf.raw[:got.value]
                            hit.update(scene_names(chunk,allowed));tail=chunk[-384:];used+=got.value
                            if len(hit)>1:return 'ambiguous',None
                        else:tail=b''
                        off+=n
                addr=next_addr
            if len(hit)==1:return 'resident_path',next(iter(hit))
            return ('not_seen' if used else 'unavailable'),None
        finally:k.CloseHandle(handle)
    except (OSError,ValueError,psutil.Error,AttributeError):return 'unavailable',None

