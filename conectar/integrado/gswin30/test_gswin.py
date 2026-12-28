"""Neutral fixture: no commercial game resources or dialogue included."""
import struct
import catalog as c
def literals(x):return b''.join(bytes([(1<<len(x[i:i+8]))-1])+x[i:i+8] for i in range(0,len(x),8))
def pack(x):return c.xor(literals(x))
def instr(op,refs):
 b=bytearray(24)
 for t,j in refs:b.extend(struct.pack('<III',0x1ff00,t,j))
 b.extend(b'\xf0\xff\0\0')
 struct.pack_into('<HH',b,0,op,len(b));return bytes(b)
def script():
 strings=[b'Look at the sky!',b'First choice',b'voice_001',b'exit',b'Another sentence.']
 ins=[instr(0x1a8,[(1,0),(16,0)]),instr(0x1ce,[(16,1)]),instr(0x1a9,[(1,0),(16,4),(16,2)]),instr(0x1c9,[(16,3)])]
 def table(x):
  d=b'';a=b''
  for s in x:a+=struct.pack('<II',len(d),len(s));d+=s
  return a,d
 a,i=table(ins);b,s=table([x+b'\0' for x in strings]);z=a+b+i+s
 h=bytearray(456);h[:6]=b'Scw5.x';p=pack(z)
 struct.pack_into('<HH10I',h,16,0,0x500,0xffffffff,len(z),len(p),1,len(ins),len(strings),0,len(i),len(s),0)
 return bytes(h)+p
def archive(s):
 h=bytearray(2048);h[:9]=b'DataPack5';ix=bytearray(104);ix[:4]=b'Main';struct.pack_into('<II',ix,64,0,len(s));p=pack(ix)
 struct.pack_into('<HH5I',h,0x30,1,5,len(p),1,1,2048,2048+len(s))
 return bytes(h)+s+p
s=script();rows,n=c.typed(s);assert n==5 and set(rows)=={('Look at the sky!',0x1a8),('First choice',0x1ce),('Another sentence.',0x1a9)}
v=archive(s);rows,ar,sc,skip=c.inventory(v);assert rows[0]=='First choice' and ar==1 and sc==1 and skip==0
assert not c.candidate('voice_001') and not c.candidate('exit')
assert c.glyph_text('¿Qué día? ¡Sí, señor!')=='Que dia? Si, senor!'
for b in (v[:-1],b'bad',v[:0x30]+b'\xff'*20+v[0x44:]):
 try:c.inventory(b)
 except (ValueError,UnicodeError,struct.error):pass
 else:raise AssertionError('bad file accepted')
print('GSWIN_DATAPACK5_SCW5_DIALOGUE_VOICE_CHOICE_CONTROL_GLYPH_OK')
