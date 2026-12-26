"""Neutral WOLF V40 regression suite."""
from pathlib import Path
import sys
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from test_wolf417 import common
from wolf_text import Resource,npc_script_parts,npc_script_value,npc_script_shape
from wolf_catalog import ExternalCatalog
from wolf_launch import retained_slot_coverage
import wolf_pages40 as pg

def lookup(role,text):
    return {'Please open the window in the room.':'Abre la ventana en el cuarto.',
            'Please open the window.':'Abre la ventana.',
            'Please close the door.':'Cierra la puerta.',
            'A short sentence.':'Una frase breve.'}.get(text,text)
lookup.with_breaks=lookup
assert pg.generic('Guard A') and pg.generic('Demon') and not pg.generic('Nora')
raw=('/fin\r\nNora：3\r\nPlease open the window\r\nin the room.\r\n/fin\r\n').encode('cp932')
doc=ExternalCatalog(raw,'verified_evtext',profile=pg.PROFILE)
assert len(doc.slots)==2 and len(doc.pages40)==1
out,n,_=doc.build(lookup)
assert n==2 and 'Nora：3\r\n'.encode('cp932') in out and doc.same_structure(doc.reopen(out))
assert b'Abre la ventana' in out and b'room' not in out
assert doc.build(lambda role,text:'/unsafe')[0]==raw
source='/b\r\nNora：2\r\nPlease open the window.\r\n\r\n//skip\r\nPlease close the door.'
dest,done,left,_=npc_script_value(source,lambda text:lookup('dialogue',text),'utf-8',False,True)
assert (done,left)==(2,0) and npc_script_shape(source,True)==npc_script_shape(dest,True)
assert 'Nora：2' in dest and '/b\r\n' in dest and '//skip' in dest
assert all('：' not in text for active,text in npc_script_parts(source,True) if active)
assert pg.db_kind(8,3)=='npc' and pg.db_kind(15,22)=='bio' and pg.db_kind(15,35)=='npc'
assert not any(pg.db_kind(t,0) for t in range(30))
assert not pg.db_kind(15,1) and not pg.db_kind(15,20)
fields=[(0,0,x.encode()) for x in ('A short sentence.','万能ｳｨﾝﾄﾞｳ一時DB','','説明文')]
args=[13,0,0,327682]
assert pg.presentation(90,294,250,args,fields,0)==(0,'help')
assert pg.presentation(90,294,250,args,fields,1) is None
assert pg.presentation(90,294,250,[10,*args[1:]],fields,0) is None
assert pg.presentation(66,324,250,args,fields,0) is None
assert pg.presentation(90,294,250,args,fields[:3]+[(0,0,b'command')],0) is None
assert pg.render('help','A short sentence.',lookup)=='Una frase breve.'
assert pg.balanced('A\r\nB','Una frase breve',10).count('\r\n')==1
assert pg.balanced('A\nB','TooFewWords',48) is None
assert pg.ornaments('Hello♪','Hola*')=='Hola♪'
assert pg.render('help','With [Sensitivity].',lookup)=='Con [Sensibilidad].'
assert not pg.safe_shape('help','[ABC]','[XYZ]')
assert pg.render('list','Save,Load',lookup)=='Guardar,Cargar'
assert pg.render('list',r'\cself[2],Load',lookup)==r'\cself[2],Cargar'
assert not pg.valid_list('A,B','C,C') and not pg.valid_list('A,B','C,D,E')
assert not pg.valid_list('A,B','/run,B')
assert pg.render('list','X,Y',lambda r,x:'Z')=='X,Y'
assert pg.presentation(0,0,300,[0,16789538,0,0,0,0,1],[(0,0,'D選択肢'.encode()),(0,0,b'A,B'),(0,0,b'')],0)==(1,'list')
# LZ4 common events. A missed old translation must not roll back a new field.
demo=Resource(common(147))
old,_,_=demo.build(lambda r,x:'Abre la puerta.' if r=='dialogue' else x)
before=retained_slot_coverage(demo,old)
new,_,_=demo.build(lambda r,x:'Jugar' if x=='Start' else x)
changed=set(demo.applied_offsets)
assert before and changed and not before&changed and demo.compressed
merged,now=pg.merge(demo,old,new,before)
assert now==changed|before==retained_slot_coverage(demo,merged)
assert pg.merge(demo,old,b'broken',before) is None
# Retained field order, focus first, no drops.

opening=Path('aOP1h.txt');other=Path('z.txt')
one,two,three=(('dialogue',str(i)) for i in range(3))
slots=doc.slots;keys={opening:{slots[0][0]:[two]},other:{slots[0][0]:[three]}}
ad=SimpleNamespace(docs={other:doc,opening:doc},evtext_focus_target=None,wolf_diag_keys=keys,wolf_page_primary={one,two,three},worker={})
order=[one,three,two];pg.rank(ad,order)
assert order==[two,one,three]
ad.evtext_focus_target=other;pg.rank(ad,order)
assert order==[three,two,one]
# An ordinary sentence can span icon-bearing rows, but the icon index
# and owning row may not change. A variable does not match this contract.
body='/fin\r\nGo to \\i[7] the old\r\nstation at noon.\\i[8]\r\n/fin\r\n'
cat=ExternalCatalog(body.encode('cp932'),'verified_evtext',profile=pg.PROFILE)
assert len(cat.pages40)==1
page=next(iter(cat.pages40.values()))[0]
assert pg.page_source(page)==page
def fmt(r,x):return x
fmt.with_breaks=lambda r,x:'Ve a \\i[7] la vieja\r\nestación a mediodía.\\i[8]'
new,n,_=cat.build(fmt)
assert n==2 and b'estacion' in new and cat.same_structure(cat.reopen(new))
fmt.with_breaks=lambda r,x:'Ve a \\i[8] la vieja\r\nestación a mediodía.\\i[7]'
assert cat.build(fmt)[1]==0
assert not ExternalCatalog(body.replace('\\i[7]','\\v[7]').encode('cp932'),'verified_evtext',profile=pg.PROFILE).pages40
src='/fin\r\nThis is a line\r\nand the next one.\r\n/fin\r\n'
cat=ExternalCatalog(src.encode('cp932'),'verified_evtext',profile=pg.PROFILE)
def translated(r,x):return '¡'+('a'*72)+' '+('b'*72) if x==pg.flat(next(iter(cat.pages40.values()))[0]) else x
translated.with_breaks=lambda r,x:x
assert cat.build(translated)[1]==2
print('WOLF40_NEUTRAL_PASS')
