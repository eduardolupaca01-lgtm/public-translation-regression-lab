"""Neutral regression fixture. Nothing from a deployed game is needed."""
from pathlib import Path
import sys,hashlib,collections,threading
from types import SimpleNamespace as NS
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from test_wolf417 import st,u
from wolf_text import Resource,npc_script_shape
import wolf_npc41 as npc
import wolf_pages40 as pg
import wolf_text as wt
from wolf_bank import WolfBank
from lz4.block import compress

def fixture(text):
    metadata=u(1)+st(b'Neutral')+u(2)+st(b'Id')+st(b'Phrase')+u(1)+st(b'row')+st(b'')+u(0)*5
    body=u(1)+u(0xfffffffe)+u(0)+u(2)+u(2000)+u(2001)+u(1)+st(b'internal-key')+st(text.encode())+b'\xc4'
    block=compress(body,store_size=False)
    return b'\0W\0\0OLUFM\0\xc4'+u(len(body))+u(len(block))+block,metadata

a='Open the gate.';b='Wait for the train.'
src='/start\r\nNora：1\r\n'+a+'\r\n/stop\r\nNora：2\r\n'+b+'\r\n'
raw,meta=fixture(src)
assert not npc.eligible(Resource(raw,meta))
proof=tuple(hashlib.sha256(v).hexdigest() for v in (raw,meta))
with patch.object(wt,'DBKEY39_PROOF',proof),patch.object(pg,'db_kind',lambda t,c:'npc' if c==1 else None):
    doc=Resource(raw,meta)
    assert npc.eligible(doc) and list(npc.pages(doc))==[a,b]
    assert npc.snapshot(doc,raw)==(0,2)
    outputs={a:'Abre la puerta.',b:'Espera el tren.'}
    bank=NS(known={},rejected=set(),db=NS(commit=lambda:None))
    bank.lookup=lambda r,v,**kw:bank.known.get((r,v),v)
    def segments(r,v,**kw):
        bank.last_primary_keys=[(r,v)]
        return bank.last_primary_keys
    bank.segments=segments
    bank.prior=lambda r,v:bank.known.get((r,v))
    def fast(bank,batch):
        assert batch==[('dialogue',a),('dialogue',b)]
        bank.known[batch[0]]=outputs[a]
        return batch[1:]
    def infer(batch):
        assert batch==[('dialogue',b)]
        bank.known[batch[0]]=outputs[b]
    bank.infer=infer
    side=Path('neutral.dat')
    ad=NS(worker={'evtext_reader_profile':pg.PROFILE},docs={side:doc},wolf_running=True,
        bank=bank,pending=collections.deque([('dialogue',v) for v in ('deferred',a,b)]),
        dirty=set(),slots={},s=NS(done=threading.Event(),persist=lambda *a:None))
    npc.install(ad)
    assert not bank.known
    ad.wolf_running=False
    with patch.object(npc,'first_pass',fast):npc.install(ad)
    assert list(ad.pending)==[('dialogue','deferred')] and side in ad.dirty
    data,n,_=doc.build(bank.lookup)
    assert n==1 and npc.snapshot(doc,data)==(2,0)
    assert list(npc.pages(doc.reopen(data)))==list(outputs.values())
    assert npc_script_shape(src,True)==npc_script_shape(doc.reopen(data).slots[0][3],True)
    assert npc.snapshot(Resource(raw,meta),data)==(2,0)
    before=doc.build(lambda r,t:outputs[a] if t==a else t)[0]
    assert npc.snapshot(doc,before)==(1,1)
    after=doc.build(lambda r,t:outputs[b] if t==b else t)[0]
    merged,_=pg.merge(doc,before,after,{doc.slots[0][0]})
    assert npc.snapshot(doc,merged)==(2,0)
    try:npc.snapshot(doc,fixture(src.replace('/stop','/skip'))[0])
    except ValueError:pass
    else:raise AssertionError('A changed instruction passed validation')
names=NS(speaker37_bodies={},speaker38_name_tokens=('nora',),npc41_names=True)
masked,mapping=WolfBank.speaker38_anchor(names,'Hello, Nora!')
assert WolfBank.speaker38_restore(masked,mapping)=='Hello, Nora!'
assert WolfBank.speaker38_restore('Hello!',mapping) is None

assert npc.margins(r'Koko\i[7] Open the door.')==(r'Koko\i[7] ','Open the door.','')
assert npc.margins('Koko Open the door.')==('','Koko Open the door.','')
assert npc.render(r'Koko\i[7] Open the door.',lambda v:'Abre la puerta.' if v=='Open the door.' else v)==r'Koko\i[7] Abre la puerta.'
assert npc.render('Hey♪ Hey♪',lambda v:'* Hola')=='♪ Hola'
assert npc.render('Hey♪',lambda v:'* Hola *')=='Hola ♪'
from test_wolf417 import cmd,common
choices=b'Inspect,Leave'
test=common(144).replace(cmd(101,[b'Please open the door.']),cmd(300,['D選択肢'.encode(),choices,b''],[0,16789538,2,4294967295,0,0,1600012]))
menu=Resource(test,indirect_display_profile=pg.PROFILE)
assert 'list' in menu.slots.display40.values()
def long_label(role,v):
    return {'Inspect':'Inspeccionar','Leave':'Retirarme'}.get(v,v)
def never(*args):raise AssertionError('A whole list was treated as a single label')
long_label.fit_alternative=never
assert choices in menu.build(long_label)[0]
def compact(role,v):
    return {'Inspect':'Ver','Leave':'Salir'}.get(v,v)
assert b'Ver,Salir' in menu.build(compact)[0]
print('WOLF41_NPC_BEFORE_FIRST_OPEN_AND_CHOICE_BOUNDARIES_OK')
