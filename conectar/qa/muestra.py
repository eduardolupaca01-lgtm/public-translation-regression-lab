"""RAR4 sin compresión y cabecera PE inerte para probar el lector sin distribuir juegos."""
from pathlib import Path
import struct,zlib
def bloque(data):
    return struct.pack('<H',zlib.crc32(data)&65535)+data
name=b'RPG IA.exe'
b=bytearray(256);b[:2]=b'MZ';b[60]=80;b[80:86]=b'PE\x00\x00d\x86'
rar=b'Rar!\x1a\x07\x00'+bloque(struct.pack('<BHHHI',0x73,0,13,0,0))
rar+=bloque(struct.pack('<BHHIIBIIBBHI',0x74,0x8000,32+len(name),len(b),len(b),2,zlib.crc32(b),0,20,0x30,len(name),32)+name)+b
rar+=bloque(struct.pack('<BHH',0x7b,0,7))
dest=Path('app/src/androidTest/assets/prueba.rar')
dest.parent.mkdir(parents=True,exist_ok=True)
dest.write_bytes(rar)
# El mismo PE inerte cruza el límite entre dos volúmenes RAR 4.
for n,chunk in enumerate((b[:114],b[114:]),1):
    main=0x0111 if n==1 else 0x0011
    flags=0x8002 if n==1 else 0x8001
    crc=zlib.crc32(chunk if n==1 else b)
    data=rar[:7]+bloque(struct.pack('<BHHHI',0x73,main,13,0,0))
    data+=bloque(struct.pack('<BHHIIBIIBBHI',0x74,flags,32+len(name),len(chunk),len(b),2,crc,0,20,0x30,len(name),32)+name)+chunk
    data+=bloque(struct.pack('<BHH',0x7b,1 if n==1 else 0,7))
    dest.with_name('prueba.part%d.rar'%n).write_bytes(data)
