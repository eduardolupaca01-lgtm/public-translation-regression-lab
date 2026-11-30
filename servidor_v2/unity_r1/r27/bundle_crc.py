"""Independent bounded CRC over UnityFS uncompressed data blocks.

Use only ordinary public, non-encrypted Unity 2020.3 bundles. Verify against
the catalog's original nonzero CRC before generating an updated catalog.
No CRC zeroing, validation disable or protection bypass.
"""
import struct,zlib
MAX=64*1024*1024

def align(n):return (n+15)&~15

def unpack_data(raw,method,size):
    if not 0<size<=MAX:raise ValueError("bundle-uncompressed-size")
    if method==0:out=raw
    elif method in (2,3):
        import lz4.block
        out=lz4.block.decompress(raw,uncompressed_size=size)
    elif method==1:
        import lzma
        if len(raw)<5:raise ValueError("lzma-header")
        prop=raw[0];lc=prop%9;prop//=9;lp=prop%5;pb=prop//5
        dictionary=struct.unpack_from("<I",raw,1)[0]
        if pb>4 or not 4096<=dictionary<=MAX:raise ValueError("lzma-properties")
        dec=lzma.LZMADecompressor(format=lzma.FORMAT_RAW,filters=[{"id":lzma.FILTER_LZMA1,
            "dict_size":dictionary,"lc":lc,"lp":lp,"pb":pb}])
        out=dec.decompress(raw[5:],max_length=size+1)
    else:raise ValueError("unknown-bundle-compression")
    if len(out)!=size:raise ValueError("bundle-decompressed-size")
    return out

def crc(raw):
    if not isinstance(raw,bytes) or not 36<len(raw)<=MAX or not raw.startswith(b"UnityFS\0"):
        raise ValueError("bundle-file")
    v=struct.unpack_from(">I",raw,8)[0]
    if v!=7:raise ValueError("bundle-format")
    p=12
    for _ in range(2):
        end=raw.find(b"\0",p,p+81)
        if end<0:raise ValueError("bundle-header-string")
        p=end+1
    if p+20>len(raw):raise ValueError("bundle-header")
    length,compressed,plain,flags=struct.unpack_from(">QIII",raw,p)
    if length!=len(raw) or flags&~0xff or not flags&0x40 or not 0<compressed<=MAX:
        raise ValueError("bundle-header-flags")
    start=align(p+20)
    if flags&0x80:
        metadata_start=len(raw)-compressed;data_start=start;data_end=metadata_start
    else:
        metadata_start=start;data_start=start+compressed;data_end=len(raw)
    if not start<=metadata_start<=len(raw)-compressed or not start<=data_start<=data_end<=len(raw):
        raise ValueError("bundle-metadata-range")
    meta=unpack_data(raw[metadata_start:metadata_start+compressed],flags&0x3f,plain)
    if len(meta)<20:raise ValueError("bundle-block-table")
    count=struct.unpack_from(">I",meta,16)[0]
    if not 1<=count<=8192 or 20+count*10+4>len(meta):raise ValueError("bundle-block-count")
    pos=data_start;total=0;value=0
    for i in range(count):
        size,packed,bflags=struct.unpack_from(">IIH",meta,20+i*10)
        total+=size
        if total>MAX or not 0<packed<=data_end-pos or bflags&~0x7f:raise ValueError("bundle-block-range")
        value=zlib.crc32(unpack_data(raw[pos:pos+packed],bflags&0x3f,size),value);pos+=packed
    if pos!=data_end:raise ValueError("bundle-tail")
    return value&0xffffffff
