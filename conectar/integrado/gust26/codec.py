"""Isolated, pinned Gust Tools CLI subprocess (VitaSmith GPL-3.0-or-later)."""
import os,subprocess,tempfile,struct
from pathlib import Path
MAX_ENC=32<<20
MAX_RAW=32<<20
def header(data):
    if len(data)<48 or len(data)>MAX_ENC or len(data)%16 or data[:4]!=b'\x03\0\0\0':raise ValueError('GUST_FT_V3_HEADER')
    n=struct.unpack_from('<I',data,4)[0]
    if not 0<n<=MAX_RAW:raise ValueError('GUST_FT_V3_WORK_SIZE')
    return n
def run(exe,data,decode):
    if decode:header(data)
    elif not 0<len(data)<=MAX_RAW:raise ValueError('GUST_RAW_SIZE')
    exe=Path(exe).resolve()
    if not exe.is_file():raise ValueError('GUST_CODEC_MISSING')
    with tempfile.TemporaryDirectory(prefix='IA-Gust-') as work:
        p=Path(work);name='payload.xml.e' if decode else 'payload.xml';target=p/('payload.xml' if decode else 'payload.xml.e')
        (p/name).write_bytes(data)
        flag=0x08000000 if os.name=='nt' else 0
        r=subprocess.run([str(exe),'-FT',name],cwd=p,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=flag,timeout=45)
        if r.returncode or not target.is_file() or not 0<target.stat().st_size<=(MAX_RAW if decode else MAX_ENC):raise ValueError('GUST_CODEC_'+('DECODE' if decode else 'ENCODE'))
        result=target.read_bytes()
        if not decode:header(result)
        return result
def decode(exe,blob):return run(exe,blob,True)
def encode(exe,xml):
    blob=run(exe,xml,False)
    if decode(exe,blob)!=xml:raise ValueError('GUST_CODEC_ROUNDTRIP')
    return blob
