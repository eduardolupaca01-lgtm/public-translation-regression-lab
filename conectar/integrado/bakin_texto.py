"""Perfil de literales Bakin: no traduce nombres de placas, instrucciones ni parámetros."""
import re
from memoria import Bank,JP,SPEAKER
from regiones import UI

LABELS={**UI,**{
 'config':'Ajustes','credits':'Créditos','locations':'Lugares','tasks':'Tareas','profiles':'Perfiles','history':'Historial',
 'gameplay':'Juego','graphics':'Gráficos','sound':'Sonido','camera':'Cámara','controls':'Controles','on':'Sí','off':'No',
 'enabled':'Activado','disabled':'Desactivado','enable':'Activar','disable':'Desactivar','normal':'Normal','fast':'Rápido',
 'slow':'Lento','instant':'Instantáneo','auto run':'Correr automáticamente','extra plants':'Plantas extra','grass':'Hierba',
 'bushes':'Arbustos','particles':'Partículas','sound effects':'Efectos de sonido','bgm':'Música','camera u/d op.':'Cámara vertical',
 'camera l/r op.':'Cámara horizontal','message speed':'Velocidad del texto','camera sensitivity':'Sensibilidad',
 'camera smoothness':'Suavizado de cámara','vibration':'Vibración','keyboard bindings':'Teclado',
 'gamepad bindings':'Mando','restore defaults':'Restablecer','yes':'Sí','no':'No','ok':'Aceptar','cancel':'Cancelar','exit':'Salir','continue':'Continuar','options':'Opciones','body':'Cuerpo','mind':'Mente','charm':'Encanto',
 'do you really want to quit the game?':'¿Seguro que quieres salir del juego?',
 'turn on xray':'Activar rayos X','turn off xray':'Desactivar rayos X','x-ray':'Rayos X',
 'はじめから':'Nueva partida','初めから':'Nueva partida','最初から':'Nueva partida','ニューゲーム':'Nueva partida','新規ゲーム':'Nueva partida',
 '続きから':'Continuar','つづきから':'Continuar','コンティニュー':'Continuar','コンフィグ':'Configuración','設定':'Configuración','オプション':'Opciones',
 'ゲームをおわる':'Salir del juego','ゲームを終わる':'Salir del juego','ゲームを終了する':'Salir del juego','ゲーム終了':'Salir del juego','終了':'Salir',
 'はい':'Sí','いいえ':'No','決定':'Aceptar','キャンセル':'Cancelar','戻る':'Volver','セーブ':'Guardar','ロード':'Cargar','タイトルへ戻る':'Volver al título',
 '本当にゲームを終了しますか':'¿Seguro que quieres salir del juego?','本当にゲームを終了しますか？':'¿Seguro que quieres salir del juego?',
 'アイテム':'Objetos','装備':'Equipo','スキル':'Habilidades','ステータス':'Estado','メニュー':'Menú','音量':'Volumen','言語':'Idioma','ウィンドウ':'Ventana',
 '全画面':'Pantalla completa','メッセージ速度':'Velocidad del texto','ゲームオーバー':'Fin de partida','所持金':'Dinero'
}}
# Solo atributos visuales o literales ya clasificados por el CLR. Un argumento entre
# corchetes se conserva íntegro, incluso nombre de personaje y variable con espacios.
BRACKETED=re.compile(r'\\(?:[A-Za-z][A-Za-z0-9_]{0,63}|\$L?|[#])\[')
SIMPLE=re.compile(r'\\(?:mappreview|minimappreview2|minimappreview|currentpage|maximumpage|money|currency|map|time|title|subtitle|steps|NP[CLR]?|blink|blspd|blrate|lipspd|lip|[nrtE])(?=$|[^A-Za-z0-9_])|\\[.!|><^+\-\\]')
OTHER=re.compile(r'\r\n|[\r\n]|%\d*\$?[dsif]|\{\d+\}|\{[A-Za-z_]\w{0,32}\}')
UNSAFE=re.compile(r'[\\\[\]{}$<>_@=|^\x60\x00-\x1f]|(?:https?|file|data):|\b[A-Za-z]:[/\\]|\b(?:function|var|const|import|class|eval|goto|switch|script|cmd)\s+[a-zA-Z_]\w*|\b[A-Za-z_]\w*\(|\b\w+[.](?:exe|dll|png|jpg|webp|wav|ogg|json|js|cs|rbr|rbpack)\b',re.I)
WORD=re.compile(r'[A-Za-zぁ-ヿ一-鿿À-ÿ]')
def protected(text):
    """Devuelve tramos intactos; rechaza escapes desconocidos o mal cerrados."""
    parts=[];start=0;i=0
    while i<len(text):
        m=BRACKETED.match(text,i)
        if m:
            end=m.end();depth=1
            while end<len(text) and depth:
                if text[end] in '\r\n':return None
                if text[end]=='[':depth+=1
                elif text[end]==']':depth-=1
                end+=1
                if depth>8 or end-i>512:return None
            if depth:return None
            # Formato de dos argumentos de replaceForFormat y del parser de layout.
            while end<len(text) and text[end]=='[':
                q=end+1;d=1
                while q<len(text) and d:
                    if text[q] in '\r\n':return None
                    if text[q]=='[':d+=1
                    elif text[q]==']':d-=1
                    q+=1
                    if d>8 or q-i>512:return None
                if d:return None
                end=q
        else:
            m=SIMPLE.match(text,i) or OTHER.match(text,i)
            if not m:
                if text[i]=='\\':return None
                i+=1;continue
            end=m.end()
        if i>start:parts.append((True,text[start:i]))
        parts.append((False,text[i:end]));i=end;start=end
    if start<len(text):parts.append((True,text[start:]))
    return parts

def split_text(text):
    head=SPEAKER.match(text)
    prefix=head[0] if head and head[1] else ''
    parts=protected(text[len(prefix):])
    if parts is None:return None
    result=[(False,prefix)] if prefix else []
    for active,t in parts:
        if not active:result.append((False,t));continue
        # Mantener el prefijo de placa tradicional [Nombre] gestionado por el motor.
        m=SPEAKER.match(t)
        if m and m[1]:
            result.append((False,m[0]));t=t[m.end():]
        # Los párrafos largos se segmentan solo en puntuación natural; no se pierde espacio.
        chunks=[t] if len(t)<=320 else re.split(r'(?<=[.!?。！？])(?=\s)',t)
        for ch in chunks:
            if not ch:continue
            before=ch[:len(ch)-len(ch.lstrip())];after=ch[len(ch.rstrip()):]
            if before:result.append((False,before))
            if ch.strip():result.append((True,ch.strip()))
            if after and ch.strip():result.append((False,after))
    return result

def plain_visible(t):
    return 1<len(t)<=800 and bool(WORD.search(t)) and (t.casefold() in LABELS or not UNSAFE.search(t))

def canonical_text(text):
    return re.sub(r'\s+',' ',text.translate(str.maketrans({'“':'"','”':'"','’':"'",'‘':"'"}))).strip()

def expansion_limit(src,minimum,extra=16):
    return max(minimum,len(src)*(4 if JP.search(src) else 2)+extra)

def valid_visible(src,dst):
    if not isinstance(dst,str) or not plain_visible(dst) or UNSAFE.search(dst):return False
    if src.casefold()==dst.casefold():return False
    if len(dst)>expansion_limit(src,45) or re.findall(r'\d+',src)!=re.findall(r'\d+',dst):return False
    if re.search(r'(\b\w+\b)(?:\s+\1){3,}',dst,re.I):return False
    return True

class BakinBank(Bank):
    def segments(self,role,text):
        if role not in ('choice','dialogue','layout','glossary') or not 1<len(text)<=2400:return []
        if text.casefold() in ('no','normal') or not text.strip():return []
        if text in self.outputs and text.casefold() not in LABELS and not self.db.execute('SELECT 1 FROM traduccion WHERE k=?',(self.key(role,text),)).fetchone():return []
        parts=split_text(text)
        if parts is None:return []
        if any(active and UNSAFE.search(t) and t.casefold() not in LABELS for active,t in parts):return []
        return [(role,t) for active,t in parts if active and plain_visible(t) and t.casefold() not in self.names and
          (t.casefold() in LABELS or JP.search(t) or ' ' in t or role in ('layout','glossary') or not re.fullmatch(r'[A-Z][a-z]+',t))]
    def prior(self,role,text):
        k=(role,text)
        if k in self.known:return self.known[k]
        dst=LABELS.get(text.casefold())
        if not dst and text.endswith(':'):
            label=LABELS.get(text[:-1].strip().casefold())
            if label:dst=label+':'
        if dst and valid_visible(text,dst):
            self.stats['dictionary']+=1;self.known[k]=dst;return dst
        row=self.db.execute('SELECT dst FROM traduccion WHERE k=?',(self.key(*k),)).fetchone()
        canonical=canonical_text(text)
        if not row and canonical!=text:row=self.db.execute('SELECT dst FROM traduccion WHERE k=?',(self.key(role,canonical),)).fetchone()
        if not row and role in ('layout','dialogue','glossary') and len(text)>=72 and len(text.split())>=9:
            alternate=('layout',) if role=='dialogue' else ('dialogue',)
            for other in alternate:
                row=self.db.execute('SELECT dst FROM traduccion WHERE k IN (?,?)',(self.key(other,text),self.key(other,canonical))).fetchone()
                if row:break
        if row and valid_visible(text,row[0]):
            self.stats['cached']+=1;self.known[k]=row[0];self.outputs.add(row[0]);return row[0]
        self.known[k]=None
    def infer(self,items):
        items=list(dict.fromkeys(t for t in items if t not in self.rejected and not self.prior(*t)))
        for lang in ('en','ja'):
            batch=[t for t in items if bool(JP.search(t[1]))==(lang=='ja')]
            if not batch:continue
            m,src,dst,eos=self.load(lang)
            def translate(rows,beam):
                return m.translate_batch([src.encode(t,out_type=str)+eos for _,t in rows],beam_size=beam,max_decoding_length=480,no_repeat_ngram_size=3,repetition_penalty=1.10,max_batch_size=6)
            failed=[]
            def accept(item,result):
                source=item[1];v=dst.decode(result.hypotheses[0]).strip()
                if not valid_visible(source,v):return False
                self.stats['translated']+=1;self.known[item]=v;self.outputs.add(v)
                self.db.execute('INSERT OR REPLACE INTO traduccion VALUES (?,?)',(self.key(*item),v))
                canon=canonical_text(source)
                if canon!=source:
                    self.db.execute('INSERT OR IGNORE INTO traduccion VALUES (?,?)',(self.key(item[0],canon),v))
                return True
            for item,res in zip(batch,translate(batch,3)):
                if not accept(item,res):failed.append(item)
            if failed:
                for item,res in zip(failed,translate(failed,1)):
                    if not accept(item,res):self.rejected.add(item);self.stats['rejected']+=1
            self.db.commit()
    def lookup(self,role,text):
        parts=split_text(text);keys=set(self.segments(role,text))
        if not parts or not keys:return text
        out=[]
        for active,t in parts:
            if active and (role,t) in keys:
                dst=self.prior(role,t)
                if not dst:
                    if (role,t) not in self.rejected:return text
                    dst=t
                out.append(dst)
            else:out.append(t)
        v=''.join(out)
        if [t for a,t in protected(text) if not a]!=[t for a,t in (protected(v) or []) if not a]:return text
        if len(v)>expansion_limit(text,50,10) or len(v)>4800:return text
        return v
