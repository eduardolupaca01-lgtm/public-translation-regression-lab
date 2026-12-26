"""Synthetic data only; real asset validation is performed locally and never uploaded."""
import struct,tempfile
from pathlib import Path
from lpkg import *
def table(strings,base=100):
    raw=bytearray(align(4*(len(strings)+1)));struct.pack_into("<I",raw,0,base)
    for i,s in enumerate(strings):
        if s is not None:
            struct.pack_into("<I",raw,4+i*4,len(raw));raw.extend(pad(s.encode("utf-16le")+b"\0\0"))
    return b"MTBL"+struct.pack("<III",16,len(raw),len(strings))+raw
def bundle(tables):
    raw=bytearray(align(16+len(tables)*4))
    for i,t in enumerate(tables):struct.pack_into("<I",raw,16+4*i,len(raw));raw.extend(t)
    raw[:16]=b"TBB1"+struct.pack("<III",16,len(tables),len(raw));return bytes(raw)
def self_test():
    s="Just a test\ue001Another line\ue082\x01\x01!"
    english_table=table([s,None,"Options","Repeat"])
    ja_table=table(["日本語のテスト",None,"別のテスト"])
    numeric=b"TBL1"+struct.pack("<III",16,4,4)+pad(b"\x01\x02\x03\x04")
    raw=bundle([english_table,ja_table,numeric])
    b=TableBundle(raw);assert b.write(lambda s:s)==(raw,0)
    def tr(s):return transform(s,lambda t:"Traducción más larga, número dos.",True)
    new,n=b.write(tr);assert n==3 and len(new)>len(raw)
    z=TableBundle(new);assert z.tables[1].raw==ja_table and z.tables[2]==numeric
    t=z.tables[0];assert t.base==100 and t.offsets[1]==0 and CONTROL.findall(s)==CONTROL.findall(next(iter(t.values.values())))
    assert render("Está aquí, señor.",False)=="Esta aqui, senor."
    assert tr("No changes 日本語")=="No changes 日本語"
    idx=deflate(b"LCAC"+struct.pack("<III",130,2,2)+struct.pack("<QQQQ",10,0,0,len(raw))+struct.pack("<QQQQ",20,1,0,10))
    i=Index(idx,[len(raw),10]);r=Index(i.write({10:(0,len(new))}),[len(new),10]);assert r.part(0)[0].size==len(new) and r.part(1)==i.part(1)
    for corrupt in (idx[:-1],deflate(b"invalid")):
        try:Index(corrupt,[len(raw),10])
        except (ValueError,struct.error,zlib.error):pass
        else:raise AssertionError("CORRUPT_IDX_ACCEPTED")
    # Sparse and repeated pointers; binary numeric table and controls kept.
    raw=bytearray(table(["Test","Test",None]));struct.pack_into("<I",raw,24,u32(raw,20))
    # Unreferenced bytes are intentionally rejected rather than guessed.
    try:MessageTable(bytes(raw))
    except ValueError:pass
    from launch import Transaction
    import launch as runner
    old=runner.PINS
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);(root/"app").mkdir();side=root/"private";side.mkdir()
        name="app/data.lpkg";original=b"synthetic index";patched=b"translated synthetic index"
        (root/name).write_bytes(original)
        runner.PINS={name:digest(original)}
        try:
            tx=Transaction(root,side,guard=lambda:None)
            tx.apply({name:patched});assert (root/name).read_bytes()==patched
            (root/name).write_bytes(b"external edit")
            try:tx.recover()
            except ValueError:pass
            else:raise AssertionError("FOREIGN_EDIT_OVERWRITTEN")
            assert (root/name).read_bytes()==b"external edit"
            (root/name).write_bytes(patched);tx.recover()
            assert (root/name).read_bytes()==original and not tx.journal.exists()
            tx.apply({name:patched});Transaction(root,side,guard=lambda:None).recover()
            assert (root/name).read_bytes()==original
        finally:runner.PINS=old
    # Generic synthetic controls, not a game script. A controller hint
    # must be usable from cold start; an unrelated dialogue "Hold" must
    # remain untranslated until its own OPUS result is available.
    from live import Catalog
    import translate as opus
    from ui_text import queue_rank,INTRO_BUNDLE
    sample="Press \ue082 to confirm.\ue001Hold \ue083 to speed up."
    cat=Catalog([(1,1,1,sample),(2,1,1,"Hold")])
    updates=cat.ready_updates({}, {},True)
    targets={cat.sources[i][0]:raw[:-2].decode("utf-16le") for i,dst,raw in updates}
    assert targets[sample]=="Pulsa \ue082 para confirmar.\ue001Mantén pulsado \ue083 para acelerar."
    assert "Hold" not in targets and sample.replace("\ue001","\n") in targets
    assert all(CONTROL.findall(src)==CONTROL.findall(t) for src,t in targets.items())
    assert queue_rank(16,INTRO_BUNDLE,"Opening")<queue_rank(11,1,sample)<queue_rank(16,1,"Narrative")
    assert queue_rank(8,3,"Item name")<queue_rank(8,3,"Long description "*30)
    from display import window_patch,prefer_window
    raw=b'{"system": {"WindowMode": 2}, "audio": {"volume": 17}}'
    changed,mode=window_patch(raw)
    assert mode==2 and changed==raw.replace(b'WindowMode": 2',b'WindowMode": 0')
    assert window_patch(changed)==(changed,0)
    for bad in (b'{"system":{"WindowMode":true}}',b'{"system":{"WindowMode":2,"WindowMode":1}}',b'{"other":{"WindowMode":2}}'):
        try:window_patch(bad)
        except ValueError:pass
        else:raise AssertionError("UNVERIFIED_MODE_ACCEPTED")
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);side=root/"local";side.mkdir();base=root/"Saved Games"/"MushokuTensei";base.mkdir(parents=True)
        p=base/"settings.json";p.write_bytes(raw);save=base/"save-test.dat";save.write_bytes(b"synthetic save")
        assert prefer_window(side,False,lambda:None,root)["status"]=="user-kept-mode"
        result=prefer_window(side,True,lambda:None,root)
        assert result["status"]=="windowed-preference-saved" and p.read_bytes()==changed and save.read_bytes()==b"synthetic save"
        assert (side/result["backup"]).read_bytes()==raw
        assert prefer_window(side,True,lambda:None,root)["status"]=="already-compatible"
    print("LANCARSE_23_SYNTHETIC_FORMATS_CONTROL_REBUILD_RESTORE_OK")
if __name__=="__main__":self_test()
