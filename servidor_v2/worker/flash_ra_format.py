"""Read-only, bounded SWF inventory. Independent implementation for Servidor.
No ActionScript rewriting. Strings are candidates, never automatic code edits.
"""
from __future__ import annotations
import hashlib,re,struct,zlib
from pathlib import Path
MAX_INPUT=512*1024*1024
MAX_SWF=128*1024*1024
MAX_TAGS=200000

def fail(code):raise ValueError('FLASH_'+code)

def swf_bytes(raw:bytes)->bytes:
    if len(raw)>MAX_INPUT:fail('INPUT_LIMIT')
    if raw[:2]==b'MZ':
        if len(raw)<72 or raw[-8:-4]!=b'\x56\x34\x12\xfa':fail('PROJECTOR_UNRECOGNIZED')
        size=struct.unpack_from('<I',raw,len(raw)-4)[0]
        off=struct.unpack_from('<I',raw,60)[0]
        if not 64<=off<=min(len(raw)-24,1024*1024) or raw[off:off+4]!=b'PE\0\0':fail('PROJECTOR_PE')
        if not 12<=size<=MAX_SWF or size>len(raw)-off-32:fail('PROJECTOR_LENGTH')
        raw=raw[-8-size:-8]
    if len(raw)<12:fail('HEADER_TRUNCATED')
    sig=raw[:3];size=struct.unpack_from('<I',raw,4)[0]
    if not 12<=size<=MAX_SWF or not 1<=raw[3]<=50:fail('HEADER_INVALID')
    if sig==b'ZWS':fail('LZMA_PROFILE_PENDING')
    if sig==b'CWS':
        if raw[3]<6:fail('COMPRESSION_VERSION')
        d=zlib.decompressobj()
        try:body=d.decompress(raw[8:],size-8+1)
        except zlib.error:fail('COMPRESSION_INVALID')
        if len(body)!=size-8 or not d.eof or d.unused_data or d.unconsumed_tail:fail('COMPRESSION_LENGTH')
        raw=b'FWS'+raw[3:8]+body
    elif sig!=b'FWS':fail('FORMAT_UNRECOGNIZED')
    if len(raw)!=size:fail('LENGTH_MISMATCH')
    return raw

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
    # Avoid code identifiers; runtime TextFields and corpus strings share this conservative test.
    if re.search(r'[_{}=\\]|::|\w[<>]\w',text):return None
    if len(words)>=2 and (' ' in text or '\n' in text):return 'en'
    if words[0].lower() in {'yes','no','back','next','start','continue','load','save','exit','settings','options','cancel','okay','ok','help','skip','happy','right','like','inventory','attack','defend'}:return 'en'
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

def inspect(raw:bytes,*,inventory=True)->dict:
    signature=raw[:3].decode('ascii','replace');data=swf_bytes(raw)
    w,h,pos=rect(data)
    if not 1<=w<=8192 or not 1<=h<=8192 or pos+4>len(data):fail('STAGE_INVALID')
    fps=struct.unpack_from('<H',data,pos)[0]/256
    if not 1<=fps<=240:fail('FRAME_RATE_INVALID')
    result={'version':data[3],'signature':signature,'width':w,'height':h,'fps':fps,'backend':'AVM1','texts':[],'tags':0,'partial':False,'warnings':{}}
    seen=set();abc=False;attr=None;todo=[(data,pos+4,0)];budget=0
    while todo:
        buf,start,depth=todo.pop()
        if depth>32:fail('DEPTH_LIMIT')
        for code,payload in tags(buf,start,depth):
            result['tags']+=1
            if result['tags']>MAX_TAGS:fail('TAG_LIMIT')
            if code==69:
                if len(payload)!=4:fail('ATTRIBUTES_INVALID')
                bits=struct.unpack('<I',payload)[0]
                if attr is not None and attr!=(bits&8):fail('ATTRIBUTES_CONFLICT')
                attr=bits&8
            if code in (72,82):
                abc=True
                if inventory:
                    try:
                        body=payload
                        if code==82:
                            end=payload.index(0,4);body=payload[end+1:]
                        for s in abc_strings(body):
                            if s not in seen and len(seen)<4000 and budget+len(s)<=2*1024*1024:
                                seen.add(s);result['texts'].append(s);budget+=len(s)
                    except (ValueError,struct.error):result['warnings']['ABC_PARTIAL']=result['warnings'].get('ABC_PARTIAL',0)+1
            if code==39:
                if len(payload)<6:fail('SPRITE_TRUNCATED')
                todo.append((payload,4,depth+1))
            if code in (11,33,37):result['warnings']['OTHER_TEXT_NOT_PREPARED']=result['warnings'].get('OTHER_TEXT_NOT_PREPARED',0)+1
    if abc and not attr:fail('AS3_ATTRIBUTES_MISSING')
    result['backend']='AVM2' if attr else 'AVM1'
    result['partial']=True # Loaded assets and scripts can introduce additional text.
    return result
