"""Read-only, bounded visibility probe for the launched WOLF private process.
Counts only known source/target strings; no memory dump, injection or writes.
A match indicates residency, never a verified draw call.
"""
import re,time,struct
from pathlib import Path

# Inspect only the executable's PE headers and version resource. Do not
# infer that the native renderer is supported from a version or import.
def executable_profile(path):
    report={'state':'unavailable','architecture':'unknown','file_version':None,
            'family':'unknown','presentation':'not_validated'}
    try:
        path=Path(path)
        if not path.is_file() or path.stat().st_size>128<<20:return report
        with path.open('rb') as f:
            dos=f.read(64)
            if len(dos)!=64 or dos[:2]!=b'MZ':return report
            offset=struct.unpack_from('<I',dos,60)[0]
            if not 64<=offset<1<<20:return report
            f.seek(offset);head=f.read(24)
            if len(head)!=24 or head[:4]!=b'PE\0\0':return report
            machine,sections,_,_,_,opt,_=struct.unpack_from('<HHIIIHH',head,4)
            if not 1<=sections<=96 or not 2<=opt<=4096:return report
            optional=f.read(opt)
            if len(optional)!=opt:return report
            magic=struct.unpack_from('<H',optional)[0]
            if (machine,magic)==(0x14c,0x10b):arch='x86'
            elif (machine,magic)==(0x8664,0x20b):arch='x64'
            else:return report
            report.update(state='pe_verified',architecture=arch)
            rows=f.read(sections*40)
            if len(rows)!=sections*40:return report
            for i in range(sections):
                row=rows[i*40:i*40+40]
                if row[:8].rstrip(b'\0')!=b'.rsrc':continue
                size,ptr=struct.unpack_from('<II',row,16)
                if not 0<size<=8<<20 or ptr+size>path.stat().st_size:break
                f.seek(ptr);data=f.read(size)
                versions=set()
                for match in re.finditer(b'\xbd\x04\xef\xfe\x00\x00\x01\x00',data):
                    if match.start()+52>len(data):continue
                    _,_,a,b=struct.unpack_from('<IIII',data,match.start())
                    version=(a>>16,a&65535,b>>16,b&65535)
                    if 0<version[0]<20:versions.add(version)
                if len(versions)==1:
                    version=versions.pop()
                    report.update(file_version='.'.join(map(str,version)),
                                  family='wolf_2x' if version[0]==2 else 'wolf_3x' if version[0]==3 else 'unknown')
                break
    except (OSError,ValueError,struct.error):pass
    return report

def address_limit(profile):
    # A 64-bit observer can inspect a 32-bit WOW64 target. The target's
    # address space, not the helper's bitness, determines the scan ceiling.
    return 0x100000000 if profile.get('architecture')=='x86' else 0x800000000000

def scan_committed(kernel,handle,mbi,buffer,got,visit,start,limit,byte_limit,seconds,clock=time.monotonic):
    """Bounded, rotating read-only scan; the next pass resumes where this
    one stopped. Never export bytes, and don't carry a tail across holes.
    visit returns True to stop early (an unambiguous result is not inferred).
    """
    import ctypes
    addr=max(0,min(int(start),limit));used=0;deadline=clock()+seconds;tail=b'';last_end=None
    while addr<limit and used<byte_limit and clock()<deadline:
        if not kernel.VirtualQueryEx(handle,addr,ctypes.byref(mbi),ctypes.sizeof(mbi)):
            return used,0
        base=mbi.BaseAddress or 0;size=mbi.RegionSize;region_end=min(limit,base+size)
        if not size or region_end<=addr:return used,0
        if mbi.State!=0x1000 or mbi.Type not in (0x20000,0x40000) or mbi.Protect&0xff not in (2,4,8,0x20,0x40,0x80) or mbi.Protect&0x100:
            addr=region_end;tail=b'';last_end=None;continue
        while addr<region_end and used<byte_limit and clock()<deadline:
            n=min(len(buffer),region_end-addr,byte_limit-used);got.value=0
            if kernel.ReadProcessMemory(handle,addr,buffer,n,ctypes.byref(got)) and 0<got.value<=n:
                if last_end!=addr:tail=b''
                chunk=tail+buffer.raw[:got.value];used+=got.value
                last_end=addr+got.value;addr+=got.value;tail=chunk[-1024:]
                if visit(chunk):return used,addr if addr<limit else 0
            else:
                addr+=n;tail=b'';last_end=None
    return used,addr if addr<limit else 0

# Only entire, NUL-delimited names are considered on the legacy reader.
# Do not treat another directory's filename or a substring as an exact path.
_BARE_ASCII=re.compile(rb'(?i)(?:^|\x00)([a-z0-9_-]{1,80}\.(?:txt|mps))(?=\x00)')
_BARE_UTF16=re.compile(rb'(?i)(?:^|\x00\x00)((?:[a-z0-9_-]\x00){1,80}\.\x00(?:t\x00x\x00t\x00|m\x00p\x00s\x00))(?=\x00\x00)')
def bare_scene_names(data,allowed):
    out=set()
    for pattern,codec in ((_BARE_ASCII,'ascii'),(_BARE_UTF16,'utf-16-le')):
        for match in pattern.finditer(data):
            name=match[1].decode(codec).casefold()
            if name in allowed:out.add(name)
    return out

def patterns(pairs):
    out=[]
    for source,target in pairs[:24]:
        row=[]
        for text in (source,target):
            sig=[]
            if isinstance(text,str) and 6<=len(text)<=240 and '\0' not in text:
                for codec in ('utf8','utf-16-le','cp932','cp1252'):
                    try:
                        b=text.encode(codec)
                        if len(text)<18:
                            if not re.fullmatch(r'[A-Za-zÀ-ÿぁ-ヿ一-鿿][A-Za-zÀ-ÿぁ-ヿ一-鿿 ]+',text):continue
                            # A short label needs a terminator to avoid matching
                            # a prefix of a substantially longer word.
                            b+=b'\0\0' if codec=='utf-16-le' else b'\0'
                        if b not in sig:sig.append(b)
                    except UnicodeError:pass
            row.append(tuple(sig))
        if row[0]:out.append(tuple(row))
    return out

def match_chunk(data,signatures,source,target):
    for i,(a,b) in enumerate(signatures):
        if i not in source and any(x in data for x in a):source.add(i)
        if i not in target and any(x in data for x in b):target.add(i)

def probe(pid,exe,pairs,byte_limit=64<<20,seconds=1.8,cursor=None,profile=None):
    import ctypes,os,psutil
    from ctypes import wintypes as w
    signatures=patterns(pairs);src=set();dst=set()
    report={'state':'unavailable','samples':len(signatures),'source':0,'target':0,'both':0,'bytes':0}
    if not signatures or os.name!='nt':return report
    try:
        proc=psutil.Process(pid)
        if Path(proc.exe()).resolve()!=Path(exe).resolve():return report
        profile=profile or executable_profile(exe)
        k,MBI=reader_api(ctypes,w)
        handle=k.OpenProcess(0x0400|0x0010,False,pid)
        if not handle:return report
        try:
            identity=(pid,proc.create_time());position=cursor.get('next',0) if cursor is not None and cursor.get('identity')==identity else 0
            def visit(chunk):
                match_chunk(chunk,signatures,src,dst)
                return len(src)==len(signatures) and len(dst)==len(signatures)
            used,next_at=scan_committed(k,handle,MBI(),ctypes.create_string_buffer(1<<20),ctypes.c_size_t(),visit,position,address_limit(profile),byte_limit,seconds)
            if cursor is not None:cursor.update(identity=identity,next=next_at)
            report.update(state='sampled' if used else 'not_seen',source=len(src),target=len(dst),both=len(src&dst),bytes=used,
                          rotated=bool(position),architecture=profile.get('architecture','unknown'))
        finally:k.CloseHandle(handle)
    except (OSError,ValueError,psutil.Error,AttributeError):report['state']='unavailable'
    return report

def reader_api(ctypes,w):
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
    k.CloseHandle.argtypes=[w.HANDLE]
    class MBI(ctypes.Structure):
        # PartitionId is present in MEMORY_BASIC_INFORMATION on 64-bit
        # hosts; natural alignment keeps the remaining offsets correct.
        _fields_=[('BaseAddress',ctypes.c_void_p),('AllocationBase',ctypes.c_void_p),('AllocationProtect',w.DWORD)]
        if ctypes.sizeof(ctypes.c_void_p)==8:_fields_.append(('PartitionId',w.WORD))
        _fields_ += [('RegionSize',ctypes.c_size_t),('State',w.DWORD),('Protect',w.DWORD),('Type',w.DWORD)]
    k.VirtualQueryEx.argtypes=[w.HANDLE,ctypes.c_void_p,ctypes.POINTER(MBI),ctypes.c_size_t];k.VirtualQueryEx.restype=ctypes.c_size_t
    k.ReadProcessMemory.argtypes=[w.HANDLE,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_size_t,ctypes.POINTER(ctypes.c_size_t)];k.ReadProcessMemory.restype=w.BOOL
    return k,MBI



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


# Exact Data/MapData and Data/Evtext folder prefixes. Read only a bounded
# NUL-terminated name and decode strictly. CP932 may contain a byte 0x5c
# inside a multibyte character, so never split raw filename bytes on it.
_LEGACY_PATH_8=re.compile(rb'(?i)(?<![a-z0-9_-])data[\\/](mapdata|evtext2?)[\\/]')
_LEGACY_PATH_16=re.compile(rb'(?i)(?<![a-z0-9_-]\x00)d\x00a\x00t\x00a\x00[\\/]\x00(m\x00a\x00p\x00d\x00a\x00t\x00a\x00|e\x00v\x00t\x00e\x00x\x00t\x00(?:2\x00)?)[\\/]\x00')

def legacy_scene_names(data,allowed):
    out=set()
    def accept(raw,codec,folder):
        try:name=raw.decode(codec).casefold()
        except UnicodeError:return
        # Validate after decoding to preserve multibyte characters and
        # deny path traversal, filename suffix tricks, and unknown files.
        if (name in allowed and 1<=len(name)<=180 and '/' not in name and '\\' not in name
                and name.endswith('.mps' if folder=='mapdata' else '.txt')):out.add(name)
    for m in _LEGACY_PATH_8.finditer(data):
        at=m.end();end=data.find(b'\0',at,min(len(data),at+361))
        if end<0:continue
        for codec in ('cp932','utf8'):
            accept(data[at:end],codec,m[1].decode('ascii').lower())
    for m in _LEGACY_PATH_16.finditer(data):
        at=m.end();end=next((j for j in range(at,min(len(data)-1,at+722),2) if data[j:j+2]==b'\0\0'),-1)
        if end>=0:accept(data[at:end],'utf-16-le',m[1].decode('utf-16-le').lower())
    return out

def scene_observation(pid,exe,targets,byte_limit=48<<20,seconds=0.9,resident=True,cursor=None,profile=None):
    """Sample only the exact launched private process. An exact handle is
    stronger than a resident path; a bare name is only a weak queue hint.
    """
    import os
    if os.name!='nt' or not targets:return 'unavailable',None
    import ctypes,psutil
    from ctypes import wintypes as w
    try:
        proc=psutil.Process(int(pid))
        if not proc.is_running() or Path(proc.exe()).resolve()!=Path(exe).resolve():return 'unavailable',None
        names={}
        for p in targets:names.setdefault(p.name.casefold(),[]).append(p.resolve())
        allowed={k:v[0] for k,v in names.items() if len(v)==1}
        try:
            paths={Path(f.path).resolve() for f in proc.open_files()}
            # A handle identifies its actual private path even if two event
            # directories share the same basename. Preserve that distinction.
            hit={p for ps in names.values() for p in ps if p in paths}
        except (OSError,psutil.Error):hit=set()
        if len(hit)==1:
            p=next(iter(hit));name=p.name.casefold()
            if name in allowed:return 'open_file',name
            root=Path(exe).resolve().parent
            if p.is_relative_to(root):return 'open_file',p.relative_to(root).as_posix()
            return 'ambiguous',None
        if len(hit)>1:return 'ambiguous',None
        if not resident:return 'handles_only',None
        profile=profile or executable_profile(exe)
        k,MBI=reader_api(ctypes,w)
        handle=k.OpenProcess(0x0400|0x0010,False,pid)
        if not handle:return 'unavailable',None
        try:
            identity=(pid,proc.create_time());position=cursor.get('next',0) if cursor is not None and cursor.get('identity')==identity else 0
            strong=set();weak=set()
            def visit(chunk):
                strong.update(scene_names(chunk,allowed))
                if profile.get('family')=='wolf_2x':
                    strong.update(legacy_scene_names(chunk,allowed))
                    weak.update(bare_scene_names(chunk,allowed))
                return len(strong)>1
            used,next_at=scan_committed(k,handle,MBI(),ctypes.create_string_buffer(1<<20),ctypes.c_size_t(),visit,position,address_limit(profile),byte_limit,seconds)
            if cursor is not None:cursor.update(identity=identity,next=next_at)
            if len(strong)==1:return 'resident_path',next(iter(strong))
            if len(strong)>1:return 'ambiguous',None
            if len(weak)==1:return 'resident_basename',next(iter(weak))
            if len(weak)>1:return 'ambiguous',None
            return ('not_seen' if used else 'unavailable'),None
        finally:k.CloseHandle(handle)
    except (OSError,ValueError,psutil.Error,AttributeError):return 'unavailable',None
