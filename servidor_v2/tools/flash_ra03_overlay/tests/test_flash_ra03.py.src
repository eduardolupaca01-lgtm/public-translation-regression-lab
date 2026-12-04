"""Regression contracts for static labels, compressed transport and reserved queue."""
import struct,zlib,tempfile,threading,unittest,urllib.request
from pathlib import Path
from test_flash_ra import fixture,Neural
from test_flash_ra02 import projector,zws
from flash_ra_format import decode_payload,rect,edit_text
from flash_ra_static import candidates,private_movie,rectangle,records,movie_header
from flash_ra_runtime import Session,BridgeServer

def bitpack(values):
    s=''.join(format(v&((1<<n)-1),'0'+str(n)+'b') for v,n in values if n)
    s+='0'*((-len(s))%8)
    return int(s or '0',2).to_bytes(len(s)//8,'big')
def box(w,h):
    n=max(w,h).bit_length()+1
    return bitpack([(n,5),(0,n),(w,n),(0,n),(h,n)])
def tag(code,payload):
    n=len(payload)
    return struct.pack('<H',code<<6|min(n,63))+(struct.pack('<I',n) if n>=63 else b'')+payload
def static_fixture():
    original=fixture(False);_,_,at=rect(original);at+=4
    chars=' Begin';codes=sorted(set(map(ord,chars)));n=len(codes)
    # Minimal empty glyph shapes; the converted field uses a device font.
    font=struct.pack('<HBBB',2,4,0,4)+b'Sans'+struct.pack('<H',n)
    font+=b''.join(struct.pack('<H',(n+1)*2+2*i) for i in range(n+1))+b'\0\0'*n+b''.join(struct.pack('<H',c) for c in codes)
    source='Begin';g=bitpack([(x,bits) for ch in source for x,bits in ((codes.index(ord(ch)),3),(200,9))])
    label=struct.pack('<H',3)+box(2400,700)+b'\0'+bytes([3,9])+b'\x8c'+struct.pack('<H',2)+b'\xff\xff\xff'+struct.pack('<H',400)+bytes([len(source)])+g+b'\0'
    raw=bytearray(original[:at]+tag(48,font)+tag(11,label)+original[at:])
    struct.pack_into('<I',raw,4,len(raw))
    return bytes(raw)

class RA03Tests(unittest.TestCase):
    def test_static_glyphs_and_private_copy(self):
        raw=static_fixture()
        # "Begin" is not in the RA02 auto single-word allowlist; use "Start".
        self.assertEqual(candidates(raw),[])
        # Build a second valid label from the same fixture generator below.
        raw=static_fixture_start()
        self.assertEqual(candidates(raw),['Start'])
        transformed,count=private_movie(raw,lambda _: 'Inicio')
        self.assertEqual(count,1)
        f=decode_payload(transformed);_,p=rectangle(f,8)
        fields=[bytes(v) for c,_,_,v in records(f,p+4) if c==37]
        self.assertTrue(any(b'Inicio\0' in v for v in fields))
        self.assertEqual(private_movie(raw,lambda _: None),(raw,0))
        self.assertEqual(candidates(raw),['Start'])
        self.assertEqual(private_movie(raw,lambda _: 'X'*255),(raw,0))
    def test_original_compressed_payload_is_served(self):
        for raw in (fixture(False),zws(fixture(False))):
            if raw[:3]==b'FWS':raw=b'CWS'+raw[3:8]+zlib.compress(raw[8:])
            with tempfile.TemporaryDirectory() as directory:
                root=Path(directory);(root/'movie.exe').write_bytes(projector(raw))
                session=Session(root,{'original_sha256':'a'*64,'backend':'AVM2'},lambda _:Neural(),lambda *a:None)
                server=BridgeServer(session,root,'movie.exe',fixture(False),'b'*64)
                threading.Thread(target=server.serve_forever,daemon=True).start()
                try:
                    base=f'http://127.0.0.1:{server.server_port}/'+('b'*64)
                    with urllib.request.urlopen(base+'/game/movie.swf',timeout=5) as response:self.assertEqual(response.read(),raw)
                    self.assertEqual(rect(server.adapter)[:2],rect(movie_header(raw))[:2])
                finally:server.shutdown();server.server_close();session.close()
    def test_background_cannot_starve_live_fields(self):
        gate=threading.Event()
        def factory(_):
            gate.wait(5);return Neural()
        with tempfile.TemporaryDirectory() as directory:
            session=Session(Path(directory),{'original_sha256':'a'*64},factory,lambda *a:None)
            try:
                for i in range(512):self.assertTrue(session.submit('Open the door number '+str(i),'en'))
                self.assertFalse(session.submit('Background inventory overflow','en'))
                self.assertTrue(session.submit('Live menu text','en',True))
                self.assertEqual(session.queued[('en','Live menu text')][0],0)
                self.assertTrue(session.submit('Open the door number 0','en',True))
                self.assertEqual(session.queued[('en','Open the door number 0')][0],0)
            finally:gate.set();session.close()

def static_fixture_start():
    original=fixture(False);_,_,at=rect(original);at+=4
    source='Start';codes=sorted(set(map(ord,source)));n=len(codes)
    font=struct.pack('<HBBB',2,4,0,4)+b'Sans'+struct.pack('<H',n)
    font+=b''.join(struct.pack('<H',(n+1)*2+2*i) for i in range(n+1))+b'\0\0'*n+b''.join(struct.pack('<H',c) for c in codes)
    g=bitpack([(x,bits) for ch in source for x,bits in ((codes.index(ord(ch)),3),(200,9))])
    label=struct.pack('<H',3)+box(2400,700)+b'\0'+bytes([3,9])+b'\x8c'+struct.pack('<H',2)+b'\xff\xff\xff'+struct.pack('<H',400)+bytes([len(source)])+g+b'\0'
    raw=bytearray(original[:at]+tag(48,font)+tag(11,label)+original[at:])
    struct.pack_into('<I',raw,4,len(raw));return bytes(raw)
