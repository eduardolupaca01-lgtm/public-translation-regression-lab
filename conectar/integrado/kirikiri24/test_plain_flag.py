"""Neutral XP3 entries carrying the conventional high flag are opt-in, read-only."""
import struct,tempfile
from pathlib import Path
import xp3

def main():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'data.xp3'
        raw='// Neutral startup example\r\nvar value = 1;\r\n'.encode('utf-16')
        xp3.write_patch(p,[('startup.tjs',raw)])
        b=bytearray(p.read_bytes());offset=struct.unpack_from('<Q',b,11)[0]
        i=b.index(b'info',offset);struct.pack_into('<I',b,i+12,0x80000000);p.write_bytes(b)
        rec=xp3.index(p)[0][0]
        try:xp3.script(p,rec);raise AssertionError('default reader accepted a marked entry')
        except ValueError:pass
        assert xp3.script(p,rec,allow_plain_flag=True)==raw
        b[20]^=1;p.write_bytes(b)
        try:xp3.script(p,rec,allow_plain_flag=True);raise AssertionError('corruption accepted')
        except ValueError:pass
        q=Path(d)/'binary.xp3';xp3.write_patch(q,[('startup.tjs',b'not a UTF16 script')])
        b=bytearray(q.read_bytes());i=b.index(b'info',struct.unpack_from('<Q',b,11)[0]);struct.pack_into('<I',b,i+12,0x80000000);q.write_bytes(b)
        try:xp3.script(q,xp3.index(q)[0][0],allow_plain_flag=True);raise AssertionError('binary accepted')
        except ValueError:pass
    print('XP3_MARKED_PLAINTEXT_OPT_IN_AND_INTEGRITY_OK')
if __name__=='__main__':main()
