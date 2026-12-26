"""Neutral WOLF V38 regressions; no game content."""
import collections,os,sys,tempfile
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from wolf_text import Resource,speaker36_parts,speaker36_layout,width
from wolf_bank import WolfBank,speaker38_generic_name
from wolf_launch import merge_speaker37_coverage,speaker38_repair_offsets,speaker36_queue,retained_slot_coverage
from test_wolf417 import u,st,cmd
from lz4.block import compress
def common(marker):
    extra=marker==147
    rows=[cmd(101,[b'Mira\nPlease open the window.'],extra=extra),cmd(101,[b'Nora\nRead the second page, please.'],extra=extra),cmd(102,[b'Continue'],[19],extra=extra)]
    e=b'\x8e'+u(0)+bytes(11)+st(b'Neutral')+u(len(rows))+b''.join(rows)+b'\x01'+u(0)+st(b'')+b'\x8f'+u(0)*5+b'\x90'+u(0)+st(b'')*100+b'\x91'+st(b'')+b'\x91'
    body=u(1)+e+bytes([146 if extra else 144]);head=b'\0W\0\0OLUFC\0'+bytes([marker])
    if extra:
        b=compress(body,store_size=False);return head+u(len(body))+u(len(b))+b
    return head+body
for marker in (144,147):
    source=common(marker)
    generic=Resource(source,ascii_compat=True)
    # Simulate a legacy reader joining the name with prose.
    current,_,_=generic.build(lambda r,s: 'Mira Abre la ventana.' if s.startswith('Mira\n') else 'Nora\nLee la segunda pagina.' if s.startswith('Nora\n') else s)
    doc=Resource(source,ascii_compat=True,indirect_display_profile='speaker-v36')
    assert len(doc.speaker36_slots)==2
    repair=speaker38_repair_offsets(doc,current)
    first,second=doc.speaker36_slots.keys()
    assert repair=={first}
    proposed,_,_=doc.build(lambda r,s:'Abre la ventana.' if s=='Please open the window.' else s)
    merged,applied=merge_speaker37_coverage(doc,current,proposed)
    result=doc.reopen(merged)
    assert doc.same_structure(result) and retained_slot_coverage(doc,merged)=={first,second}
    assert result.slots[0][3]=='Mira\nAbre la ventana.'
    assert result.slots[1][3]=='Nora\nLee la segunda pagina.'
    assert speaker38_repair_offsets(doc,merged)==set()
    # If no replacement is ready, never retain the broken name row.
    proposal,_,_=doc.build(lambda r,s:s)
    merged,applied=merge_speaker37_coverage(doc,current,proposal)
    assert doc.reopen(merged).slots[0][3]=='Mira\nPlease open the window.'
with tempfile.TemporaryDirectory() as temp:
    os.environ['LOCALAPPDATA']=temp
    b=WolfBank(Path(temp),Path(temp),'neutral38',collections.defaultdict(int))
    p=speaker36_parts('Mira\nPlease open the window.')
    b.names.update(('mira','nora','kingdom soldier','Gatekeeper'.casefold(),'prince'))
    b.register_speaker37([SimpleNamespace(speaker36_slots={1:p},codec='utf8',ascii_compat=True)])
    assert b.names=={'mira','nora'}
    assert speaker38_generic_name('general store owner') and not speaker38_generic_name('Nora')
    source='Mira-sama asked Nora to open the door for Mira-sama.'
    masked,mapping=b.speaker38_anchor(source)
    names={original:placeholder for placeholder,(original,_) in mapping.items()}
    assert 'Mira-sama' not in masked and 'Nora' not in masked
    # The restored response must contain both real proper names with exact
    # spelling, honorific and occurrence counts. Dropped markers fail closed.
    answer=f'{names["Mira-sama"]} pidio a {names["Nora"]} abrir la puerta para {names["Mira-sama"]}.'
    restored=b.speaker38_restore(answer,mapping)
    assert restored=='Mira-sama pidio a Nora abrir la puerta para Mira-sama.'
    assert b.acceptable(source,restored)
    assert b.speaker38_restore(answer.replace(names['Nora'],'otra persona'),mapping) is None
    b.db.close()
# Long text with common redundant phrases: only equivalent substitutions,
# no content omitted, no extra row or truncated word.
p=speaker36_parts('Mira\n'+('A'*60)+'\n'+('B'*60)+'\n'+('C'*60))
long='Espero que te tomes el tiempo para consultar con la gente del pueblo con el fin de encontrar el lugar correcto en este momento y que puedas regresar a la plaza con el paquete de documentos antes de la llegada del mensajero.'
v=speaker36_layout(p,long,'utf8',True)
assert v and v.startswith('Mira\n') and len(v.splitlines())<=4 and width(v)<=66
assert 'dediques tiempo a' in ' '.join(v.split()) and 'los vecinos' in ' '.join(v.split()) and 'mensajero' in v
assert speaker36_layout(p,'palabra '*100,'utf8',True) is None
a,b,c,d,e=[('dialogue',v) for v in ('a','b','c','d','e')]
assert speaker36_queue({a,b,c,d,e},{('map.mps',1):{d:None,e:None}},[a],{a:None,b:None,c:None,d:None,e:None},repairs=[b],common=[c])==[a,b,c,d,e]
print('WOLF38_NEUTRAL_PASS')
