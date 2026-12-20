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
