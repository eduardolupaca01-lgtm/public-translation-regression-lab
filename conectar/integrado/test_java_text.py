"""Regression: punctuation, whole paragraphs, control codes, and names."""
from pathlib import Path
from tempfile import TemporaryDirectory
from java_text import JavaBank
from memoria import Bank
with TemporaryDirectory() as d:
    root=Path(d)
    b=JavaBank(root,root,'sample',{'dictionary':0,'cached':0})
    samples={
        'The library is open; please come in.':'La biblioteca está abierta; por favor, entra.',
        'Open the map/inventory.':'Abre el mapa/inventario.',
        'Warning: This passage opens when you press the switch.':'Atención: este pasaje se abre al pulsar el interruptor.',
        'The effect lasts 3 turns (50%).':'El efecto dura 3 turnos (50%).',
    }
    for src,dst in samples.items():
        assert b.segments('dialogue',src)==[('dialogue',src)],src
        assert b.acceptable(src,dst),(src,dst)
        b.known['dialogue',src]=dst
        assert b.lookup('dialogue',src)==dst,src
    assert not b.acceptable('The entire long paragraph contains several important instructions for the player.','Hola.')
    assert b.segments('choice','assets/icons/map.png')==[]
    assert b.segments('choice','Alex')==[]
    assert b.lookup('choice','Hide')=='Ocultar'
    assert b.lookup('choice','Fight')=='Luchar'
    assert b.lookup('choice','Begin')=='Comenzar'
    assert b.segments('choice','Hiro')==[]
    assert b.lookup('dialogue','{NORMAL}{SPEED=1.2}Open the map/inventory.')=='{NORMAL}{SPEED=1.2}Abre el mapa/inventario.'
    src='[GREEN]The library is open; please come in.[]\nOpen the map/inventory.'
    assert b.lookup('dialogue',src)=='[GREEN]La biblioteca está abierta; por favor, entra.[]\nAbre el mapa/inventario.'
    long='The library is open; please come in. '*12+'This last sentence is separate.'
    keys=b.segments('dialogue',long);assert len(keys)>1
    b.known[keys[0]]='La biblioteca está abierta; por favor, entra. '*5
    assert b.lookup('dialogue',long)==long
    assert b.lookup('dialogue','Open the map/inventory.\nThis text is not translated yet.')=='Open the map/inventory.\nThis text is not translated yet.'
    b.close()
    # The relaxed punctuation rules do not leak into script engines.
    b=Bank(root,root,'classic',{'dictionary':0,'cached':0})
    assert b.segments('dialogue','Open the map/inventory.')==[]
    b.close()
print('JAVA_PROSA_PUNTUACION_BLOQUE_COMPLETO_CONTROLES_OK')
