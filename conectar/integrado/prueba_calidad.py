"""Regresión neutral: literales, caché obsoleta, controles y ruta compartida."""
import sys,tempfile
from pathlib import Path
from collections import defaultdict
sys.path.insert(0,str(Path.cwd()/'worker'))
from calidad_ja import literal,quality_reason
from IATraductora import NeuralOPUS,native_quality_reason
from memoria import Bank
from bakin_texto import BakinBank
pairs=[('通常','Normal'),('速い','Rápido'),('記憶する','Recordar'),
       ('無効にする','Desactivar'),('有効にする','Activar'),('夜','Noche')]
# Verify actual legacy wrapper without requiring model initialization for known labels.
engine=NeuralOPUS.__new__(NeuralOPUS)
engine._translate_many_original=lambda lang,texts:['Original route']*len(texts)
assert engine.translate_many('ja',[s for s,_ in pairs])==[v for _,v in pairs]
assert engine.translate_many('en',['Example'])==['Original route']
assert native_quality_reason('ja','夜','Noche') is None
assert native_quality_reason("ja","やめる","Para.")
assert engine.translate_many("ja",["やめる"])==["Cancelar"]
assert native_quality_reason('ja','夜','Es una noche muy bonita.')
assert quality_reason('今日は図書館へ行く','Voy a la 図書館')
assert quality_reason('明日は図書館へ','(Risas)')
assert literal(r'\v[夜]') is None and literal('夜','name') is None
for kind in (Bank,BakinBank):
    with tempfile.TemporaryDirectory() as tmp:
        stats=defaultdict(int);bank=kind('.',tmp,'neutral',stats)
        bank.db.execute('INSERT INTO traduccion VALUES (?,?)',(bank.key('choice','やめる'),'Para.'))
        bank.db.commit()
        for src,dst in pairs+[('エリア[平原]へ','Ir a zona [Llanura]'),('やめる','Cancelar'),('Erosión Lv 1 夜','Erosión Lv 1 Noche')]:
            assert bank.lookup('choice',src)==dst,(kind,src,bank.lookup('choice',src))
        assert bank.lookup('choice',r'\v[夜]')==r'\v[夜]'
        assert bank.segments('choice','エリア[雪原]へ')==[('choice','雪原')]
        bank.known[('choice','雪原')]='Campo nevado'
        assert bank.lookup('choice','エリア[雪原]へ')=='Ir a zona [Campo nevado]'
        assert not bank.models
        bank.close()
print("REGRESION_JA_COMUN_OPUS_WOLF_BAKIN_JS_OK",flush=True)
