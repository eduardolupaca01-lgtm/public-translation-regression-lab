"""Synthetic regression fixtures only. No game content or executable included."""
import os,struct,tempfile,unittest
from pathlib import Path
from anim_codec import encrypt,decrypt
from scenario import Scenario
import transaction as tx
def fixture(op):
    from scenario import PROFILES
    _,v,n,c=PROFILES[op]
    table=[b'asset_001.gax',b'This is a neutral test.',b'Please proceed.',b'Continue now',b'voice_001',b'Speaker', '「A neutral sentence.」'.encode('cp932'), '『Another test.』'.encode('cp932'), b'Yes', b'No']+[f'fixture_asset_{i:03d}'.encode() for i in range(42)]+[b'',b'']
    code=bytes([op])+struct.pack('<II',1,0)+bytes([v])+struct.pack('<IIII',4,5,6,1)+bytes([n])+struct.pack('<III',5,7,2)+bytes([op])+struct.pack('<II',2,3)+bytes([c,2])+struct.pack('<IIII',0,8,1,9)+bytes([c+1])
    a=8+len(code);labels=b'opening\0'+struct.pack('<I',8)+b'\0';z=a+len(labels)
    raw=struct.pack('<II',a,z)+code+labels+b'\0'.join(table)
    return encrypt(raw,bytes(range(16)))
def selftest():
    for op in (0xD5,0xDF):
        orig=fixture(op);s=Scenario(orig)
        assert s.rebuild(lambda _:None)[0]==orig
        assert s.message_count==4 and s.choice_groups==1 and len(s.entries)==6
        assert {e.kind for e in s.entries}=={'dialogue','voiced','named','choice'}
        patched,stats=s.rebuild(lambda t:'Prueba de traducción con más letras.')
        p=Scenario(patched)
        assert p.raw[:p.z]==s.raw[:s.z] and len(p.strings)==len(s.strings)
        assert p.strings[0]==s.strings[0] and p.strings[4:6]==s.strings[4:6] and p.strings[10:]==s.strings[10:]
        assert p.strings[1]==b'Prueba de traduccion con mas letras.' and stats['choice']==2
        assert p.decoded[6]=='「Prueba de traduccion con mas letras.」' and p.decoded[7]=='『Prueba de traduccion con mas letras.』'
        assert decrypt(encrypt(s.raw,s.key))==s.raw
        from native import verify_table,discover,anchors,padded_table
        import threading
        padded,reserved=padded_table(s,s.strings,True)
        assert 8 in reserved and 6 not in reserved and padded[4]==s.strings[4]
        # Model a native heap with separately allocated strings and one
        # pointer array. Wrong indexes/partial matches must be rejected.
        class Fake:
            def __init__(self):
                self.regions={0x20000:bytearray(4*(len(padded)-1))}
                for i,b in enumerate(padded[:-1]):
                    at=0x30000+i*0x400
                    self.regions[at]=bytearray(b+b'\0');struct.pack_into('<I',self.regions[0x20000],4*i,at)
            def read(self,a,n):
                for p,b in self.regions.items():
                    if p<=a and a+n<=p+len(b):return bytes(b[a-p:a-p+n])
                return b''
            def chunks(self,stop):
                for p,b in self.regions.items():yield p,bytes(b)
        mem=Fake();ids=anchors(padded)
        assert verify_table(mem,0x20000,padded,ids)
        assert not verify_table(mem,0x20004,padded,ids)
        assert discover(mem,padded,threading.Event(),known=0x20000)[0]==0x20000
    if os.name=='nt':
        from anim_worker import OwnedJob
        import subprocess
        j=OwnedJob()
        try:
            p=j.spawn([os.environ.get('COMSPEC',r'C:\Windows\System32\cmd.exe'),'/c','exit /b 0'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            assert p.wait(timeout=5)==0
            p=j.spawn([os.environ.get('COMSPEC',r'C:\Windows\System32\cmd.exe'),'/c','ping -n 30 127.0.0.1 >nul'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        finally:j.close()
        assert p.wait(timeout=5) is not None
    from graphics import image,encode
    from PIL import Image
    import io
    f=io.BytesIO();Image.new('RGBA',(32,48),(25,40,50,255)).save(f,format='PNG')
    b=encrypt(f.getvalue(),bytes(range(16)));im=image(b,True)
    assert image(encode(im,b,True),True).size==(32,48)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);side=root/'side';side.mkdir();(root/'cg').mkdir()
        (root/'test_sce.dat').write_bytes(b'original');(root/'cg'/'button.gax').write_bytes(b'icon')
        rows=[tx.row(side,'test_sce.dat',b'original',b'changed'),tx.row(side,'cg/button.gax',b'icon',b'text')]
        tx.apply(root,side,'test_sce.dat',rows);assert (root/'test_sce.dat').read_bytes()==b'changed'
        assert tx.restore(root,side,'test_sce.dat') and (root/'cg'/'button.gax').read_bytes()==b'icon'
        tx.apply(root,side,'test_sce.dat',rows);(root/'test_sce.dat').write_bytes(b'external')
        try:tx.restore(root,side,'test_sce.dat')
        except ValueError:pass
        else:raise AssertionError('external change overwritten')
        assert (root/'test_sce.dat').read_bytes()==b'external'
    return 0
if __name__=='__main__':
    selftest();print('ANIM27_V02_VOICE_CHOICE_QUOTES_NATIVE_TABLE_JOB_TRANSACTION_OK')
