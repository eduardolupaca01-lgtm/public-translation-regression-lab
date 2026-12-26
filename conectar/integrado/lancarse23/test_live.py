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
    if os.name=="nt":
        from ctypes import wintypes as w
        k=C.WinDLL("kernel32",use_last_error=True);k.VirtualAlloc.argtypes=[C.c_void_p,C.c_size_t,w.DWORD,w.DWORD];k.VirtualAlloc.restype=C.c_void_p
        k.VirtualProtect.argtypes=[C.c_void_p,C.c_size_t,w.DWORD,C.POINTER(w.DWORD)]
        k.VirtualFree.argtypes=[C.c_void_p,C.c_size_t,w.DWORD]
        k.GetCurrentProcess.restype=w.HANDLE;k.FlushInstructionCache.argtypes=[w.HANDLE,C.c_void_p,C.c_size_t]
        p=k.VirtualAlloc(None,len(blob),0x3000,4);assert p;C.memmove(p,bytes(blob),len(blob))
        old=w.DWORD();assert k.VirtualProtect(p,len(blob),0x20,C.byref(old));assert k.FlushInstructionCache(k.GetCurrentProcess(),p,len(blob))
        fun=C.WINFUNCTYPE(C.c_void_p,C.c_void_p,C.c_uint32)
        def call(off,tab,i):return fun(p+off)(tab,i)
        def release():assert k.VirtualFree(p,0,0x8000)
    else:
        import mmap,subprocess,tempfile
        from pathlib import Path
        tmp=tempfile.TemporaryDirectory();src=Path(tmp.name)/"call.c";so=src.with_suffix(".so")
        src.write_text('#include <stdint.h>\ntypedef void* (__attribute__((ms_abi)) *lookup)(void*,uint32_t);\nvoid* invoke(void* f,void* a,uint32_t i){return ((lookup)f)(a,i);}\n')
        subprocess.run(["cc","-shared","-fPIC","-o",str(so),str(src)],check=True)
        library=C.CDLL(str(so));library.invoke.argtypes=[C.c_void_p,C.c_void_p,C.c_uint32];library.invoke.restype=C.c_void_p
        code=mmap.mmap(-1,len(blob),prot=mmap.PROT_READ|mmap.PROT_WRITE|mmap.PROT_EXEC);code.write(blob)
        p=C.addressof(C.c_char.from_buffer(code))
        def call(off,tab,i):return library.invoke(p+off,tab,i)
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
    finally:release()
    print("LANCARSE_V02_NATIVE_LOOKUP_LIVE_UPDATE_OK")
if __name__=="__main__":self_test()
