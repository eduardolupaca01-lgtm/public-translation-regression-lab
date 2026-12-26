"""Neutral regressions for the verified separated-speaker profile."""
import collections,os,sys,tempfile
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from wolf_bank import WolfBank,lost_names
from wolf_text import speaker36_parts,speaker36_layout,width
from wolf_launch import speaker36_queue,preparation_budget
with tempfile.TemporaryDirectory() as temp:
    os.environ['LOCALAPPDATA']=temp
    root=Path(temp)
    b=WolfBank(root,root,'neutral37',collections.defaultdict(int))
    p=speaker36_parts("Mira\nThe Prince asked Mira to bring the package,  \nthen the Count checked all 3 labels.")
    f=speaker36_parts("Mira\nOpen the window.")
    d=SimpleNamespace(speaker36_slots={1:p,2:f},codec='utf-8',ascii_compat=True)
    b.names.update(('prince','count','mira','sister','orc'))
    assert lost_names("The Prince spoke to Mira.","El príncipe habló con Mira.",b.names)
    assert b.register_speaker37((d,))==4
    assert b.names=={'mira'}
    assert b.acceptable('The Prince spoke to Mira.','El príncipe habló con Mira.')
    assert not b.acceptable('The Prince spoke to Mira.','El príncipe habló con Ana.')
    assert not b.acceptable('The Prince checked 3 labels.','El príncipe revisó 4 etiquetas.')
    role='dialogue';body=p[2];key=' '.join(body.split());item=(role,key)
    keys=b.segments(role,body)
    assert keys[0]==item and b.last_primary_keys==(item,) and len(keys)>1
    # A complete contextual answer replaces the two physical source rows,
    # retaining the real name, number and visible layout.
    value='El príncipe pidió a Mira traer el paquete y luego el conde revisó las 3 etiquetas.'
    assert b.acceptable(key,value)
    b.save_recovery(item,value)
    translated=b.lookup(role,body)
    assert translated!=body and 'Mira' in translated and '3' in translated
    final=speaker36_layout(p,translated,'utf-8',True)
    assert final.startswith('Mira\n') and 'principe' in final and 'príncipe' not in final
    assert width(final)<=66 and len(final.splitlines())<=4
    # Existing cached single-line fields do not require another translation.
    b.save_recovery((role,f[2]),'Abre la ventana.')
    assert b.lookup(role,f[2])=='Abre la ventana.'
    assert b.segments(role,f[2])==[(role,f[2])]
    # Escapes and paragraph separators cannot be flattened into plain keys.
    controls=speaker36_parts('Mira\nRead \\c[1]this text.')
    paragraphs=speaker36_parts('Mira\nFirst sentence.\n\nSecond sentence.')
    b.register_speaker37((d,SimpleNamespace(speaker36_slots={3:controls,4:paragraphs},codec='utf-8',ascii_compat=True)))
    assert b.speaker37_context(controls[2]) is None and b.speaker37_context(paragraphs[2]) is None
    assert speaker36_layout(controls,'Lee esto.','utf-8',True) is None
    assert speaker36_layout(p,'palabra '*90,'utf-8',True) is None
    b.db.close()
a,b,c,d=[('dialogue',v) for v in ('a','b','c','d')]
assert speaker36_queue({a,c},{('map1.mps',1):{a:None,c:None}},[b,a],{a:None,b:None,c:None,d:None})==[b,a,c,d]
assert preparation_budget('event-page',True,True)==15 and preparation_budget('verified-entry',False,True)==45
print('WOLF37_NEUTRAL_PASS')
