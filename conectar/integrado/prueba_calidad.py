"""Regresión neutral: literales, caché obsoleta, controles y ruta compartida."""
import sys,tempfile
from pathlib import Path
from collections import defaultdict
sys.path.insert(0,str(Path.cwd()/'worker'))
from calidad_ja import literal,quality_reason,context_input,fragment_input,reflow_context,repair_anchors,model_input,retry_input,repair_candidate,dialogue_cache
from IATraductora import NeuralOPUS,native_quality_reason
from memoria import Bank
from bakin_texto import BakinBank,romaji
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
assert quality_reason('また、公式ホームページでは','(Risas) (Aplausos)')
assert quality_reason('また、公式ホームページでは','Un Dúnedain.')
assert quality_reason('公式ホームページで情報を確認します。','Consultar la información.')
assert repair_anchors('公式ホームページで情報を確認します。','Consultar la página web.')=='Consultar la página web oficial.'
assert repair_anchors('公式ホームページと他のサイト','La página web y el sitio web.')=='La página web y el sitio web.'
assert not quality_reason('笑いと拍手','(Risas) (Aplausos)')
phrase='また、公式ホームページでは'
message=phrase+'\n最新情報を確認できます。'
joined=phrase+' 最新情報を確認できます。'
assert fragment_input(phrase,'legacy')==phrase+'。'
assert context_input(message)==joined
assert context_input('こんにちは。\n次の部屋へ行こう。')=='こんにちは。\n次の部屋へ行こう。'
assert context_input(r'\v[1]また、公式ホームページでは\n最新情報を確認できます。')==r'\v[1]また、公式ホームページでは\n最新情報を確認できます。'
engine._translate_many_original=lambda lang,texts: ['También en la página web oficial.' if x==phrase+'。' else 'En el sitio web oficial puedes consultar las novedades.' for x in texts]
a=engine.translate_many('ja',[phrase,message])
assert a[0]=='También en la página web oficial' and a[1].count('\n')==1 and 'oficial' in a[1]
annotated='最近の話題は隣の部屋に住む "山田（やまだ） タロウ"と仲良くなったこと'
assert 'Yamada Tarou' in model_input(annotated,'dialogue')
assert romaji('山田（やまだ） タロウ')=='Yamada Tarou'
assert model_input(r'\v[山田（やまだ）]','legacy')==r'\v[山田（やまだ）]'
assert retry_input(r'\v[山田（やまだ）]','legacy')==r'\v[山田（やまだ）]'
assert '"Yamada"' in retry_input(annotated,'dialogue')
assert repair_candidate(annotated,'Nos hicimos amigos de "Yamada".','dialogue',True)=='Nos hicimos amigos de "Yamada Tarou"'
assert quality_reason(annotated,'Nos hicimos amigos de otra persona.','dialogue')
# El motor clásico rechaza comillas omitidas antes de restaurarlas: la
# recuperación debe conservar el nombre y el delimitador original.
from threading import RLock
from types import SimpleNamespace
engine.lock=RLock();engine.source_end_tokens={'ja':None}
engine._translate_many_original=lambda lang,texts:[None]*len(texts)
tokenizer=SimpleNamespace(encode=lambda value,**kw:[value],decode=lambda value:value)
model=SimpleNamespace(translate_batch=lambda inputs,**kw:[SimpleNamespace(hypotheses=['Nos hicimos amigos de Yamada Tarou.']) for _ in inputs])
engine._ready=lambda lang:(model,tokenizer,tokenizer)
assert engine.translate_many('ja',[annotated])==['Nos hicimos amigos de "Yamada Tarou"']

assert dialogue_cache('dialogue',annotated)
assert not dialogue_cache('choice',annotated)
assert quality_reason('探索の進行度が上昇します','La exploración continúa.','dialogue')
assert fragment_input('探索の進行度が上昇します','dialogue').endswith('。')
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
        assert bank.segments('dialogue',message)==[('dialogue',joined)]
        bank.known[('dialogue',joined)]='En el sitio web oficial puedes consultar las novedades.'
        assert bank.lookup('dialogue',message).count('\n')==1
        # Un rechazo no debe borrar una oración independiente ya traducida.
        failed='今日は図書館へ行く。';other='明日も学校へ行く。'
        bank.known[('dialogue',failed)]=None
        bank.known[('dialogue',other)]='Mañana también iré a la escuela.'
        assert bank.lookup('dialogue',failed+'\n'+other)==failed+'\n'+other
        bank.rejected.add(('dialogue',failed))
        assert bank.lookup('dialogue',failed+'\n'+other)==failed+'\nMañana también iré a la escuela.'
        assert not bank.models
        bank.close()
print("REGRESION_JA_COMUN_OPUS_WOLF_BAKIN_JS_OK",flush=True)

# Etiquetas, números, nombres con edad y saltos codificados de presentación.
from calidad_ja import literal,join_visible
from bakin_texto import BakinBank,protected
from memoria import CONTROL
assert literal("0人","layout")=="0 personas"
assert literal("１回","choice")=="1 vez"
assert literal("進行度:1","layout")=="Progreso: 1"
assert join_visible(["Texto",r"\n","siguiente"])==r"Texto\n siguiente"
assert [v for a,v in protected(r"日本語\n日本語") if not a]==[v for a,v in protected(r"Español\n siguiente") if not a]
assert CONTROL.findall(r"日本語\n日本語")==CONTROL.findall(r"Español\n siguiente")

# Regresión de cobertura: el caché antiguo no puede esconder el mensaje completo.
from calidad_ja import truncated_ja,status_label,status_value
long_ja="明日は図書館で町の歴史を調べてから友達に会いに行きます。"
complete="Mañana investigaré la historia del pueblo en la biblioteca y después iré a ver a mis amigos."
assert quality_reason(long_ja,"Hola.","dialogue")=="IA_QUALITY_JA_TRUNCATED"
assert native_quality_reason("ja",long_ja,"¡Hola!")=="IA_QUALITY_JA_TRUNCATED"
assert truncated_ja(long_ja,"Sí.")
assert not truncated_ja("こんにちは！","¡Hola!")
assert not truncated_ja(long_ja,complete)
assert not truncated_ja(r"\v[長い名前の変数]こんにちは！","¡Hola!")
assert status_label("調査状況：２","layout")=="調査状況"
assert literal("探索進行度:2","layout")=="Avance de exploración: 2"
assert literal("催淫進行度:2","layout")=="Avance de excitación: 2"
assert model_input("調査進行度","layout")=="調査の進行度"
assert repair_candidate("調査進行度","El progreso de la investigación.","layout")=="Avance de investigación"
assert status_label("調査状況：２","dialogue") is None
assert status_value("調査状況：２","Estado de investigación","layout")=="Estado de investigación: 2"
for cls in (Bank,BakinBank):
    with tempfile.TemporaryDirectory() as tmp:
        b=cls('.',tmp,'coverage',defaultdict(int))
        b.db.execute("INSERT INTO traduccion VALUES (?,?)",(b.key("dialogue",long_ja),"Hola."))
        b.db.commit()
        assert b.prior("dialogue",long_ja) is None
        assert b.lookup("dialogue",long_ja)==long_ja
        b.known["dialogue",long_ja]=complete
        assert b.lookup("dialogue",long_ja)==complete
        if cls is BakinBank:
            b.known["layout","調査状況"]="Estado de investigación"
            assert b.segments("layout","調査状況:2")==[("layout","調査状況")]
            assert b.lookup("layout","調査状況:3")=="Estado de investigación: 3"
        b.close()
print("REGRESION_COBERTURA_MEMORIA_Y_CONTADORES_OK",flush=True)
