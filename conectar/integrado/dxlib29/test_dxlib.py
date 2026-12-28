import struct,tempfile
from pathlib import Path
import catalog as c
from runtime import LiveMap
def make_archive(text,packed=False):
 # Entirely synthetic neutral DXA v4 with a single text file.
 nm=b'test.txt\0';pad=(len(nm)+3)//4;names=struct.pack('<HH',pad,0)+nm.ljust(pad*4,b'\0')+nm.ljust(pad*4,b'\0')
 data=text
 if packed:
  # Literal-only compressed fixture, including escaped escape byte.
  esc=255;body=text.replace(b'\xff',b'\xff\xff');data=struct.pack('<II',len(text),len(body)+9)+bytes([esc])+body
 row=struct.pack('<II',0,0)+bytes(24)+struct.pack('<III',0,len(text),len(data) if packed else 0xffffffff)
 idx=names+row+struct.pack('<IIII',0xffffffff,0xffffffff,1,0)
 idx_at=28+len(data)
 header=struct.pack('<7I',0x00045844,len(idx),28,idx_at,len(names),len(names)+len(row),932)
 key=b'abcdefABCDEF'
 return c.xor_at(header+data+idx,key,0)
for packed in (False,True):
 fixture=make_archive(b'New game\r\nInventory',packed)
 a=c.Archive(fixture);assert a.read('test.txt')==b'New game\r\nInventory'
 for bad in (fixture[:25],fixture[:-20]):
  try:c.Archive(bad)
  except ValueError:pass
  else:raise AssertionError('DXA corrupt header accepted')
assert c.glyph_text('¿Qué día? ¡Sí! España')=='Que dia? Si! Espana'
assert c.candidate('New game') and c.candidate('Attack')
assert not c.candidate('348,22,3') and not c.candidate('image.png') and not c.candidate('// comment')
class Fake:
 def add(self,*a,**k):pass
 def lookup(self,x):return 'Inicio'
 def complete(self,s):return 'Día 15' if s=='Day 15' else 'Nueva partida'
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/'map.bin';m=LiveMap(Fake(),['New game','Day 15'],p)
 assert m.refresh()==2
 b=p.read_bytes();assert b[:8]==b'IADXL1\0\0' and struct.unpack_from('<I',b,8)[0]==2 and b'Dia 15' in b
 print('DXLIB_DXA_V4_PLAIN_PACKED_CORRUPT_CP932_MAP_OK')

# Verify real directory layout; deliberately reject the erroneous V0.1 root path.
with tempfile.TemporaryDirectory() as d:
 root=Path(d);(root/'data.dxa').write_bytes(fixture)
 try:c.archive_path(root)
 except ValueError as e:assert 'CARPETA_DATA' in str(e)
 else:raise AssertionError('root-level archive incorrectly accepted')
 (root/'data').mkdir();(root/'data'/'data.dxa').write_bytes(fixture)
 assert c.archive_path(root)==root/'data'/'data.dxa'
 assert c.Archive(c.archive_path(root).read_bytes()).read('test.txt')==b'New game\r\nInventory'
 print('DXLIB29_NESTED_ARCHIVE_LAYOUT_OK')
