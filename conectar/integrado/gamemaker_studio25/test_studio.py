"""Synthetic data only: malformed inputs, exact string references, glyphs, cache and native map."""
import struct,tempfile,hashlib
from pathlib import Path
import catalog as c
import runtime as r
def u(n):return struct.pack('<I',n)
def fixture(font_header=56):
 b=bytearray(b'FORM'+u(0));
 def chunk(tag,payload):b.extend(tag+u(len(payload))+payload)
 chunk(b'GEN8',b'\x00\x11'+b'\x00'*14);chunk(b'CODE',u(1));
 strings=[b'New Game',b'Save',b'obj_hidden',b'A generic tutorial.'];start=len(b)+8;pos=start+4+4*len(strings);rows=[];contents=b''
 for s in strings:rows.append(pos+len(contents));contents+=u(len(s))+s+b'\0'
 chunk(b'STRG',u(len(strings))+b''.join(map(u,rows))+contents)
 start=len(b)+8;font=start+8;glyph=font+font_header+4+2*4
 chunk(b'FONT',u(1)+u(font)+b'\0'*font_header+u(2)+u(glyph)+u(glyph+16)+struct.pack('<H',65)+b'\0'*14+struct.pack('<H',66)+b'\0'*14)
 b[4:8]=u(len(b)-8);return bytes(b)
def main():
 b=fixture();original=hashlib.sha256(b).digest();rows,codes,fonts,code=c.inventory(b)
 assert rows==['New Game','Save','obj_hidden','A generic tutorial.'] and codes=={65,66} and fonts==1 and code==1
 assert c.inventory(fixture(52))==(rows,codes,fonts,code)
 for z in (b[:-1],b'BAD!'+b[4:],b[:4]+u(0)+b[8:]):
  try:c.inventory(z);raise AssertionError('bad accepted')
  except ValueError:pass
 assert c.candidate('New Game') and c.candidate('Save') and not c.candidate('obj_hidden') and c.candidate('A generic tutorial.')
 chars=set(range(32,127));assert c.glyph_text('¿Qué día? ¡Mañana!',chars)=='Que dia? Manana!'
 with tempfile.TemporaryDirectory() as tmp:
  p=Path(tmp);q=r.opus.Work(p,p/'unused.exe');lm=r.LiveMap(q,chars,rows[:2],p/'map.bin');assert lm.refresh()==2
  data=(p/'map.bin').read_bytes();assert data[:8]==b'IAGMS3\0\0' and b'Nueva partida' in data and b'Guardar' in data
  lm.add('Exit');assert lm.refresh()==3 and b'Salir' in (p/'map.bin').read_bytes()
  assert hashlib.sha256(b).digest()==original
 assert c.edge_family(['gml_Script_edgevn_create_text','gml_Script_edgevn_draw_text'])
 assert not c.edge_family(['gml_Script_edgevn_create_text'])
 assert c.edge_dialogue('This is a generic sentence.') and not c.edge_dialogue('audio/test.ogg')
 with tempfile.TemporaryDirectory() as tmp:
  p=Path(tmp);q=r.opus.Work(p,p/'unused.exe')
  text='This is a generic sentence.'
  lm=r.LiveMap(q,chars,[text,'Save','voice_file.ogg'],p/'map.bin',edge=True)
  lm.refresh();assert lm.early==[text] and text.encode() in (p/'map.bin').read_bytes()
 print('GMS_CATALOG_GLYPHS_MAP_LIVE_REQUEST_AND_ORIGINALS_OK')
if __name__=='__main__':main()

