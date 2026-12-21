"""Literales de presentación Bakin: traducción y lectura de nombres sin tocar controles."""
import re,json
from pathlib import Path
from memoria import Bank,JP,SPEAKER
from regiones import UI
from calidad_ja import LABELS_JA, literal, quality_reason, candidates, PLACES, area_name, area_value, context_parts, reflow_context, fragment_input, fragment_output, repair_anchors, model_input, retry_input, repair_candidate, dialogue_cache, annotated_names, join_visible, numeric_signature, LINEBREAK,status_label,status_value,truncated_ja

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
 '全画面':'Pantalla completa','メッセージ速度':'Veloc. texto','ゲームオーバー':'Fin de partida','所持金':'Dinero',
 'カメラ上下操作':'Cámara vertical','カメラ左右操作':'Cámara horizontal','通常':'Normal','速い':'Rápido','遅い':'Lento','瞬時':'Instantáneo',
 '記憶する':'Recordar','記憶しない':'No recordar','無効にする':'Desactivar','有効にする':'Activar','自動ダッシュ':'Correr auto.','主人公':'Protagonista','反転':'Invertido','逆':'Invertido','逆転':'Invertido','標準':'Normal','普通':'Normal','最速':'Máximo','最遅':'Mínimo','一瞬':'Instantáneo','記憶':'Recordar','記憶しない':'No recordar','しない':'No','する':'Sí','無効':'Desactivado','有効':'Activado','オン':'Activado','オフ':'Desactivado',
 'コントローラ振動':'Vibración','キーコンフィグ: キーボード':'Teclado','キーコンフィグ：キーボード':'Teclado',
 'キーコンフィグ: ゲームパッド':'Mando','キーコンフィグ：ゲームパッド':'Mando','キーコンフィグ':'Controles','キーボード':'Teclado','ゲームパッド':'Mando',
 'カーソル位置':'Cursor','初期設定に戻す':'Restablecer','初期状態に戻す':'Restablecer','音楽':'Música','効果音':'Efectos',
 '通常攻撃':'Atacar','攻撃':'Ataque','防御':'Defender','防御力':'Defensa','逃げる':'Huir','コマンド':'Comandos','戦闘':'Combate',
 '攻撃力':'Ataque','属性攻撃力':'At. elemental','属性攻撃':'At. elemental','魔力':'Magia','魔法力':'Magia','素早さ':'Agilidad','すばやさ':'Agilidad',
 '命中':'Precisión','命中率':'Precisión','回避':'Evasión','回避率':'Evasión','必殺':'Crítico','必殺率':'Crítico','クリティカル率':'Crítico',
 '会心率':'Crítico','会心':'Crítico','最大hp':'PV máx.','最大mp':'PM máx.','レベル':'Nivel','経験値':'Experiencia','力':'Fuerza','速さ':'Agilidad',
 '所持数':'Cantidad','種別':'Tipo','種類':'Tipo','武器':'Armas','防具':'Armaduras','購入':'Comprar','売却':'Vender','買う':'Comprar','売る':'Vender',
 'なし':'Ninguno','無し':'Ninguno','個数':'Cantidad','装備品':'Equipo','道具':'Objetos','特技':'Habilidades','能力':'Habilidades','給与':'Salario','日給':'Pago diario','給与 日給':'Salario diario:',
 '地図':'Mapa','場所':'Lugar','ファイル':'Archivo','回復':'Curación','耐性':'Resistencia','戦闘不能':'Fuera de combate','状態':'Estado'
},**LABELS_JA,**{'エリア['+place+']へ':'Ir a zona ['+LABELS_JA[place]+']' for place in PLACES}}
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

# Importes expresados en unidades japonesas. Solo cifras explícitas; nunca variables.
MONEY=re.compile(r'(?P<sign>[+＋−-]?)[ \u3000]*(?P<num>[0-9０-９]+)(?P<unit>[万億千]?)円')
DIGITS=str.maketrans('０１２３４５６７８９＋−','0123456789+-')
# Los fragmentos de configuración/estado suelen yuxtaponer un literal y un número.
STRUCT=re.compile(r'([：:]|[（(）)]|[ \u3000]+(?=[+＋−-]?[0-9０-９])|[+＋−-]?[0-9０-９]+(?:[.,．][0-9０-９]+)?(?:[%％])?)')
JP_RUN=re.compile(r'[ぁ-ヿ一-鿿々〆ヶー]+(?:[、。！？…・「」『』　]+[ぁ-ヿ一-鿿々〆ヶー]+)*')
SPANISH=re.compile(r'(?i)\b(?:el|la|los|las|del|de|una|uno|por|para|con|que|no|además|sí|donde|está|hoy)\b|[áéíóúñ¿¡]')
def currency(m):
    value=int(m['num'].translate(DIGITS))*{'':1,'千':1000,'万':10000,'億':100000000}[m['unit']]
    return m['sign'].translate(DIGITS)+f'{value:,}'.replace(',','.')+' yenes'
def visual_chunks(t):
    if not JP.search(t) or t.casefold() in LABELS:return [(True,t)]
    # Se conserva la parte ya localizada de un literal compuesto; no se fuerza OPUS
    # a traducir de nuevo una cláusula española o un valor de estadísticas.
    pieces=[];start=0
    for m in MONEY.finditer(t):
        if m.start()>start:pieces.append((True,t[start:m.start()]))
        prefix=' ' if m.start()>0 and t[m.start()-1] not in '(（ :：　' else ''
        pieces.append((False,prefix+currency(m)));start=m.end()
    if start<len(t):pieces.append((True,t[start:]))
    if not pieces:return [(True,t)]
    out=[]
    for active,chunk in pieces:
        if not active:out.append((False,chunk));continue
        structured=bool(re.search(r'[：:]|[（(）)]|[+＋−-][0-9０-９]',chunk)) or len(chunk)<=20 and bool(re.search(r'[0-9０-９]',chunk))
        if structured:
            for i,v in enumerate(STRUCT.split(chunk)):
                if v:out.append((i%2==0 and bool(JP.search(v)),v.translate(DIGITS).translate(str.maketrans('（）：','():')) if i%2 else v))
        elif JP.search(chunk) and SPANISH.search(chunk) and re.search('[A-Za-zÀ-ÿ]{2,}',chunk):
            # El tramo japonés restante de un texto ya bilingüe se solicita independientemente.
            cursor=0
            for m in JP_RUN.finditer(chunk):
                if m.start()>cursor:out.append((False,chunk[cursor:m.start()]))
                out.append((True,m.group()));cursor=m.end()
            if cursor<len(chunk):out.append((False,chunk[cursor:]))
        else:out.append((True,chunk))
    return out

def split_text(text,role="layout"):
    head=SPEAKER.match(text)
    prefix=head[0] if head and head[1] else ''
    parts=protected(text[len(prefix):])
    if parts is None:return None
    result=[(False,prefix)] if prefix else []
    mixed=bool(JP.search(text[len(prefix):]))
    for active,t in parts:
        if not active:result.append((False,t));continue
        if mixed and not JP.search(t) and re.search('[A-Za-zÀ-ÿ]',t):result.append((False,t));continue
        # Mantener el prefijo de placa tradicional [Nombre] gestionado por el motor.
        m=SPEAKER.match(t)
        if m and m[1]:
            result.append((False,m[0]));t=t[m.end():]
        # Los párrafos largos se segmentan solo en puntuación natural; no se pierde espacio.
        chunks=[t] if len(t)<=320 else re.split(r'(?<=[.!?。！？])(?=\s)',t)
        for ch in chunks:
            if not ch:continue
            for active,part in ([(True,ch)] if role=="dialogue" and JP.search(ch) and len(ch.strip())>=9 and not MONEY.search(ch) and not (SPANISH.search(ch) and re.search(r"[A-Za-zÀ-ÿ]{2,}",ch)) else visual_chunks(ch)):
                if not active:result.append((False,part));continue
                before=part[:len(part)-len(part.lstrip())];after=part[len(part.rstrip()):]
                if before:result.append((False,before))
                if part.strip():result.append((True,part.strip()))
                if after and part.strip():result.append((False,after))
    return result

def plain_visible(t):
    return 0<len(t)<=800 and (len(t)>1 or t.casefold() in LABELS) and bool(WORD.search(t)) and (t.casefold() in LABELS or not UNSAFE.search(t))

def canonical_text(text):
    return re.sub(r'\s+',' ',text.translate(str.maketrans({'“':'"','”':'"','’':"'",'‘':"'"}))).strip()

def expansion_limit(src,minimum,extra=16):
    return max(minimum,len(src)*(4 if JP.search(src) else 2)+extra)

def valid_visible(src,dst):
    if isinstance(dst,str) and (literal(src)==dst or literal(src,"choice")==dst):return True
    if not isinstance(dst,str) or not plain_visible(dst) or UNSAFE.search(dst) or quality_reason(src,dst):return False
    if src.casefold()==dst.casefold() or JP.search(dst):return False
    if len(dst)>expansion_limit(src,45) or numeric_signature(src)!=numeric_signature(dst):return False
    if re.search(r'(\b\w+\b)(?:\s+\1){3,}',dst,re.I):return False
    return True

_reader=None
_kanji=None
# Lecturas de apellidos documentadas, no identidades del juego. Las grafías
# infrecuentes no siempre figuran en IPADIC.
_SURNAMES={'矢葺':'ヤブキ'}
def kanji_reading(text):
    global _kanji
    if _kanji is None:
        try:_kanji=json.loads(Path(__file__).with_name('bakin_kanji.json').read_text('utf8'))
        except (OSError,ValueError):_kanji={}
    return ''.join(_kanji.get(c,c) for c in text)
# En placas/encabezados, la edad no forma parte del nombre.
NAME_AGE=re.compile(r'([ぁ-ヿ一-鿿々〆ヶー・]+[ 　]+[ぁ-ヿ一-鿿々〆ヶー・]+)[ 　]*[（(][ 　]*([0-9０-９]{1,3})[ 　]*[）)]')
def name_age(text):return NAME_AGE.fullmatch(text.strip())
def presentation_role(role,text):
    if role=="layout" and name_age(text):return "name"
    if role=="layout" and JP.search(text) and (len(text)>=28 and bool(list(annotated_names(text))) or len(text)>=16 and len(LINEBREAK.split(text))>1):return "dialogue"
    return role
def romaji(text):
    global _reader
    if not JP.search(text):return text
    age=name_age(text)
    if age:
        name=romaji(age[1])
        if not JP.search(name):return name+' ('+age[2].translate(DIGITS)+')'
        return text
    if text.strip()=='主人公':return 'Protagonista'
    annotated=list(annotated_names(text.strip()))
    if len(annotated)==1 and annotated[0][0].group()==text.strip():return annotated[0][1]
    if not re.fullmatch(r"[ぁ-ヿ一-鿿A-Za-zÀ-ÿ ・･　ー.'’\-]{1,80}",text):return text
    try:
        import fugashi,ipadic,jaconv
        if _reader is None:_reader=fugashi.GenericTagger(ipadic.MECAB_ARGS)
        # Mantener separadores y orden del nombre. Conservar la grafía si no hay lectura.
        def word(s):
            out=[]
            if s in _SURNAMES:
                return jaconv.kata2alphabet(_SURNAMES[s]).capitalize()
            for surname,read in _SURNAMES.items():
                # Recuperar también una placa que ya perdió el primer kanji.
                for n in range(1,len(surname)):
                    if s.endswith(surname[n:]) and s[:-len(surname[n:])].casefold()==jaconv.kata2alphabet(jaconv.hira2kata(kanji_reading(surname[:n]))).casefold():
                        return jaconv.kata2alphabet(read).capitalize()
            for w in _reader(s):
                surface=w.surface;feature=tuple(w.feature)
                reading=feature[7] if len(feature)>7 and feature[7]!='*' else kanji_reading(surface)
                term=jaconv.kata2alphabet(jaconv.hira2kata(reading))
                term=re.sub(r'([aeiou])ー',r'\1\1',term)
                out.append(term)
            value=''.join(out)
            if not value:return s
            return value[:1].upper()+value[1:]
        result=''.join(word(x) if JP.search(x) else x for x in re.split(r'([ ・･　]+)',text))
        return text if JP.search(result) else result
    except Exception:return text

class BakinBank(Bank):
    def segments(self,role,text):
        role=presentation_role(role,text)
        if literal(text,role):return [(role,text)]
        area=area_name(text,role)
        if area:return [(role,area)]
        label=status_label(text,role)
        if label:return [(role,label)]
        if role=='name':return [(role,text)] if 0<len(text)<=80 and JP.search(text) else []
        if role not in ('choice','dialogue','layout','glossary') or not 0<len(text)<=2400:return []
        if text.casefold() in ('no','normal') or not text.strip():return []
        if not JP.search(text) and text in self.outputs and text.casefold() not in LABELS and not self.db.execute('SELECT 1 FROM traduccion WHERE k=?',(self.key(role,text),)).fetchone():return []
        parts=split_text(text,role)
        if parts is None:return []
        parts=list(context_parts(parts,role))
        self.remember_context(role,parts)
        if any(active and UNSAFE.search(t) and t.casefold() not in LABELS for active,_,t in parts):return []
        return [(role,t) for active,_,t in parts if active and plain_visible(t) and t.casefold() not in self.names and
          (t.casefold() in LABELS or JP.search(t) or ' ' in t or role in ('layout','glossary') or not re.fullmatch(r'[A-Z][a-z]+',t))]
    def prior(self,role,text):
        k=(role,text)
        if k in self.known:return self.known[k]
        if role=='name':
            dst=romaji(text);self.known[k]=dst if dst!=text else None
            if dst!=text:
                self.stats['romanized']=self.stats.get('romanized',0)+1
                if not JP.search(dst):self.db.execute('INSERT OR REPLACE INTO traduccion VALUES (?,?)',(self.key(*k),dst));self.db.commit()
                else:self.stats['name_unresolved']=self.stats.get('name_unresolved',0)+1
                return dst
            self.stats['name_unresolved']=self.stats.get('name_unresolved',0)+1
            return None
        dst=literal(text,role) or LABELS.get(text.casefold())
        if not dst and text.endswith(':'):
            label=LABELS.get(text[:-1].strip().casefold())
            if label:dst=label+':'
        if dst and (literal(text,role)==dst or valid_visible(text,dst)):
            self.stats['dictionary']+=1;self.known[k]=dst;return dst
        row=self.db.execute('SELECT dst FROM traduccion WHERE k=?',(self.key(*k),)).fetchone()
        canonical=canonical_text(text)
        if not row and canonical!=text:row=self.db.execute('SELECT dst FROM traduccion WHERE k=?',(self.key(role,canonical),)).fetchone()
        if not row and role in ('layout','dialogue','glossary','choice') and not dialogue_cache(role,text) and (JP.search(text) or len(text)>=72 and len(text.split())>=9):
            alternate=tuple(r for r in ('layout','glossary','choice','dialogue') if r!=role) if JP.search(text) else (('layout',) if role=='dialogue' else ('dialogue',))
            for other in alternate:
                row=self.db.execute('SELECT dst FROM traduccion WHERE k IN (?,?)',(self.key(other,text),self.key(other,canonical))).fetchone()
                if row:break
        if row and valid_visible(text,row[0]) and not quality_reason(text,row[0],role):
            self.stats['cached']+=1;self.known[k]=row[0];self.outputs.add(row[0]);return row[0]
        self.known[k]=None
    def infer(self,items):
        items=list(dict.fromkeys(t for t in items if t not in self.rejected and not self.prior(*t) and t[0]!="name"))
        for lang in ('en','ja'):
            batch=[t for t in items if bool(JP.search(t[1]))==(lang=='ja')]
            if not batch:continue
            m,src,dst,eos=self.load(lang)
            def translate(rows,beam,alt=False):
                return m.translate_batch([src.encode((retry_input(t,r) if alt else model_input(t,r)) if lang=="ja" else t,out_type=str)+eos for r,t in rows],beam_size=beam,num_hypotheses=min(beam,4),max_decoding_length=480,no_repeat_ngram_size=3,repetition_penalty=1.10,max_batch_size=6)
            failed=[]
            def accept(item,result,alias=False):
                source=item[1];v=candidates(source,(repair_candidate(source,dst.decode(h).strip(),item[0],alias) if lang=="ja" else dst.decode(h).strip() for h in result.hypotheses),valid_visible,item[0])
                if not v:return False
                self.stats['translated']+=1;self.known[item]=v;self.outputs.add(v)
                self.db.execute('INSERT OR REPLACE INTO traduccion VALUES (?,?)',(self.key(*item),v))
                canon=canonical_text(source)
                if canon!=source:
                    self.db.execute('INSERT OR IGNORE INTO traduccion VALUES (?,?)',(self.key(item[0],canon),v))
                return True
            for item,res in zip(batch,translate(batch,3)):
                if not accept(item,res):failed.append(item)
            if failed:
                remaining=[]
                for item,res in zip(failed,translate(failed,4 if lang=="ja" else 1,True)):
                    if not accept(item,res,True):remaining.append(item)
                if lang=="ja" and remaining:
                    for item,res in zip(remaining,translate(remaining,1)):
                        if not accept(item,res):
                            value=self.recover(item,valid_visible)
                            if value:self.save_recovery(item,value)
                            else:self.rejected.add(item);self.stats['rejected']+=1
                else:
                    for item in remaining:self.rejected.add(item);self.stats['rejected']+=1
            self.db.commit()
    def lookup(self,role,text):
        role=presentation_role(role,text)
        fixed=literal(text,role)
        if fixed:return self.prior(role,text) or fixed
        area=area_name(text,role)
        if area:return area_value(text,self.prior(role,area))
        label=status_label(text,role)
        if label:return status_value(text,self.prior(role,label),role)
        if role=='name':return self.prior(role,text) or text
        parts=split_text(text,role);keys=set(self.segments(role,text))
        if not parts:return text
        parts=list(context_parts(parts,role))
        if any(active and UNSAFE.search(t) and t.casefold() not in LABELS for active,_,t in parts):return text
        if not keys and not MONEY.search(text):return text
        out=[]
        for active,original,t in parts:
            if active and (role,t) in keys:
                dst=self.prior(role,t)
                if not dst:
                    if (role,t) not in self.rejected:return text
                    out.append(original);continue
                localized=reflow_context(original,t,dst)
                if localized is None:return text
                out.append(localized)
            else:out.append(original)
        v=join_visible(out)
        if JP.search(text) and '主人公' in text:v=re.sub(r'(?<=Protagonista)(?=[¿¡A-Za-zÀ-ÿ])',', ',v)
        if [t for a,t in protected(text) if not a]!=[t for a,t in (protected(v) or []) if not a]:return text
        if len(v)>expansion_limit(text,50,10) or len(v)>4800 or truncated_ja(text,v,role):return text
        return v
