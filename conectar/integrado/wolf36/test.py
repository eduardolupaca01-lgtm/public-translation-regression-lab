"""Neutral regression fixtures only; no private resources."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from wolf_text import speaker36_parts,speaker36_layout,speaker36_header,display_encoding,width
from wolf_launch import speaker36_queue
parts=speaker36_parts('Mira\nWhere did the lost parcel go?')
assert parts==('Mira','\n','Where did the lost parcel go?')
assert speaker36_layout(parts,'¿Dónde está el paquete perdido?', 'utf-8',True)=='Mira\nDonde esta el paquete perdido?'
assert speaker36_layout(parts,'¿Dónde está?', 'utf-8',False)=='Mira\n¿Dónde está?'
assert speaker36_header('Citizen')=='Ciudadano'
assert speaker36_header('Mira')=='Mira'
assert speaker36_parts('\nA message')[0]==''
assert display_encoding('a\u0301 e\u0301 i\u0301 o\u0301 u\u0301 n\u0303','utf-8',True)[0]=='a e i o u n'
assert speaker36_layout(parts,'palabra '*90,'utf-8',True) is None
long=' '.join(['palabra']*22)
v=speaker36_layout(parts,long,'utf-8',True)
assert v.startswith('Mira\n') and len(v.splitlines())<=4 and width(v)<=66 and v.split('\n',1)[1].split()==long.split()
assert speaker36_layout(speaker36_parts('Mira\nKeep \\c[1]text'), 'Texto', 'utf-8',True) is None
a,b,c,d,e=('dialogue','a'),('dialogue','b'),('dialogue','c'),('dialogue','d'),('dialogue','e')
assert speaker36_queue({a,b,c,d}, {('map1',1):{a:None,b:None},('map2',1):{c:None,d:None}},[c],{a:None,b:None,c:None,d:None,e:None})==[c,a,b,d,e]
print('WOLF36_NEUTRAL_PASS')
