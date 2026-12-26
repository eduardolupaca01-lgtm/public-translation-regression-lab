"""Game-specific MTBL live dictionary; only the exact verified MT v1.05 image.
All game assets stay on disk unchanged. No loader/library injection or DRM edits.
"""
from pathlib import Path
import struct,ctypes,os,time
from ctypes import wintypes as w
from lpkg import PINS,require,digest,file_digest,regular,CONTROL,candidate,transform
import hookblob,translate as opus
from ui_text import control_lookup,variants
SLOTS=32768
SLOT_BYTES=SLOTS*32
HEADER=16
CAPTURE_SLOTS=256
CAPTURE_STRIDE=2048
CAPTURE_BYTES=CAPTURE_SLOTS*CAPTURE_STRIDE
DYNAMIC_BYTES=12*1024*1024
# Verified full leaf function digests, independent of ASLR.
PROFILE=((0x162b90,54,"ae9050199ab5d9c1c7bffd3c61c25fe98260eb0d0db84b18bea17d49ba7e5e9f",hookblob.CLAMP),
         (0x162bd0,59,"9bf37d3e1dc53fc2362158e4982214238447e0f4283fae7d4d23feeb575fffd9",hookblob.STRICT),
         (0x15b070,32,"934f60280b7552292b4098768dc498b54a1b863d883d753b7f561811585bbb2d",hookblob.SETTER),
         (0x135530,31,"8ff70408c1c9a32132eae56ed047d57f9abfc732289f7cbbe6987c4031f585de",hookblob.PARSER))
def hash_text(b):
    h=2166136261
    for (u,) in struct.iter_unpack("<H",b):h=((h^u)*16777619)&0xffffffffffffffff
    return h|1
def align8(n):return (n+7)&~7
class Catalog:
    """Immutable source slots, one-time replacement publication per row.
    Ready is a single byte written last; buffers never move or change afterward.
    """
    def __init__(self,rows):
        original={s for _,_,_,s in rows if candidate(s)}
        alias={a for s in original for a in variants(s) if candidate(a)}
        self.guides={s:control_lookup(s) for s in original|alias}
        # A detached fragment is safe to override only if every occurrence is
        # a controller hint, not a standalone string or a story fragment.
        contextual={};ambiguous=set()
        for s in original:
            controls=self.guides[s]
            for f in opus.fragments(s):
                if f in controls:contextual[f]=controls[f]
                else:ambiguous.add(f)
        for f,t in contextual.items():
            if f not in ambiguous and f not in original:self.guides[f]={f:t}
        # The native formatter may receive a single segment instead of the
        # complete MTBL row. Exact aliases only, never fuzzy matches.
        fragments={f for s in original for f in opus.fragments(s) if candidate(f)}
        sources=sorted(original|fragments|alias,key=lambda s:(len(s),s))
        require(0<len(sources)<SLOTS//2,"LIVE_CATALOG_LIMIT")
        self.data=bytearray(HEADER+SLOT_BYTES);self.sources={};self.waiting={};self.ready=set();self.seen=set();self.applied=set();self.resolved=set()
        self.pending_seen=set();self.late_ready=set();self.unusable=set();self.original=original;self.occupied=set();self.known=set(sources);self.rendered=set();self.runtime=set();self.captured=set();self.render_calls=0;self.targets=set()
        for s in sources:
            raw=s.encode("utf-16le");require(0<len(raw)<=8190,"LIVE_SOURCE_LIMIT")
            h=hash_text(raw);i=h&(SLOTS-1)
            while i in self.occupied:i=(i+1)&(SLOTS-1)
            self.occupied.add(i)
            src=len(self.data);self.data.extend(raw+b"\0\0");self.data.extend(b"\0"*(align8(len(self.data))-len(self.data)))
            dst=len(self.data);cap=align8(max(128,4*len(raw)+64));self.data.extend(b"\0"*cap)
            slot=HEADER+i*32;struct.pack_into("<QQQI4B",self.data,slot,h,src,dst,len(raw),0,0,0,0)
            keys=tuple(opus.key(f) for f in opus.fragments(s))
            self.sources[i]=(s,src,dst,cap,keys);self.waiting[i]=self.sources[i]
        self.capture_offset=len(self.data);self.data.extend(b"\0"*CAPTURE_BYTES)
        self.dynamic_base=len(self.data);self.dynamic_next=self.dynamic_base
        self.data.extend(b"\0"*DYNAMIC_BYTES)
        require(len(self.data)<64*1024*1024,"LIVE_BUFFER_LIMIT")
    def ready_updates(self,mem,rejected,unicode_mode):
        out=[]
        for i,(src,_,dst,cap,keys) in list(self.waiting.items()):
            guide=self.guides.get(src,{})
            gkeys={opus.key(f) for f in guide}
            if not all(k in mem or k in rejected or k in gkeys for k in keys):continue
            def lookup(s):
                t=guide.get(s,mem.get(opus.key(s)));return t if opus.good(s,t) else None
            t=transform(src,lookup,unicode_mode)
            self.waiting.pop(i);self.resolved.add(i)
            if t==src:self.unusable.add(i);continue
            raw=t.encode("utf-16le")+b"\0\0"
            if len(raw)>cap or len(raw)>8190:self.unusable.add(i);continue
            self.targets.add(t);out.append((i,dst,raw))
        return out
    def snapshot(self,base,mem,rejected,unicode_mode):
        b=bytearray(self.data)
        for i,(s,src,dst,cap,keys) in self.sources.items():
            off=HEADER+32*i;struct.pack_into("<QQ",b,off+8,base+src,base+dst)
        for i,dst,raw in self.ready_updates(mem,rejected,unicode_mode):
            b[dst:dst+len(raw)]=raw;b[HEADER+32*i+28]=1;self.ready.add(i)
        return bytes(b)
    def refresh(self,remote,mem,rejected,unicode_mode):
        for i,dst,raw in self.ready_updates(mem,rejected,unicode_mode):
            remote.write(remote.data+dst,raw)
            remote.write(remote.data+HEADER+32*i+28,b"\x01")
            self.ready.add(i)
            if i in self.pending_seen:self.late_ready.add(i)
    def observations(self,b):
        require(len(b)==HEADER+SLOT_BYTES,"LIVE_OBSERVATION_SIZE")
        self.render_calls,calls=struct.unpack_from("<QQ",b,0);new=[]
        for i,(s,*_) in self.sources.items():
            off=HEADER+32*i
            if b[off+29] and i not in self.seen:
                self.seen.add(i);new.append(s)
                if i not in self.ready:self.pending_seen.add(i)
            if b[off+30]:self.applied.add(i)
            if b[off+31]:self.rendered.add(i)
        return calls,new
    def capture(self,remote):
        result=[];base=remote.data+self.capture_offset
        b=remote.read(base,CAPTURE_BYTES)
        for i in range(CAPTURE_SLOTS):
            offset=i*CAPTURE_STRIDE;state,n=struct.unpack_from("<II",b,offset)
            if state!=2:continue
            remote.write(base+offset,b"\0"*4)
            if not 6<=n<=1024 or n%2:continue
            try:s=b[offset+8:offset+8+n].decode("utf-16le")
            except UnicodeError:continue
            if not candidate(s) or s in self.known or s in self.captured or s in self.targets:continue
            # Reject paths, identifiers and suspect control data in live output.
            if "\x00" in s or not any(c==" " for c in s) and len(s)<4:continue
            if len(self.captured)>=3000:continue
            self.captured.add(s)
            if self.add_runtime(remote,s):result.append(s)
        return result
    def add_runtime(self,remote,s):
        if s in self.known or len(self.occupied)>=SLOTS*3//4:return False
        raw=s.encode("utf-16le");h=hash_text(raw);i=h&(SLOTS-1)
        while i in self.occupied:i=(i+1)&(SLOTS-1)
        src=self.dynamic_next;dst=align8(src+len(raw)+2);cap=align8(max(128,4*len(raw)+64));end=dst+cap
        if end>len(self.data):return False
        remote.write(remote.data+src,raw+b"\0\0")
        off=remote.data+HEADER+i*32
        # Hash is published last, after all immutable slot fields.
        remote.write(off+8,struct.pack("<QQI4B",remote.data+src,remote.data+dst,len(raw),0,0,0,0))
        remote.write(off,struct.pack("<Q",h))
        keys=tuple(opus.key(f) for f in opus.fragments(s))
        self.sources[i]=(s,src,dst,cap,keys);self.waiting[i]=self.sources[i]
        self.guides[s]=control_lookup(s)
        self.occupied.add(i);self.known.add(s);self.runtime.add(i);self.dynamic_next=end
        return True

if os.name=="nt":
    K=ctypes.WinDLL("kernel32",use_last_error=True);N=ctypes.WinDLL("ntdll",use_last_error=True)
    P=ctypes.c_void_p;S=ctypes.c_size_t;D=w.DWORD;H=w.HANDLE;B=w.BOOL
    def api(n,rest,args,lib=K):
        f=getattr(lib,n);f.restype=rest;f.argtypes=args;return f
    class START(ctypes.Structure):
        _fields_=[("cb",D),("reserved",w.LPWSTR),("desktop",w.LPWSTR),("title",w.LPWSTR),("x",D),("y",D),("xsize",D),("ysize",D),("xchars",D),("ychars",D),("fill",D),("flags",D),("show",w.WORD),("reserved2len",w.WORD),("reserved2",P),("stdin",H),("stdout",H),("stderr",H)]
    class PI(ctypes.Structure):
        _fields_=[("process",H),("thread",H),("pid",D),("tid",D)]
    class PROCESS(ctypes.Structure):
        _fields_=[("size",D),("usage",D),("pid",D),("heap",S),("module",D),("threads",D),("parent",D),("priority",w.LONG),("flags",D),("exe",w.WCHAR*260)]
    class THREAD(ctypes.Structure):
        _fields_=[("size",D),("usage",D),("tid",D),("pid",D),("base",w.LONG),("delta",w.LONG),("flags",D)]
    create=api("CreateProcessW",B,[w.LPCWSTR,w.LPWSTR,P,P,B,D,P,w.LPCWSTR,ctypes.POINTER(START),ctypes.POINTER(PI)])
    close=api("CloseHandle",B,[H]);resume=api("ResumeThread",D,[H]);suspend=api("SuspendThread",D,[H])
    rpm=api("ReadProcessMemory",B,[H,P,P,S,ctypes.POINTER(S)]);wpm=api("WriteProcessMemory",B,[H,P,P,S,ctypes.POINTER(S)])
    alloc=api("VirtualAllocEx",P,[H,P,S,D,D]);free=api("VirtualFreeEx",B,[H,P,S,D])
    protect=api("VirtualProtectEx",B,[H,P,S,D,ctypes.POINTER(D)]);flush=api("FlushInstructionCache",B,[H,P,S])
    query=api("NtQueryInformationProcess",ctypes.c_long,[H,D,P,D,ctypes.POINTER(D)],N)
    snapshot=api("CreateToolhelp32Snapshot",H,[D,D]);pf=api("Process32FirstW",B,[H,ctypes.POINTER(PROCESS)]);pn=api("Process32NextW",B,[H,ctypes.POINTER(PROCESS)])
    tf=api("Thread32First",B,[H,ctypes.POINTER(THREAD)]);tn=api("Thread32Next",B,[H,ctypes.POINTER(THREAD)])
    openp=api("OpenProcess",H,[D,B,D]);opent=api("OpenThread",H,[D,B,D]);ctx=api("GetThreadContext",B,[H,P])
    path_of=api("QueryFullProcessImageNameW",B,[H,D,w.LPWSTR,ctypes.POINTER(D)])
    wait=api("WaitForSingleObject",D,[H,D]);exitcode=api("GetExitCodeProcess",B,[H,ctypes.POINTER(D)])
    terminate=api("TerminateProcess",B,[H,w.UINT])
    INVALID=ctypes.c_void_p(-1).value
    def must(ok,stage):
        if not ok:raise OSError(ctypes.get_last_error(),stage)
    def iter_snapshot(kind,typ,first,nextfn):
        h=snapshot(kind,0);must(h not in (None,INVALID),"SNAPSHOT")
        try:
            p=typ();p.size=ctypes.sizeof(p)
            if not first(h,ctypes.byref(p)):return
            while True:
                yield p
                p.size=ctypes.sizeof(p)
                if not nextfn(h,ctypes.byref(p)):break
        finally:close(h)
    def processes(exe):
        wanted=os.path.normcase(os.path.abspath(exe))
        found=[]
        for p in iter_snapshot(2,PROCESS,pf,pn):
            if p.exe.lower()!="mt.exe":continue
            h=openp(0x1000,False,p.pid)
            if not h:continue
            try:
                b=ctypes.create_unicode_buffer(32768);n=D(len(b))
                if path_of(h,0,b,ctypes.byref(n)) and os.path.normcase(os.path.abspath(b.value))==wanted:found.append(p.pid)
            finally:close(h)
        return found
    class Remote:
        def __init__(self,h,pid,thread=None):
            self.h=h;self.pid=pid;self.thread=thread;self.data=0;self.code=0;self.base=0;self.installed=False
        @classmethod
        def launch(cls,exe):
            require(regular(exe) and file_digest(exe)==PINS["MT.exe"],"LIVE_EXACT_PROFILE")
            s=START();s.cb=ctypes.sizeof(s);p=PI();cmd=ctypes.create_unicode_buffer('"'+str(exe)+'"')
            must(create(str(exe),cmd,None,None,False,4,None,str(exe.parent),ctypes.byref(s),ctypes.byref(p)),"CREATE_MT_SUSPENDED")
            return cls(p.process,p.pid,p.thread)
        @classmethod
        def attach(cls,exe,pid):
            require(regular(exe) and file_digest(exe)==PINS["MT.exe"] and pid in processes(exe),"LIVE_EXACT_RELAUNCH")
            h=openp(0x00100438,False,pid);must(h,"OPEN_EXACT_MT")
            b=ctypes.create_unicode_buffer(32768);n=D(len(b))
            if not path_of(h,0,b,ctypes.byref(n)) or os.path.normcase(os.path.abspath(b.value))!=os.path.normcase(os.path.abspath(exe)):
                close(h);raise ValueError("LIVE_PROCESS_PATH")
            return cls(h,pid)
        def read(self,p,n):
            buf=ctypes.create_string_buffer(n);done=S()
            must(rpm(self.h,p,buf,n,ctypes.byref(done)) and done.value==n,"LIVE_READ")
            return buf.raw
        def write(self,p,b):
            buf=ctypes.create_string_buffer(b);done=S()
            must(wpm(self.h,p,buf,len(b),ctypes.byref(done)) and done.value==len(b),"LIVE_WRITE")
        def reserve(self,n,flags=4):
            p=alloc(self.h,None,n,0x3000,flags);must(p,"LIVE_ALLOC");return p
        def image(self):
            info=(P*6)();n=D()
            must(query(self.h,0,ctypes.byref(info),ctypes.sizeof(info),ctypes.byref(n))==0 and info[1],"LIVE_PEB")
            base=struct.unpack("<Q",self.read(info[1]+16,8))[0];head=self.read(base,4096)
            pe=struct.unpack_from("<I",head,60)[0]
            require(head[:2]==b"MZ" and 64<=pe<4000 and head[pe:pe+6]==b"PE\0\0\x64\x86","LIVE_PE")
            self.base=base
            for rva,n,h,_ in PROFILE:require(digest(self.read(base+rva,n))==h,"LIVE_SIGNATURE")
        def freeze(self):
            # Used only for an exact Steam-relaunched MT process. Abort if
            # any thread is in a target function or cannot be inspected.
            handles={};limit=time.monotonic()+1.5
            try:
                while True:
                    ids={t.tid for t in iter_snapshot(4,THREAD,tf,tn) if t.pid==self.pid}
                    for tid in ids-set(handles):
                        h=opent(0x004a,False,tid);must(h,"LIVE_OPEN_THREAD")
                        if suspend(h)==0xffffffff:close(h);raise OSError("LIVE_SUSPEND")
                        handles[tid]=h
                    if ids<=set(handles) and ids=={t.tid for t in iter_snapshot(4,THREAD,tf,tn) if t.pid==self.pid}:break
                    require(time.monotonic()<limit,"LIVE_THREAD_RACE")
                require(handles,"LIVE_THREADS")
                for h in handles.values():
                    raw=ctypes.create_string_buffer(1248);a=(ctypes.addressof(raw)+15)&~15
                    ctypes.c_uint32.from_address(a+48).value=0x00100001
                    must(ctx(h,a),"LIVE_CONTEXT")
                    rip=ctypes.c_uint64.from_address(a+248).value
                    require(not any(self.base+r<=rip<self.base+r+n for r,n,_,_ in PROFILE),"LIVE_THREAD_IN_LOOKUP")
                return handles
            except BaseException:
                self.thaw(handles);raise
        def thaw(self,handles):
            for h in handles.values():resume(h);close(h)
        def patch(self,addr,b):
            old=D();must(protect(self.h,addr,len(b),0x40,ctypes.byref(old)),"LIVE_PAGE_PROTECT")
            try:self.write(addr,b);must(flush(self.h,addr,len(b)),"LIVE_FLUSH")
            finally:
                tmp=D();must(protect(self.h,addr,len(b),old.value,ctypes.byref(tmp)),"LIVE_RESTORE_PROTECTION")
        def install(self,catalog,mem,rejected,unicode_mode):
            self.image();changes=[];frozen={}
            try:
                self.data=self.reserve(len(catalog.data));self.write(self.data,catalog.snapshot(self.data,mem,rejected,unicode_mode))
                blob=bytearray(hookblob.BLOB);struct.pack_into("<Q",blob,hookblob.PTR,self.data+HEADER)
                struct.pack_into("<Q",blob,hookblob.CAPTURE,self.data+catalog.capture_offset)
                # Replay only complete, non-relative, verified prolog instructions.
                # These are read from the local executable in memory, not distributed.
                trampolines=[]
                for rva,pointer in ((0x15b070,hookblob.SETTER_TRAMP),(0x135530,hookblob.PARSER_TRAMP)):
                    prefix=self.read(self.base+rva,15)
                    offset=len(blob);blob.extend(prefix+b"\xff\x25\0\0\0\0"+struct.pack("<Q",self.base+rva+15))
                    trampolines.append((pointer,offset))
                self.code=self.reserve(len(blob))
                for pointer,offset in trampolines:struct.pack_into("<Q",blob,pointer,self.code+offset)
                self.write(self.code,bytes(blob));old=D()
                must(protect(self.h,self.code,len(blob),0x20,ctypes.byref(old)),"LIVE_CODE_RX");must(flush(self.h,self.code,len(blob)),"LIVE_CODE_FLUSH")
                if not self.thread:frozen=self.freeze()
                for rva,n,h,off in PROFILE:
                    addr=self.base+rva;original=self.read(addr,n);require(digest(original)==h,"LIVE_SIGNATURE_CHANGED")
                    changes.append((addr,original[:14]))
                    jump=b"\xff\x25\0\0\0\0"+struct.pack("<Q",self.code+off)
                    self.patch(addr,jump)
                    require(self.read(addr,14)==jump,"LIVE_PATCH_VERIFY")
                self.installed=True
            except BaseException:
                for addr,b in reversed(changes):self.patch(addr,b)
                for p in (self.code,self.data):
                    if p:free(self.h,p,0,0x8000)
                self.code=self.data=0
                raise
            finally:
                if frozen:self.thaw(frozen)
        def start(self):
            if self.thread:
                must(resume(self.thread)!=0xffffffff,"LIVE_RESUME_MT")
                close(self.thread);self.thread=None
        def poll(self):
            v=wait(self.h,0)
            if v==0x102:return None
            must(v==0,"LIVE_WAIT")
            code=D();must(exitcode(self.h,ctypes.byref(code)),"LIVE_EXIT_CODE");return code.value
        def close(self):
            if self.thread:
                # Only our not-yet-started child can be terminated on failed
                # setup. Never terminate or suspend Steam itself.
                terminate(self.h,1);close(self.thread);self.thread=None
            if self.h:close(self.h);self.h=None
