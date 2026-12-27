"""The FT native bridge uses exact visible UTF-8 strings, not game assets."""
import struct,re,os,time
import resources,transaction as tx
PIN='23a6885e751af099737c6d9b3d981d715a354a93c17f236e541f38bd717d72b4'
MAP='live-map-v2.bin';REQUESTS='requests-live-v2.bin'
ENTITY=re.compile(r'&(?:#x[0-9A-Fa-f]+|#[0-9]+|amp|lt|gt|apos|quot);')
def decode(raw):
    # XML numeric entities including ESC must not use HTML5 normalization,
    # which silently discards the game's C0 escape controls.
    def convert(m):
        x=m.group()[1:-1]
        if x.startswith('#x'):return chr(int(x[2:],16))
        if x.startswith('#'):return chr(int(x[1:]))
        return {'amp':'&','lt':'<','gt':'>','apos':"'",'quot':'"'}[x]
    return ENTITY.sub(convert,raw.decode('utf8')).encode('utf8')
def map_bytes(rows,lookup,ascii_mode=False):
    # Only translated full rows; exact original text remains if incomplete.
    items={};ambiguous=set();ready=0;resolved=0;counts={}
    for i,r in enumerate(rows,1):
        if resources.protected(r):continue
        src=decode(r.raw)
        if not src or len(src)>16384 or b'\0' in src or not list(resources.source_fragments(r)):continue
        v,state=resources.translate_row(r,lookup,ascii_mode)
        counts[state]=counts.get(state,0)+1
        if state in ('translated','resolved'):resolved+=1
        dst=decode(v) if state=='translated' else b''
        if len(dst)>16384 or dst==src or b'\0' in dst:dst=b''
        if dst:ready+=1
        for s,d in ((src,dst),(src.replace(b'\r\n',b'\n'),dst.replace(b'\r\n',b'\n')),(src.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n'),dst.replace(b'\r\n',b'\n').replace(b'\n',b'\r\n'))):
            if not s or len(s)>16384 or len(d)>16384:continue
            old=items.get(s)
            if old and old[1] and d and old[1]!=d:ambiguous.add(s)
            if old is None or (not old[1] and d):items[s]=(i,d)
    for s in ambiguous:items.pop(s,None)
    buf=bytearray(b'IAGU2\0\0\0'+struct.pack('<I',len(items)))
    for s,(i,d) in items.items():buf.extend(struct.pack('<III',i,len(s),len(d)));buf.extend(s);buf.extend(d)
    if len(buf)>32<<20 or len(items)>50000:raise ValueError('GUST_LIVE_MAP_LIMIT')
    return bytes(buf),dict(translated=ready,resolved=resolved,mapped=len(items),**{k+'_rows':v for k,v in counts.items()})
def read_requests(side,offset):
    p=side/REQUESTS
    if not tx.regular(p):return offset,[]
    with p.open('rb') as f:
        f.seek(0,os.SEEK_END);n=f.tell()
        if n>1<<20:return offset,[]
        if n<offset:offset=0
        n-= (n-offset)%4
        f.seek(offset);b=f.read(n-offset)
    b=b[:len(b)//4*4]
    return offset+len(b),[i[0] for i in struct.iter_unpack('<I',b)]

STARTUP_SECONDS=15
def startup_preparation(clock=time.monotonic,sleep=time.sleep,notice=None):
    """A deterministic, bounded 15 s head start. Shift/original skips this."""
    start=clock()
    until=start+STARTUP_SECONDS
    while True:
        remaining=until-clock()
        if remaining<=0:break
        if notice:notice(remaining)
        sleep(min(.25,remaining))
    return clock()-start
