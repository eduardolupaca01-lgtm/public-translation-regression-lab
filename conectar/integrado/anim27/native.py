"""Read and update only the verified native ANIM string table of the launched game.
No code patch, no process injection, no external subtitles, no pointer replacement.
The observed Rintsuma loader allocates each NUL-terminated string independently.
Live updates never exceed the exact length reserved at load time.
"""
import ctypes as C,struct,time,threading,hashlib
from collections import Counter
U32=struct.Struct('<I')
RINTSUMA='3b8d643900520a8ba24119c4df996611cb22013de42b7773bdd6d64d5df17f54'
HOMESTAY='d87647b79f856712313878bb36c8fa2c7756c2fa384c0d4c54397f17d043352e'
# Verified by disassembly of the exact Rintsuma executable; no fixed addresses
# for other versions. Generic discovery requires independent string matches.
RINTSUMA_TABLE_RVA=0x6655a5c
RINTSUMA_COUNT_RVA=0x65f3fd8
def padded_table(s,table,reserve):
    """Only reserve later untranslated lines, never the speaker/voice/script data.
    Trim the padding as soon as the native table is proven. First 180 messages
    remain untouched to avoid affecting the first visible screen during startup.
    """
    out=table[:];reserved={}
    if reserve:
        for i,e in s.by_index.items():
            src=table[i]
            if src!=s.strings[i] or e.message_id in range(180) or not src:continue
            cap=min(768,max(len(src)+24, int(len(src)*1.75)+24))
            if cap>len(src):
                out[i]=src+b' '*(cap-len(src));reserved[i]=len(src)
    return out,reserved

def verify_table(mem,base,table,indices):
    if base<=0 or base%4:return None
    raw=mem.read(base,4*(len(table)-1))
    if len(raw)!=4*(len(table)-1):return None
    ptrs=struct.unpack('<'+'I'*(len(table)-1),raw)
    # Require distant, independent positions including non-dialogue resources.
    for i in indices:
        b=table[i];p=ptrs[i]
        if not p or p<0x10000 or mem.read(p,len(b)+1)!=b+b'\0':return None
    return ptrs

def anchors(table):
    nonempty=[i for i,b in enumerate(table[:-1]) if len(b)>=4]
    if len(nonempty)<16:return nonempty
    return sorted(set(nonempty[j*(len(nonempty)-1)//23] for j in range(24)))

class Memory:
    def __init__(self,pid):
        from ctypes import wintypes as w
        self.k=C.WinDLL('kernel32',use_last_error=True);k=self.k
        def api(n,r,a):
            f=getattr(k,n);f.restype=r;f.argtypes=a;return f
        self.open=api('OpenProcess',w.HANDLE,[w.DWORD,w.BOOL,w.DWORD])
        self.close_handle=api('CloseHandle',w.BOOL,[w.HANDLE])
        self.rpm=api('ReadProcessMemory',w.BOOL,[w.HANDLE,C.c_void_p,C.c_void_p,C.c_size_t,C.POINTER(C.c_size_t)])
        self.wpm=api('WriteProcessMemory',w.BOOL,[w.HANDLE,C.c_void_p,C.c_void_p,C.c_size_t,C.POINTER(C.c_size_t)])
        class MBI(C.Structure):
            _fields_=[('base',C.c_void_p),('allocation',C.c_void_p),('allocation_protect',w.DWORD),('partition',w.WORD),('region',C.c_size_t),('state',w.DWORD),('protect',w.DWORD),('type',w.DWORD)]
        self.MBI=MBI
        self.query=api('VirtualQueryEx',C.c_size_t,[w.HANDLE,C.c_void_p,C.POINTER(MBI),C.c_size_t])
        self.h=self.open(0x400|0x1000|0x10|0x20|0x8,False,pid)
        if not self.h:raise OSError('ANIM_NATIVE_ACCESS')
    def read(self,addr,n):
        if not 0<addr<0x100000000 or not 0<n<=32<<20 or addr+n>0x100000000:return b''
        b=C.create_string_buffer(n);got=C.c_size_t()
        if not self.rpm(self.h,addr,b,n,C.byref(got)) or got.value!=n:return b''
        return b.raw
    def write(self,addr,b):
        if not 0<addr<0x100000000 or addr+len(b)>0x100000000 or not 0<len(b)<=769:return False
        got=C.c_size_t();buf=C.create_string_buffer(b)
        return bool(self.wpm(self.h,addr,buf,len(b),C.byref(got)) and got.value==len(b))
    def chunks(self,stop,overlap=1024):
        a=0x10000;budget=768<<20
        while a<0x80000000 and budget>0 and not stop.is_set():
            m=self.MBI()
            if not self.query(self.h,a,C.byref(m),C.sizeof(m)):break
            start=int(m.base or 0);end=start+int(m.region)
            if end<=a:break
            # Only non-executable, writable committed data: never inspect
            # image code or write into foreign regions.
            if m.state==0x1000 and m.protect in (4,8):
                p=max(start,a)
                while p<end and budget>0 and not stop.is_set():
                    n=min((1<<20)+overlap,end-p,budget)
                    if n<=0:break
                    b=self.read(p,n)
                    if b:yield p,b
                    budget-=n;p+=min(n,1<<20)
                    if budget%(16<<20)<(1<<20):stop.wait(.005)
            a=end
    def close(self):
        if self.h:self.close_handle(self.h);self.h=None

def discover(mem,table,stop,known=0):
    ids=anchors(table)
    if len(ids)<16:return None
    if known:
        ptrs=verify_table(mem,known,table,ids)
        if ptrs:return known,ptrs
    # Probe one unique long string and match the corresponding indexed
    # address in the table. Never accept a lone matching text or a screen OCR.
    counts=Counter(table)
    eligible=[i for i in ids if len(table[i])>=24 and counts[table[i]]==1]
    if not eligible:return None
    idx=max(eligible,key=lambda i:len(table[i]));needle=table[idx]+b'\0'
    found=set()
    for base,b in mem.chunks(stop):
        pos=b.find(needle)
        while pos>=0:
            found.add(base+pos)
            if len(found)>12:return None
            pos=b.find(needle,pos+1)
    if not found:return None
    patterns={U32.pack(p):p for p in found}
    matches={}
    for base,b in mem.chunks(stop):
        for needle,p in patterns.items():
            pos=b.find(needle)
            while pos>=0:
                slot=base+pos;candidate=slot-4*idx
                if slot%4==0 and candidate not in matches:
                    ptrs=verify_table(mem,candidate,table,ids)
                    if ptrs:matches[candidate]=ptrs
                    if len(matches)>1:return None
                pos=b.find(needle,pos+1)
        if stop.is_set():return None
    return next(iter(matches.items())) if len(matches)==1 else None

class Bridge:
    def __init__(self,pid,exe,pin,s,loaded,reserved,lookup):
        self.pid=pid;self.exe=exe;self.pin=pin;self.s=s;self.loaded=loaded
        self.reserved=reserved;self.lookup=lookup;self.stop=threading.Event()
        self.state='buscando tabla';self.applied=Counter();self.too_long=0;self.errors=0;self.trimmed=0
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def close(self):
        self.stop.set();self.thread.join(3)
    def run(self):
        from winlaunch import pathof,same_file
        mem=None
        try:
            p=pathof(self.pid)
            if p is None or not same_file(p,self.exe):raise ValueError('ANIM_PID')
            mem=Memory(self.pid)
            known=0
            if self.pin==RINTSUMA:
                import win32process
                try:
                    mod=win32process.EnumProcessModules(int(mem.h))[0]
                    known=mod+RINTSUMA_TABLE_RVA
                except Exception:pass
            table=None
            for _ in range(30 if known else 3):
                if self.stop.is_set():return
                if known:
                    ptrs=verify_table(mem,known,self.loaded,anchors(self.loaded))
                    table=(known,ptrs) if ptrs else None
                else:table=discover(mem,self.loaded,self.stop)
                if table:break
                self.stop.wait(1.2)
            if not table:self.state='tabla no verificada';return
            base,ptrs=table;self.state='conectado'
            cap={i:len(self.loaded[i]) for i in self.s.by_index}
            current={i:self.loaded[i] for i in self.s.by_index}
            waiting=set(self.s.by_index)
            def valid(i,b):
                # Every write revalidates pointer slot and exact existing
                # NUL-terminated bytes within the original allocation.
                return (mem.read(base+4*i,4)==U32.pack(ptrs[i]) and mem.read(ptrs[i],len(b)+1)==b+b'\0')
            for i,n in self.reserved.items():
                if self.stop.is_set():return
                old=current[i]
                if not valid(i,old):self.errors+=1;waiting.discard(i);continue
                if mem.write(ptrs[i]+n,b'\0'):
                    current[i]=old[:n];self.trimmed+=1
                else:self.errors+=1;waiting.discard(i)
            # Check exact native strings only. No rewrite of pointers, voice,
            # colors, rendering, window position, input or animation state.
            while waiting and not self.stop.is_set():
                for i in list(waiting):
                    if self.stop.is_set():return
                    e=self.s.by_index[i];b=self.s.replacement(e,self.lookup)
                    if b is None:continue
                    if b is False or b==current[i]:
                        waiting.discard(i);continue
                    if len(b)>cap[i]:waiting.discard(i);self.too_long+=1;continue
                    if not valid(i,current[i]):self.errors+=1;waiting.discard(i);continue
                    if not mem.write(ptrs[i],b+b'\0') or mem.read(ptrs[i],len(b)+1)!=b+b'\0':
                        self.errors+=1;waiting.discard(i);continue
                    self.applied[e.kind]+=1;waiting.discard(i)
                self.stop.wait(1.2)
        except Exception as e:self.state='sin conexion:'+type(e).__name__
        finally:
            if mem:mem.close()
    def stats(self):
        return {'status':self.state,'applied':dict(self.applied),'capacity_pending':self.too_long,'errors':self.errors,'trimmed':self.trimmed}
