"""Bounded Flash parsing and read-only inventory for Servidor RA02.

The Windows container, SWF compression and AVM family are separate facts.
No ActionScript or executable code is rewritten by this reader.
"""
from __future__ import annotations
import hashlib,lzma,re,struct,zlib
from pathlib import Path

MAX_INPUT=768*1024*1024
MAX_SWF=512*1024*1024
MAX_TAGS=2000000

def fail(code):raise ValueError('FLASH_'+code)

def container_payload(raw:bytes):
    if len(raw)>MAX_INPUT:fail('INPUT_LIMIT')
    if raw[:2]!=b'MZ':return raw,'SWF'
    if len(raw)<72:fail('PROJECTOR_PE')
    off=struct.unpack_from('<I',raw,60)[0]
    if not 64<=off<=min(len(raw)-24,1024*1024) or raw[off:off+4]!=b'PE\0\0':fail('PROJECTOR_PE')
    if raw[-8:-4]==b'\x56\x34\x12\xfa':
        size=struct.unpack_from('<I',raw,len(raw)-4)[0]
        if not 12<=size<=MAX_INPUT or size>len(raw)-off-32:fail('PROJECTOR_LENGTH')
        return raw[-8-size:-8],'projector'
    # Only accept a single validated SWF starting at the PE overlay boundary.
    # An arbitrary byte-pattern in native code is never treated as a movie.
    sections=struct.unpack_from('<H',raw,off+6)[0]
    optional=struct.unpack_from('<H',raw,off+20)[0]
    table=off+24+optional
    if not 1<=sections<=96 or table+40*sections>len(raw):fail('PROJECTOR_PE')
    end=table+40*sections
    for i in range(sections):
        size,start=struct.unpack_from('<II',raw,table+40*i+16)
        if size and (start<end and start<table+40*sections or start+size>len(raw)):fail('PROJECTOR_PE')
        end=max(end,start+size)
    for padding in range(17):
        at=end+padding
        if at+12>len(raw):break
        if padding and raw[at-1]!=0:break
        if raw[at:at+3] in (b'FWS',b'CWS',b'ZWS'):
            decode_payload(raw[at:])
            return raw[at:],'projector-overlay'
    fail('PROJECTOR_UNRECOGNIZED')

def decode_payload(raw:bytes)->bytes:
    if len(raw)<12:fail('HEADER_TRUNCATED')
    sig=raw[:3];size=struct.unpack_from('<I',raw,4)[0]
    if not 12<=size<=MAX_SWF or not 1<=raw[3]<=255:fail('HEADER_INVALID')
    if sig==b'CWS':
        if raw[3]<6:fail('COMPRESSION_VERSION')
        d=zlib.decompressobj()
        try:body=d.decompress(raw[8:],size-8+1)
        except zlib.error:fail('COMPRESSION_INVALID')
        if len(body)!=size-8 or not d.eof or d.unused_data or d.unconsumed_tail:fail('COMPRESSION_LENGTH')
        raw=b'FWS'+raw[3:8]+body
    elif sig==b'ZWS':
        if raw[3]<13:fail('COMPRESSION_VERSION')
        if len(raw)<18:fail('LZMA_TRUNCATED')
        length=struct.unpack_from('<I',raw,8)[0]
        # Adobe ZWS CompressedLength excludes the five LZMA property bytes.
        if length!=len(raw)-17:fail('LZMA_LENGTH')
        props=raw[12];dictionary=struct.unpack_from('<I',raw,13)[0]
        if props>=225 or not 4096<=dictionary<=64*1024*1024:fail('LZMA_PROPERTIES')
        lc=props%9;remaining=props//9;lp=remaining%5;pb=remaining//5
        if lc+lp>4:fail('LZMA_PROPERTIES')
        try:
            d=lzma.LZMADecompressor(format=lzma.FORMAT_RAW,filters=[{'id':lzma.FILTER_LZMA1,'dict_size':dictionary,'lc':lc,'lp':lp,'pb':pb}])
            body=d.decompress(raw[17:],max_length=size-8+1)
        except lzma.LZMAError:fail('LZMA_INVALID')
        # An end marker is optional in SWF; exact declared output is mandatory.
        if len(body)!=size-8 or d.eof and d.unused_data:fail('LZMA_LENGTH')
        raw=b'FWS'+raw[3:8]+body
    elif sig!=b'FWS':fail('FORMAT_UNRECOGNIZED')
    if len(raw)!=size:fail('LENGTH_MISMATCH')
    return raw

def swf_bytes(raw:bytes)->bytes:
    return decode_payload(container_payload(raw)[0])

def rect(raw:bytes,start=8):
    bit=start*8
    def take(n,signed=False):
        nonlocal bit
        if n<1 or bit+n>len(raw)*8:fail('RECT_TRUNCATED')
        val=0
        for _ in range(n):val=(val<<1)|((raw[bit//8]>>(7-bit%8))&1);bit+=1
        if signed and val&(1<<(n-1)):val-=1<<n
        return val
    n=take(5)
    if not 1<=n<=31:fail('RECT_INVALID')
    a,b,c,d=[take(n,True) for _ in range(4)]
    return (b-a)/20,(d-c)/20,(bit+7)//8

def tags(raw:bytes,start:int,depth=0):
    if depth>32:fail('DEPTH_LIMIT')
    pos=start;count=0
    while pos+2<=len(raw):
        h=struct.unpack_from('<H',raw,pos)[0];pos+=2
        code=h>>6;size=h&63
        if size==63:
            if pos+4>len(raw):fail('TAG_TRUNCATED')
            size=struct.unpack_from('<I',raw,pos)[0];pos+=4
        if pos+size>len(raw):fail('TAG_TRUNCATED')
        payload=raw[pos:pos+size];pos+=size;count+=1
        if count>MAX_TAGS:fail('TAG_LIMIT')
        yield code,payload
        if code==0:
            if size or pos!=len(raw):fail('TRAILING_BYTES')
            return
    fail('END_TAG_MISSING')

def natural(text:str,mode='auto')->str|None:
    if not isinstance(text,str) or not 2<=len(text)<=4800 or not text.strip():return None
    if any(ord(x)<32 and x not in '\r\n\t' for x in text):return None
    if re.search(r'(?:https?://|[A-Za-z]:[\\/]|[A-Za-z0-9_/.-]+\.(?:swf|png|jpg|xml|json|dll|exe)\b)',text,re.I):return None
    if re.fullmatch(r'[\d\s%+\-.,:/()]+',text):return None
    if re.search(r'[\u3040-\u30ff\u4e00-\u9fff]',text):return 'ja' if mode in ('ja','auto') else None
    if mode=='ja':return None
    words=re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?",text)
    if not words or any(len(x)>40 for x in words):return None
    if mode=='en':return 'en'
    if re.search(r'[_{}=\\]|::|\w[<>]\w',text):return None
    if len(words)>=2 and (' ' in text or '\n' in text):return 'en'
    if words[0].lower() in {'yes','no','back','next','start','continue','load','save','exit','settings','options','cancel','okay','ok','help','skip','happy','right','like','inventory','attack','defend','play','new','credits','return','quit','gallery'}:return 'en'
    return None

def abc_strings(raw:bytes):
    pos=4
    def uint():
        nonlocal pos
        v=0
        for i in range(5):
            if pos>=len(raw):fail('ABC_TRUNCATED')
            b=raw[pos];pos+=1
            if i==4 and b>15:fail('ABC_INTEGER')
            v|=(b&127)<<(7*i)
            if b<128:return v
        fail('ABC_INTEGER')
    if len(raw)<4:fail('ABC_TRUNCATED')
    for _ in range(2):
        count=uint()
        if count>1000000:fail('ABC_LIMIT')
        for _ in range(max(0,count-1)):uint()
    count=uint()
    if count>1000000:fail('ABC_LIMIT')
    pos+=max(0,count-1)*8
    if pos>len(raw):fail('ABC_TRUNCATED')
    count=uint()
    if count>1000000:fail('ABC_LIMIT')
    for _ in range(max(0,count-1)):
        n=uint()
        if pos+n>len(raw):fail('ABC_TRUNCATED')
        b=raw[pos:pos+n];pos+=n
        if n>19200:continue
        try:s=b.decode('utf8','strict')
        except UnicodeError:continue
        if natural(s):yield s

def _cstring(data,pos):
    try:end=data.index(0,pos)
    except ValueError:fail('ACTION_STRING_TRUNCATED')
    return data[pos:end].decode('utf8','strict'),end+1

def avm1_strings(raw,depth=0):
    """Read only encoded push/constant-pool operands, never change bytecode."""
    if depth>24:return
    pos=0;count=0
    while pos<len(raw) and count<200000:
        op=raw[pos];pos+=1;count+=1
        if op==0:return
        size=0
        if op>=0x80:
            if pos+2>len(raw):fail('ACTION_TRUNCATED')
            size=struct.unpack_from('<H',raw,pos)[0];pos+=2
        if pos+size>len(raw):fail('ACTION_TRUNCATED')
        data=raw[pos:pos+size];pos+=size
        if op==0x88:
            if len(data)<2:continue
            n=struct.unpack_from('<H',data)[0];at=2
            for _ in range(n):
                s,at=_cstring(data,at)
                if natural(s):yield s
        elif op==0x96:
            at=0
            while at<len(data):
                typ=data[at];at+=1
                if typ==0:
                    s,at=_cstring(data,at)
                    if natural(s):yield s
                elif typ in (1,7):at+=4
                elif typ==6:at+=8
                elif typ in (4,5,8):at+=1
                elif typ==9:at+=2
                elif typ not in (2,3):break
        elif op in (0x9b,0x8e):
            _,at=_cstring(data,0)
            if at+2>len(data):continue
            n=struct.unpack_from('<H',data,at)[0];at+=2
            if op==0x8e:at+=3
            for _ in range(n):
                if op==0x8e:at+=1
                _,at=_cstring(data,at)
            if at+2>len(data):continue
            n=struct.unpack_from('<H',data,at)[0];at+=2
            if at+n<=len(data):yield from avm1_strings(data[at:at+n],depth+1)
        elif op==0x94 and len(data)>=2:
            n=struct.unpack_from('<H',data)[0]
            if n<=len(data)-2:yield from avm1_strings(data[2:2+n],depth+1)

def edit_text(payload):
    if len(payload)<6:return
    _,_,p=rect(payload,2)
    if p+2>len(payload):return
    flags=struct.unpack_from('>H',payload,p)[0];p+=2
    if not flags&0x8000 or not flags&0x0800 or flags&0x1000:return
    if flags&0x0100:p+=2
    if flags&0x0080:_,p=_cstring(payload,p)
    if flags&0x0100:p+=2
    if flags&0x0400:p+=4
    if flags&0x0200:p+=2
    if flags&0x0020:p+=9
    variable,p=_cstring(payload,p)
    if variable:return # do not alter or inventory bound inputs
    text,_=_cstring(payload,p)
    if natural(text):yield text

def inspect(raw:bytes,*,inventory=True)->dict:
    payload,kind=container_payload(raw)
    signature=payload[:3].decode('ascii','replace');data=decode_payload(payload)
    w,h,pos=rect(data)
    if not 1<=w<=8192 or not 1<=h<=8192 or pos+4>len(data):fail('STAGE_INVALID')
    fps=struct.unpack_from('<H',data,pos)[0]/256
    if not 1<=fps<=240:fail('FRAME_RATE_INVALID')
    result={'version':data[3],'signature':signature,'container':kind,'width':w,'height':h,'fps':fps,'backend':'AVM1','texts':[],'tags':0,'partial':True,'warnings':{}}
    seen=set();abc=False;attr=None;todo=[(data,pos+4,0)];budget=0
    def warn(code):result['warnings'][code]=result['warnings'].get(code,0)+1
    while todo:
        buf,start,depth=todo.pop()
        if depth>32:fail('DEPTH_LIMIT')
        for code,p in tags(buf,start,depth):
            result['tags']+=1
            if result['tags']>MAX_TAGS:fail('TAG_LIMIT')
            if code==69 and depth==0:
                if len(p)!=4:fail('ATTRIBUTES_INVALID')
                bits=struct.unpack('<I',p)[0]
                if attr is not None and attr!=(bits&8):fail('ATTRIBUTES_CONFLICT')
                attr=bits&8
            if code in (72,82):abc=True
            if inventory and len(seen)<12000 and budget<8*1024*1024:
                try:
                    strings=()
                    if code in (72,82):
                        body=p[p.index(0,4)+1:] if code==82 else p
                        strings=abc_strings(body)
                    elif code in (12,59):strings=avm1_strings(p[2:] if code==59 else p)
                    elif code==37:strings=edit_text(p)
                    for s in strings:
                        if s not in seen and len(seen)<12000 and budget+len(s)<=8*1024*1024:
                            seen.add(s);result['texts'].append(s);budget+=len(s)
                except (ValueError,UnicodeError,struct.error,IndexError):warn('TEXT_INVENTORY_PARTIAL')
            if code==39:
                if len(p)<6:fail('SPRITE_TRUNCATED')
                todo.append((p,4,depth+1))
            if code in (11,33):warn('STATIC_TEXT_NOT_PREPARED')
    if abc and not attr:fail('AS3_ATTRIBUTES_MISSING')
    result['backend']='AVM2' if attr else 'AVM1'
    return result
