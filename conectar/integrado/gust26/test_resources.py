import os,tempfile
from pathlib import Path
import codec,resources,transaction as tx
raw = ('\ufeff<?xml version="1.0" encoding="UTF-8"?>\r\n<Root>\r\n'
       '  <elem NAME_LABEL="TALK_TEST_01" MESSAGE="Hello &#x1B;C3friend&#x1B;C1&#xA;Next step" />\r\n'
       '  <elem NAME_LABEL="CHARACTER_NAME_01" MESSAGE="Alex" />\r\n'
       '  <elem NAME_LABEL="STAFFROLL_01" MESSAGE="Original artist" />\r\n'
       '  <elem NAME_LABEL="ITEM_TEST" MESSAGE="A &amp; B" />\r\n'
       '  <elem NAME_LABEL="EMPTY" />\r\n</Root>\r\n').encode()
labels,rows=resources.digest_structure(raw)
assert len(labels)==5 and len(rows)==4
assert resources.rebuild(raw,labels,rows,lambda s:None)[0]==raw
lookup={'Hello':'Hola','friend':'amigo','Next step':'Siguiente acción','A & B':'Uno & "dos"'}
data,stats,groups=resources.rebuild(raw,labels,rows,lookup.get)
assert stats=={'translated':2,'preserved':2}
assert 'Siguiente acción'.encode() in data and b'Uno &amp; &quot;dos&quot;' in data
assert b'&#x1B;C3amigo&#x1B;C1&#xA;' in data
assert b'MESSAGE="Alex"' in data and b'MESSAGE="Original artist"' in data
ascii_data,_,_=resources.rebuild(raw,labels,rows,lookup.get,True)
assert b'Siguiente accion' in ascii_data
try:resources.digest_structure(raw.replace(b'NAME_LABEL="EMPTY"',b'NAME_LABEL="TALK_TEST_01"'))
except ValueError:pass
else:raise AssertionError('duplicate accepted')
c=Path(os.environ['GUST_CODEC'])
old=codec.encode(c,raw);new=codec.encode(c,data)
assert codec.decode(c,old)==raw and codec.decode(c,new)==data
with tempfile.TemporaryDirectory() as d:
    root=Path(d);msg=root/'MASTER/ENG/fixed_data/message/message.xml.e';msg.parent.mkdir(parents=True)
    side=root/'IA Traductora/.local/GUST';side.mkdir(parents=True)
    msg.write_bytes(old);(side/tx.ORIGINAL).write_bytes(old)
    pin=tx.digest(old);m=tx.publish(side,new,{'original_sha256':pin,'translated':2})
    assert tx.snapshot(side,pin)==(m,new)
    assert tx.snapshot(side,'0'*64) is None
    tx.apply(root,pin,m,new);assert msg.read_bytes()==new and (side/tx.JOURNAL).exists()
    msg.write_bytes(b'external change')
    try:tx.restore(root,pin)
    except ValueError:pass
    else:raise AssertionError('external file overwritten')
    assert msg.read_bytes()==b'external change'
    msg.write_bytes(new);assert tx.restore(root,pin) and msg.read_bytes()==old
    assert not (side/tx.JOURNAL).exists()
    assert tx.restore(root,pin) is False
print('GUST26_RESOURCE_ROUNDTRIP_CONTROL_AND_RESTORE_OK')
