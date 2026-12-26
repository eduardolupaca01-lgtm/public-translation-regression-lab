"""Execute the real Win64 lookup blob with only synthetic MTBL strings."""
import ctypes as C,struct,os
from lpkg import CONTROL,candidate
from tests import table
import hookblob,translate as opus
from live import Catalog,HEADER,SLOT_BYTES
opus.CONTROL=CONTROL;opus.visible=candidate
def self_test():
    texts=["This is a test.","Choose another option.","An unknown example.","Hello there!"]
    rows=[(1,1,n,t) for n,t in enumerate(texts[:2])]
    cat=Catalog(rows);mem={opus.key(texts[0]):"Esta es una prueba."}
    buf=C.create_string_buffer(len(cat.data));base=C.addressof(buf)
    C.memmove(base,cat.snapshot(base,mem,{},True),len(cat.data))
    blob=bytearray(hookblob.BLOB);struct.pack_into("<Q",blob,hookblob.PTR,base+HEADER)
    struct.pack_into("<Q",blob,hookblob.CAPTURE,base+cat.capture_offset)
    if os.name=="nt":
        from ctypes import wintypes as w
        k=C.WinDLL("kernel32",use_last_error=True);k.VirtualAlloc.argtypes=[C.c_void_p,C.c_size_t,w.DWORD,w.DWORD];k.VirtualAlloc.restype=C.c_void_p
        k.VirtualProtect.argtypes=[C.c_void_p,C.c_size_t,w.DWORD,C.POINTER(w.DWORD)]
        k.VirtualFree.argtypes=[C.c_void_p,C.c_size_t,w.DWORD]
        k.GetCurrentProcess.restype=w.HANDLE;k.FlushInstructionCache.argtypes=[w.HANDLE,C.c_void_p,C.c_size_t]
        four=C.WINFUNCTYPE(C.c_void_p,C.c_void_p,C.c_void_p,C.c_void_p,C.c_void_p)
        @four
        def set_return(a,b,c,d):return b if a==17 and c==19 and d==20 else 0
        @four
        def parse_return(a,b,c,d):return d if a==17 and b==18 and c==19 else 0
        struct.pack_into("<Q",blob,hookblob.SETTER_TRAMP,C.cast(set_return,C.c_void_p).value)
        struct.pack_into("<Q",blob,hookblob.PARSER_TRAMP,C.cast(parse_return,C.c_void_p).value)
        p=k.VirtualAlloc(None,len(blob),0x3000,4);assert p;C.memmove(p,bytes(blob),len(blob))
        old=w.DWORD();assert k.VirtualProtect(p,len(blob),0x20,C.byref(old));assert k.FlushInstructionCache(k.GetCurrentProcess(),p,len(blob))
        fun=C.WINFUNCTYPE(C.c_void_p,C.c_void_p,C.c_uint32)
        def call(off,tab,i):return fun(p+off)(tab,i)
        def rawcall(off,a,b,c,d):return four(p+off)(a,b,c,d)
        def release():assert k.VirtualFree(p,0,0x8000)
    else:
        import mmap,subprocess,tempfile
        from pathlib import Path
        tmp=tempfile.TemporaryDirectory();src=Path(tmp.name)/"call.c";so=src.with_suffix(".so")
        src.write_text('#include <stdint.h>\ntypedef void* (__attribute__((ms_abi)) *lookup)(void*,uint32_t);\nvoid* invoke(void* f,void* a,uint32_t i){return ((lookup)f)(a,i);}\n'
            'typedef void* (__attribute__((ms_abi)) *raw)(void*,void*,void*,void*);\nvoid* invoke4(void* f,void* a,void* b,void* c,void* d){return ((raw)f)(a,b,c,d);}\n'
            'void* __attribute__((ms_abi)) set_return(void* a,void* b,void* c,void* d){return a==(void*)17&&c==(void*)19&&d==(void*)20?b:0;}\n'
            'void* __attribute__((ms_abi)) parse_return(void* a,void* b,void* c,void* d){return a==(void*)17&&b==(void*)18&&c==(void*)19?d:0;}\n')
        subprocess.run(["cc","-shared","-fPIC","-o",str(so),str(src)],check=True)
        library=C.CDLL(str(so));library.invoke.argtypes=[C.c_void_p,C.c_void_p,C.c_uint32];library.invoke.restype=C.c_void_p
        library.invoke4.argtypes=[C.c_void_p]*5;library.invoke4.restype=C.c_void_p
        struct.pack_into("<Q",blob,hookblob.SETTER_TRAMP,C.cast(library.set_return,C.c_void_p).value)
        struct.pack_into("<Q",blob,hookblob.PARSER_TRAMP,C.cast(library.parse_return,C.c_void_p).value)
        code=mmap.mmap(-1,len(blob),prot=mmap.PROT_READ|mmap.PROT_WRITE|mmap.PROT_EXEC);code.write(blob)
        p=C.addressof(C.c_char.from_buffer(code))
        def call(off,tab,i):return library.invoke(p+off,tab,i)
        def rawcall(off,a,b,c,d):return library.invoke4(p+off,a,b,c,d)
        def release():code.close();tmp.cleanup()
    raw=table([texts[0],None,texts[1],texts[2],texts[3]])
    tb=C.create_string_buffer(raw);addr=C.addressof(tb)
    def output(p):
        if not p:return None
        result=bytearray()
        for i in range(8192):
            x=C.string_at(p+2*i,2)
            if x==b"\0\0":return result.decode("utf-16le")
            result.extend(x)
        raise AssertionError("NO_NULL")
    class Local:
        data=base
        def write(self,p,b):C.memmove(p,b,len(b))
        def read(self,p,n):return C.string_at(p,n)
    try:
        for off in (hookblob.CLAMP,hookblob.STRICT):
            assert output(call(off,addr,100))=="Esta es una prueba."
            assert call(off,addr,101) is None
            assert output(call(off,addr,102))==texts[1]
            assert output(call(off,addr,103))==texts[2]
            assert call(off,addr,105) is None
            assert call(off,None,100) is None
        assert output(call(hookblob.CLAMP,addr,99))=="Esta es una prueba."
        assert call(hookblob.STRICT,addr,99) is None
        calls,seen=cat.observations(C.string_at(base,HEADER+SLOT_BYTES))
        assert calls>=7 and set(seen)==set(texts[:2]) and len(cat.applied)==1
        mem[opus.key(texts[1])]="Elige otra opción."
        cat.refresh(Local(),mem,{},True)
        assert output(call(hookblob.STRICT,addr,102))=="Elige otra opción."
        calls,seen=cat.observations(C.string_at(base,HEADER+SLOT_BYTES))
        assert not seen and len(cat.applied)==2
        # A new scene may load the same MTBL into a different memory address.
        tb2=C.create_string_buffer(table([texts[1]],base=500))
        assert output(call(hookblob.STRICT,C.addressof(tb2),500))=="Elige otra opción."
        def ptr(t):return C.create_string_buffer(t.encode("utf-16le")+b"\0\0")
        direct=ptr(texts[1]);a=C.addressof(direct)
        assert output(rawcall(hookblob.SETTER,17,a,19,20))=="Elige otra opción."
        assert output(rawcall(hookblob.PARSER,17,18,19,a))=="Elige otra opción."
        # Capture a previously unseen string directly from either render path.
        unknown=ptr(texts[2]);a=C.addressof(unknown)
        assert output(rawcall(hookblob.PARSER,17,18,19,a))==texts[2]
        assert cat.capture(Local())==[texts[2]]
        assert len(cat.runtime)==1
        mem[opus.key(texts[2])]="Un ejemplo desconocido."
        cat.refresh(Local(),mem,{},True)
        assert output(rawcall(hookblob.SETTER,17,a,19,20))=="Un ejemplo desconocido."
        cat.observations(C.string_at(base,HEADER+SLOT_BYTES))
        assert cat.render_calls==4 and len(cat.rendered)==2
    finally:release()
    print("LANCARSE_V04_NATIVE_LOOKUP_RENDER_CAPTURE_LIVE_UPDATE_OK")
def hud_test():
    if os.name!="nt":return
    import hud as h,time
    win=h.create(0,"STATIC","Synthetic game",0x90cf0000,30,30,640,480,None,None,h.module(None),None)
    assert win
    original_fg=h.foreground;original_key=h.async_key;badge=None
    def until(f,t=4):
        end=time.monotonic()+t
        while time.monotonic()<end:
            if f():return True
            time.sleep(.04)
        return False
    try:
        h.foreground=lambda:win;h.async_key=lambda code:0
        badge=h.HUD();badge.tick(os.getpid(),"Synthetic status")
        assert until(lambda:badge.ever_shown and badge.paint_count>0),badge.diagnostics()
        assert badge.layered and badge.geometry and badge.display_mode=="windowed"
        h.async_key=lambda code:0x8000
        assert until(lambda:badge.expanded and badge.f10_count==1)
        assert h.visible(badge.handle)
        time.sleep(.08);assert badge.f10_count==1
        h.async_key=lambda code:0;time.sleep(.12)
        h.async_key=lambda code:0x8000
        assert until(lambda:not badge.expanded and badge.f10_count==2)
        h.foreground=lambda:None
        # Some Windows runners return a null handle (rather than None); both
        # cases should hide without disturbing the test window.
        assert until(lambda:not badge.shown)
        print("LANCARSE_V04_LAYERED_DPI_F10_WINDOW_OK")
    finally:
        if badge:badge.close()
        h.foreground=original_fg;h.async_key=original_key
        h.destroy(win)
if __name__=="__main__":self_test();hud_test()
