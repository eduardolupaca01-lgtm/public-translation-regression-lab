"""Synthetic regression fixtures only. No game content or executable included."""
import os,struct,tempfile,unittest
from pathlib import Path
from anim_codec import encrypt,decrypt
from scenario import Scenario
import transaction as tx
def fixture(op):
    table=[b'asset_001.gax',b'This is a neutral test.',b'Please proceed.',b'Continue now',b'voice_001',b'',b'']
    code=b''.join(bytes([op])+struct.pack('<I',i) for i in (1,2)) + b'\x48'+struct.pack('<I',3)+b'\0'+b'\x43'+struct.pack('<I',4)
    a=8+len(code);labels=b'opening\0'+struct.pack('<I',8)+b'\0';z=a+len(labels)
    raw=struct.pack('<II',a,z)+code+labels+b'\0'.join(table)
    return encrypt(raw,bytes(range(16)))
def selftest():
    for op in (0xD5,0xDF):
        orig=fixture(op);s=Scenario(orig)
        assert s.rebuild(lambda _:None)[0]==orig
        assert len(s.entries)==3 and s.entries[-1].kind=='choice_candidate'
        patched,stats=s.rebuild(lambda t:'Prueba de traducción con más letras.')
        p=Scenario(patched)
        assert p.raw[:p.z]==s.raw[:s.z] and len(p.strings)==len(s.strings)
        assert p.strings[0]==s.strings[0] and p.strings[4:]==s.strings[4:]
        assert p.strings[1]==b'Prueba de traduccion con mas letras.' and stats['choice_candidate']==1
        assert decrypt(encrypt(s.raw,s.key))==s.raw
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
    selftest();print('ANIM27_SYNTHETIC_FORMAT_TRANSACTION_GRAPHICS_OK')
