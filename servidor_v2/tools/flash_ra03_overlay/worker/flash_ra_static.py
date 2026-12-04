"""Flash-only static glyph decoding and private playback-copy renderer.
Originals, bytecode, inputs and AVM2 class identity are never modified.
Only bounded single-style, single-line AVM1 labels with Unicode fonts qualify.
"""
import struct,zlib,lzma
from flash_ra_format import container_payload,decode_payload,natural,MAX_SWF

LIMIT=64*1024*1024
MAX_LABELS=12000

class Bits:
    def __init__(self,b,pos=0):self.b=b;self.bit=pos*8
    def read(self,n,signed=False):
        if not 0<=n<=32 or self.bit+n>len(self.b)*8:raise ValueError("bits")
        v=0
        for _ in range(n):
            v=(v<<1)|((self.b[self.bit//8]>>(7-self.bit%8))&1);self.bit+=1
        if signed and n and v&(1<<(n-1)):v-=1<<n
        return v
    def end(self):return (self.bit+7)//8

def u16(b,p):return struct.unpack_from('<H',b,p)[0]
def u32(b,p):return struct.unpack_from('<I',b,p)[0]

def movie_header(payload):
    """Only decompress the RECT/FPS prefix; never inflate a whole large movie."""
    if len(payload)<12 or not 12<=u32(payload,4)<=MAX_SWF:raise ValueError("header")
    sig=payload[:3]
    if sig==b'FWS':body=payload[8:40]
    elif sig==b'CWS':body=zlib.decompressobj().decompress(payload[8:65536],32)
    elif sig==b'ZWS':
        if len(payload)<18:raise ValueError("lzma header")
        prop=payload[12];d=u32(payload,13);lc=prop%9;lp=(prop//9)%5;pb=prop//45
        if prop>=225 or lc+lp>4 or not 4096<=d<=64*1024*1024:raise ValueError("lzma properties")
        body=lzma.LZMADecompressor(format=lzma.FORMAT_RAW,filters=[{'id':lzma.FILTER_LZMA1,'dict_size':d,'lc':lc,'lp':lp,'pb':pb}]).decompress(payload[17:65536],max_length=32)
    else:raise ValueError("signature")
    return b'FWS'+payload[3:8]+body

def rectangle(b,p):
    r=Bits(b,p);n=r.read(5)
    if n<1:raise ValueError("rect")
    return tuple(r.read(n,True) for _ in range(4)),r.end()

def matrix(b,p):
    r=Bits(b,p)
    if r.read(1):
        n=r.read(5)
        if (r.read(n,True),r.read(n,True))!=(65536,65536):raise ValueError("scale")
    if r.read(1):
        n=r.read(5)
        if (r.read(n,True),r.read(n,True))!=(0,0):raise ValueError("rotation")
    n=r.read(5);r.read(n,True);r.read(n,True)
    return r.end()

def records(b,p):
    while p+2<=len(b):
        start=p;h=u16(b,p);p+=2;code=h>>6;n=h&63
        if n==63:n=u32(b,p);p+=4
        if p+n>len(b):raise ValueError("tag")
        end=p+n;yield code,start,end,memoryview(b)[p:end];p=end
        if code==0:
            if n or p!=len(b):raise ValueError("end")
            return
    raise ValueError("end")

def font(b,version):
    fid=u16(b,0);flags=b[2];p=5+b[4]
    n=u16(b,p);p+=2
    if not 0<n<=65535:return fid,()
    ow=4 if flags&8 else 2;cw=2 if flags&4 else 1
    off=p+int.from_bytes(b[p+n*ow:p+(n+1)*ow],'little')
    if off<p+(n+1)*ow or off+n*cw>len(b):raise ValueError("font")
    if version<6:return fid,()
    return fid,tuple(int.from_bytes(b[i:i+cw],'little') for i in range(off,off+n*cw,cw))

def label(code,b,fonts):
    bounds,p=rectangle(b,2);rect_end=p;p=matrix(b,p)
    gb,ab=b[p:p+2];p+=2
    if not 1<=gb<=16 or not 1<=ab<=32:raise ValueError("glyph bits")
    fid=None;color=None;height=None;x=0;y=0;style=None;chars=[]
    while p<len(b):
        flags=b[p];p+=1
        if not flags:
            if p!=len(b):raise ValueError("record end")
            break
        if flags&0xf0!=0x80:raise ValueError("record flags")
        prev_x=x;prev_y=y
        if flags&8:fid=u16(b,p);p+=2
        if flags&4:
            n=4 if code==33 else 3;color=bytes(b[p:p+n])+(b'\xff' if n==3 else b'');p+=n
        if flags&1:x=struct.unpack_from('<h',b,p)[0];p+=2
        if flags&2:y=struct.unpack_from('<h',b,p)[0];p+=2
        if flags&8:height=u16(b,p);p+=2
        cur=(fid,color,height)
        if style is not None and (style!=cur or x!=prev_x or y!=prev_y):raise ValueError("multiple styles/lines")
        style=cur
        if fid not in fonts or not color or len(color)!=4 or not height:raise ValueError("font missing")
        count=b[p];p+=1;r=Bits(b,p);codes=fonts[fid]
        for _ in range(count):
            ch=codes[r.read(gb)];x+=r.read(ab,True)
            if ch<32 or 0xd800<=ch<=0xdfff or ch==0xffff:raise ValueError("code")
            chars.append(chr(ch))
        p=r.end()
        if len(chars)>4800:raise ValueError("text size")
    else:raise ValueError("missing record end")
    source=''.join(chars)
    if not natural(source) or not style:raise ValueError("not natural")
    return source,bytes(b[:rect_end]),bounds,style

def inventory(raw):
    payload,_=container_payload(raw)
    if len(payload)<12 or u32(payload,4)>LIMIT:return None,{}
    movie=decode_payload(payload);version=movie[3]
    _,p=rectangle(movie,8);p+=4
    fonts={};labels={}
    for c,_,_,v in records(movie,p):
        if c==69 and u32(v,0)&8:return None,{}
        if c in (48,75):
            try:fid,codes=font(v,version);fonts[fid]=codes
            except (ValueError,IndexError,struct.error):continue
    for c,start,end,v in records(movie,p):
        if c in (11,33) and len(labels)<MAX_LABELS:
            try:labels[start]=label(c,v,fonts)
            except (ValueError,IndexError,struct.error):continue
    return movie,labels

def candidates(raw):
    _,labels=inventory(raw)
    return list(dict.fromkeys(v[0] for v in labels.values()))

def edit_payload(info,out):
    source,prefix,(x0,x1,y0,y1),(fid,color,height)=info
    if not isinstance(out,str) or not out.strip() or out==source or len(out)>255 or any(ord(c)<32 for c in out):return None
    w=x1-x0-80;h=y1-y0-80
    # Conservative one-line device-font fit. Retain original if too small.
    size=min(height,h,int(w/max(1,len(out))/.80))
    if size<160 or size<height*.60:return None
    flags=0x8000|0x0800|0x0400|0x0100|0x0020|0x0010
    return prefix+struct.pack('>H',flags)+struct.pack('<HH',fid,size)+color+bytes(9)+b'\0'+out.encode('utf-8')+b'\0'

def private_movie(raw,lookup):
    movie,labels=inventory(raw)
    payload,_=container_payload(raw)
    if not labels:return payload,0
    _,p=rectangle(movie,8);p+=4;out=bytearray(movie[:p]);count=0
    for code,start,end,_ in records(movie,p):
        replacement=None
        if start in labels:
            info=labels[start];replacement=edit_payload(info,lookup(info[0]))
        if replacement is None:out.extend(memoryview(movie)[start:end])
        else:
            n=len(replacement);out.extend(struct.pack('<H',(37<<6)|min(n,63)))
            if n>=63:out.extend(struct.pack('<I',n))
            out.extend(replacement);count+=1
    if not count:return payload,0
    struct.pack_into('<I',out,4,len(out))
    if out[3]>=6:return b'CWS'+bytes(out[3:8])+zlib.compress(memoryview(out)[8:],6),count
    return bytes(out),count
