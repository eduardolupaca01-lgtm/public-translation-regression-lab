"""Calidad ja->es compartida. Solo literales de presentación, nunca identificadores."""
import re
import unicodedata

JP = re.compile(r'[\u3041-\u30ff\u3400-\u9fff\uf900-\ufaff\uff66-\uff9f\U00020000-\U000323af々〆]')
# Equivalencias de interfaz independientes del juego y modelo.
LABELS_JA = {
    '通常':'Normal', '標準':'Normal', '反転':'Invertido', '速い':'Rápido', '遅い':'Lento',
    '瞬時':'Instantáneo', '記憶する':'Recordar', '記憶しない':'No recordar',
    '無効にする':'Desactivar', '有効にする':'Activar', '無効':'Desactivado', '有効':'Activado',
    '朝':'Mañana', '昼':'Día', '夕方':'Atardecer', '夜':'Noche', '深夜':'Madrugada',
    '会社':'Empresa', '平原':'Llanura', '森':'Bosque', '洞窟':'Cueva', '砂漠':'Desierto',
    '山':'Montaña', '町':'Pueblo', '村':'Aldea', '港':'Puerto',
    'はじめから':'Nueva partida', '続きから':'Continuar', 'コンフィグ':'Configuración',
    '設定':'Configuración', 'はい':'Sí', 'いいえ':'No', 'キャンセル':'Cancelar',
    '戻る':'Volver', 'セーブ':'Guardar', 'ロード':'Cargar', '決定':'Aceptar',
    'ゲームを終了する':'Salir del juego', 'ゲームをおわる':'Salir del juego',
    '所持数':'Cantidad', '種別':'Tipo', '通常攻撃':'Atacar', '防御':'Defender',
    '攻撃力':'Ataque', '防御力':'Defensa', '魔力':'Magia', '素早さ':'Agilidad',
    '命中率':'Precisión', '回避率':'Evasión', '必殺率':'Crítico',
    'アイテム':'Objetos', '装備':'Equipo', 'スキル':'Habilidades',
    'ステータス':'Estado', 'クエスト':'Misión', '状況':'Situación', '進行度':'Progreso', '回数':'Número de veces', '人数':'Número de personas', '年齢':'Edad', '合計':'Total', '成功回数':'Éxitos', '失敗回数':'Fallos', 'コマンド':'Comandos', '購入':'Comprar', '売却':'Vender',
    '火':'Fuego', '水':'Agua', '風':'Viento', '土':'Tierra', '光':'Luz', '闇':'Oscuridad',
    '毒':'Veneno', '麻痺':'Parálisis', '睡眠':'Sueño', '混乱':'Confusión', '死亡':'Muerte',
    '戦闘不能':'Fuera de combate', '回復':'Curación', '耐性':'Resistencia', '弱点':'Debilidad',
    '公式ホームページ':'Página web oficial', '公式サイト':'Sitio web oficial',
    '主人公':'Protagonista', '侵食':'Erosión', '浸食':'Erosión', '侵蝕':'Erosión',
}
# Términos nominales de interfaz compositivos. Los compuestos conocidos
# se forman por significado, nunca a partir de identificadores de un juego.
_PROGRESS_NOUNS={'探索':'exploración','研究':'investigación','訓練':'entrenamiento',
    '成長':'crecimiento','催淫':'excitación','催眠':'hipnosis'}
LABELS_JA.update({term+'進行度':'Avance de '+noun for term,noun in _PROGRESS_NOUNS.items()})
# Verbos ambiguos: como opción, no como texto narrativo ni nombre.
CHOICE_JA={'やめる':'Cancelar','止める':'Cancelar','買う':'Comprar','売る':'Vender','逃げる':'Huir'}
AREA = re.compile(r'エリア\[([^\[\]\\\r\n]{1,24})\]へ')
PLACES = ('平原','森','洞窟','砂漠','山','町','村','港')

# Los contadores de pantalla forman un literal numérico, no dos frases.
COUNTERS_JA={'回':('vez','veces'),'人':('persona','personas'),'個':('unidad','unidades'),
    '枚':('unidad','unidades'),'本':('unidad','unidades'),'匹':('individuo','individuos'),
    '件':('caso','casos'),'日':('día','días'),'時間':('hora','horas'),'分':('minuto','minutos'),
    '秒':('segundo','segundos'),'歳':('año','años'),'才':('año','años'),'階':('piso','pisos')}
COUNTER_RE=re.compile(r'([+-]?[0-9０-９]+)[ 　]*('+'|'.join(sorted(COUNTERS_JA,key=len,reverse=True))+r')')
def numeric_signature(text):
    return [unicodedata.normalize('NFKC',x) for x in re.findall(r'\d+',text)]
def counter_value(text):
    m=COUNTER_RE.fullmatch(text.strip())
    if not m:return None
    num=unicodedata.normalize('NFKC',m[1]);unit=COUNTERS_JA[m[2]][0 if abs(int(num))==1 else 1]
    return num+' '+unit

STATUS_RE=re.compile(r'([ぁ-ヿ一-鿿々〆ヶー・][ぁ-ヿ一-鿿々〆ヶー・ 　]{1,39})[ 　]*[:：][ 　]*([+-]?[0-9０-９]+(?:[.,．，][0-9０-９]+)?[%％]?)')
def status_label(text,role):
    if role not in ('choice','layout','glossary'):return None
    m=STATUS_RE.fullmatch(text.strip())
    return m[1].rstrip() if m else None

def status_value(text,translated,role):
    m=STATUS_RE.fullmatch(text.strip()) if status_label(text,role) else None
    if not m or not translated or JP.search(translated) or re.search(r'[\\\[\]{}<>%$@=|\r\n]',translated):return text
    return text[:len(text)-len(text.lstrip())]+translated.strip().rstrip(':')+': '+unicodedata.normalize('NFKC',m[2])+text[len(text.rstrip()):]

def area_name(text,role):
    if role not in ('choice','layout','glossary'):return None
    m=AREA.fullmatch(text.strip())
    if m and re.fullmatch(r'[ぁ-ヿ一-鿿々〆ヶー・ 　]{1,24}',m[1]):return m[1]
    return None

def area_value(text,translated):
    if not translated or JP.search(translated) or re.search(r'[\\\[\]{}<>%$@=|\r\n]',translated):return text
    return 'Ir a zona ['+translated+']'
# Los corchetes SOLO se permiten en esta gramática de pantalla, nunca en códigos.
def literal(text, role=''):
    if not isinstance(text,str) or role=='name':return None
    s=text.strip()
    if not JP.search(s):return None
    normalized=unicodedata.normalize('NFKC',s)
    v=counter_value(normalized) or LABELS_JA.get(normalized)
    if not v and role in ('choice','layout','glossary','legacy'):v=CHOICE_JA.get(normalized)
    if not v and role in ('choice','layout','glossary','legacy'):
        m=re.fullmatch(r'([^:：]+)\s*[:：]\s*([+-]?[0-9]+(?:[.,][0-9]+)?%?)',normalized)
        if m and m[1].strip() in LABELS_JA:v=LABELS_JA[m[1].strip()]+': '+m[2]
    if not v and role in ('choice','layout','glossary'):
        m=AREA.fullmatch(normalized)
        if m and m[1] in PLACES:v='Ir a zona ['+LABELS_JA[m[1]]+']'
    if not v and re.search(r'\b(?:Lv|HP|MP)\s*[0-9０-９]+',s,re.I) and not re.search(r'[\\\[\]{}<>%$@=|]',s):
        runs=list(re.finditer(r'[ぁ-ヿ一-鿿々〆ヶー]+',s))
        if runs and all(m.group() in LABELS_JA for m in runs):
            v=re.sub(r'[ぁ-ヿ一-鿿々〆ヶー]+',lambda m:LABELS_JA[m.group()],s)
    return text[:len(text)-len(text.lstrip())]+v+text[len(text.rstrip()):] if v else None

# Control de cobertura: impedir que una frase extensa se convierta en un saludo
# u otra respuesta mínima. No inferir equivalencia semántica por longitud sola.
# Se ignoran los argumentos de comandos y los marcadores de presentación.
_COVER_CONTROL=re.compile(r'\\[A-Za-z]{1,12}\[[^\]\r\n]{0,120}\]|\\[A-Za-z]|<[^<>\r\n]{1,120}>|\{[^{}\r\n]{1,120}\}')
_COVER_SHORT=re.compile(r'^(?:hola|s[ií]|no|gracias|adi[oó]s|vale|bien|buenos d[ií]as|buenas (?:tardes|noches))$',re.I)
def truncated_ja(src,dst,role=''):
    if role=='name' or not isinstance(dst,str):return False
    raw=_COVER_CONTROL.sub('',src)
    target=_COVER_CONTROL.sub('',dst)
    count=len(JP.findall(raw))-len(JP.findall(target))
    words=re.findall(r'[A-Za-zÀ-ÖØ-öø-ÿ]+',target)
    greeting=' '.join(words)
    return (count>=12 and bool(_COVER_SHORT.fullmatch(greeting))
            or count>=18 and len(words)<=2
            or count>=32 and len(words)<=3
            or count>=52 and len(words)<=5)

def quality_reason(src,dst,role=''):
    if not isinstance(dst,str) or not JP.search(src) or role=='name':return None
    if JP.search(dst):return 'IA_QUALITY_JAPANESE_RESIDUAL'
    if truncated_ja(src,dst,role):return 'IA_QUALITY_JA_TRUNCATED'
    if STAGE_ONLY.fullmatch(dst) and not STAGE_JA.search(src):return 'IA_QUALITY_JA_STAGE_CHAIN'
    if re.search(r'\bD[uú]nedain\b',dst,re.I) and not re.search(r'ド[ゥウュ]ー?ネダ[イィ]ン|D[uú]nedain',src,re.I):return 'IA_QUALITY_JA_INVENTED_ENTITY'
    for anchor,*required in ANCHORS:
        if anchor.search(src) and not all(pattern.search(dst) for pattern in required):return 'IA_QUALITY_JA_MISSING_ANCHOR'
    if role in ('dialogue','legacy') and any(not re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',dst,re.I) for _,name,_ in annotated_names(src)):return 'IA_QUALITY_JA_NAME_READING'
    expected=literal(src,role)
    if expected and expected.strip().casefold()!=dst.strip().casefold():return 'IA_QUALITY_JA_LITERAL'
    if re.fullmatch(r'[\s(（\[]*(?:risas?|aplausos?|jajaja)[\s.!…）)\]]*',dst,re.I) and not re.search(r'笑|拍手|喝采|パチパチ|ぱちぱち|ハハ|フフ|へへ|[wｗ]{2,}',src):
        return 'IA_QUALITY_JA_NOISE'
    # Frases cortas de interfaz no deben convertirse en oraciones largas.
    if role in ('layout','glossary','choice') and len(src.strip())<=8 and len(dst.split())>8:
        return 'IA_QUALITY_JA_LABEL_LENGTH'
    return None

def candidates(src, decoded, validator, role=''):
    """Primera hipótesis válida; no elimina palabras ni inventa traducción."""
    for value in decoded:
        if validator(src,value) and not quality_reason(src,value,role):return value
    return None

# Los saltos visuales japoneses pueden cortar una oración entre sujeto y verbo.
# Nunca unir mensajes independientes ni atravesar comandos, páginas o etiquetas.
LINEBREAK = re.compile(r'\r\n|\r|\n|\\n(?![A-Za-z\[])')
ENDS_SENTENCE = re.compile(r'[。！？!?…．.]\s*[」』）】]*$')
INCOMPLETE = re.compile(r'(?:では|には|とは|へは|から|ので|けれど|けど|ため|より|まで|ながら|が|を|に|へ|と|や|の|も|は|て|し|、)$')
JP_UNSAFE = re.compile(r'[\\\[\]{}<>\x00-\x1f%$@=|^]')
def fragment_input(text,role='dialogue'):
    """Añade cierre sintáctico al modelo, no al texto del juego."""
    if role not in ('dialogue','legacy') or not isinstance(text,str):return text
    q=text.strip()
    if len(q)<8 or not JP.search(q) or len(q)>800 or JP_UNSAFE.search(q) or ENDS_SENTENCE.search(q):return text
    # No convertir etiquetas o nombres cortos en frases; completar narración,
    # incluso cuando el verbo final no lleva puntuación en el juego.
    if len(q)<12 and not INCOMPLETE.search(q):return text
    return q.rstrip('、')+'。'

def fragment_output(src,dst,role='dialogue'):
    if not isinstance(dst,str):return dst
    if fragment_input(src,role)!=src and not ENDS_SENTENCE.search(src.strip()):
        value=re.sub(r'(?<!\.)\.$','',dst.strip())
        return value.rstrip(',')+',' if src.rstrip().endswith('、') else value
    return dst

def can_join(left,right):
    return (len(left.strip())>=5 and len(right.strip())>=3 and bool(JP.search(left)) and bool(JP.search(right))
       and not ENDS_SENTENCE.search(left.strip()) and not JP_UNSAFE.search(left) and not JP_UNSAFE.search(right)
       and not re.search(r'[A-Za-z]{3,}\s+[A-Za-z]{3,}',left+right)
       and not left.rstrip().endswith(('」','』','】')) and (not right.lstrip().startswith(('「','『','【')) or bool(INCOMPLETE.search(left.strip()))))

def context_parts(parts,role):
    """Elemento (activo, original, entrada); no cruzar comandos ni páginas."""
    parts=[(active,src) for active,src in parts if src];i=0
    while i<len(parts):
        active,src=parts[i];j=i;key=src
        if active and role=='dialogue':
            while j+2<len(parts):
                at=j+1;marks=[]
                while at<len(parts) and not parts[at][0]:
                    marks.append(parts[at][1]);at+=1
                separator=''.join(marks)
                if at>=len(parts) or not re.fullmatch(r'[ \t　]*(?:\r\n|\r|\n|\\n)[ \t　]*',separator):break
                if not can_join(parts[j][1],parts[at][1]) or len(key)+len(parts[at][1])>600:break
                src+=separator+parts[at][1];key+=" "+parts[at][1];j=at
        yield active,src,key
        i=j+1

def join_visible(parts):
    """Un salto codificado necesita un límite antes de texto latino. No tocar
    escapes desconocidos, identificadores ni contenidos de argumentos."""
    parts=list(parts);out=[]
    for i,part in enumerate(parts):
        out.append(part)
        if part==r'\n' and i+1<len(parts) and re.match(r'[A-Za-z0-9_]',parts[i+1]):out.append(' ')
    return ''.join(out)

def context_input(text,role='legacy'):
    """Ruta de los workers clásicos cuando reciben un bloque entero."""
    if role not in ('dialogue','legacy') or not isinstance(text,str) or len(text)>600:return text
    parts=LINEBREAK.split(text)
    if len(parts)>=2 and all(can_join(a,b) for a,b in zip(parts,parts[1:])):
        return ' '.join(p.strip() for p in parts)
    return text

def reflow_context(src,key,dst):
    """Recoloca cada salto visual original en un límite de palabra proporcional."""
    if src==key:return dst
    if not dst or JP.search(dst) or '\r' in dst or '\n' in dst:return None
    marks=LINEBREAK.findall(src);lines=LINEBREAK.split(src)
    if not marks:return dst
    words=dst.split()
    if len(words)<len(lines):return None
    weights=[max(1,len(line.strip())) for line in lines]
    total=sum(weights);whole=len(' '.join(words));cumulative=0;at=0;out=[]
    offsets=[0]
    for w in words:offsets.append(offsets[-1]+len(w)+1)
    for i,mark in enumerate(marks):
        cumulative+=weights[i];target=whole*cumulative/total
        limit=len(words)-(len(lines)-i-1)
        cut=min(range(at+1,limit+1),key=lambda n:abs(offsets[n]-target))
        out.extend((' '.join(words[at:cut]),mark));at=cut
    out.append(' '.join(words[at:]));return join_visible(out)

# Controla omisiones de contenido inequívoco y cadenas de acotaciones alucinadas.
# No pretende comprobar toda la semántica de una traducción.
STAGE = re.compile(r'(?:risas?|aplausos?|ovaci[oó]n|jajaja|ja ja ja|m[uú]sica|silencio)',re.I)
STAGE_ONLY = re.compile(r'^[\s(\[（【「『]*(?:(?:risas?|aplausos?|ovaci[oó]n|jajaja|ja ja ja|m[uú]sica|silencio)[\s.!…()\[\]（）【】「」『』,;:-]*)+$',re.I)
STAGE_JA = re.compile(r'笑|わら|拍手|喝采|パチパチ|ぱちぱち|ハハ|フフ|へへ|ふふ|はは|ハッ|フッ|[wｗ]{2,}|音楽|無音|沈黙|静寂')
ANCHORS = (
    (re.compile(r'公式(?:の)?(?:ホームページ|ウェブサイト|サイト)'), re.compile(r'oficial',re.I), re.compile(r'p[aá]gina|sitio|web|portal',re.I)),
    (re.compile(r'進行度'), re.compile(r'progres|avance|grado|nivel',re.I)),
    (re.compile(r'怪異の手にかかる'), re.compile(r'sobrenatural|monstru|criatura|entidad|aparici[oó]n|esp[ií]ritu',re.I)),
    (re.compile(r'上昇(?:します|する|した|して|しない)'), re.compile(r'aument|sub[ei]|increment|crec|elev|ascend|alza',re.I)),
    (re.compile(r'近しい関係|親しい関係|親密な関係'), re.compile(r'cercan|relaci[oó]n|v[ií]nculo|estrech|intim|pr[oó]xim|allegad',re.I)),
)
def target_noise(dst):
    return isinstance(dst,str) and (bool(STAGE_ONLY.fullmatch(dst)) or bool(re.search(r'\bD[uú]nedain\b',dst,re.I)))

# Si el modelo ya tradujo «página/sitio» pero omitió 公式, recuperamos el
# modificador inequívoco del original. No añadimos sujetos ni información nueva.
WEB_NOUN = re.compile(r'\b(?:p[aá]ginas?(?:\s+(?:de inicio|web|principal(?:es)?))?|sitios?(?:\s+web)?|portal(?:es)?|webs?)\b',re.I)
def repair_anchors(src,dst):
    if not isinstance(dst,str) or JP.search(dst):return dst
    if len(ANCHORS[0][0].findall(src))==1 and not re.search(r'\boficial(?:es)?\b',dst,re.I):
        # Solo un referente de web: no adivinar cuál si hay varios.
        matches=list(WEB_NOUN.finditer(dst))
        if len(matches)==1:
            m=matches[0];word=m.group()
            plural=bool(re.match(r'(?:p[aá]ginas|sitios|portales|webs)\b',word,re.I))
            return dst[:m.end()]+(' oficiales' if plural else ' oficial')+dst[m.end():]
    return dst

# Lectura explícita en el texto: no confundir paréntesis de furigana con UI.
READING = re.compile(r'([一-鿿々]{1,12})[ 　]*[（(][ 　]*([ぁ-ゖァ-ヺー]{1,20})[ 　]*[）)](?:(?:[ 　]+|(?=[ァ-ヺー]{2,16}["”」』]))([ァ-ヺー]{2,16}))?')
_KANA_ROWS = (
    ('あいうえお','a i u e o'),('かきくけこ','ka ki ku ke ko'),('がぎぐげご','ga gi gu ge go'),
    ('さしすせそ','sa shi su se so'),('ざじずぜぞ','za ji zu ze zo'),('たちつてと','ta chi tsu te to'),
    ('だぢづでど','da ji zu de do'),('なにぬねの','na ni nu ne no'),('はひふへほ','ha hi fu he ho'),
    ('ばびぶべぼ','ba bi bu be bo'),('ぱぴぷぺぽ','pa pi pu pe po'),('まみむめも','ma mi mu me mo'),
    ('やゆよ','ya yu yo'),('らりるれろ','ra ri ru re ro'),('わをん','wa o n'),
    ('ぁぃぅぇぉ','a i u e o'),('ゔ','vu'))
_KANA = {k:v for ks,vs in _KANA_ROWS for k,v in zip(ks,vs.split())}
def kana_romaji(s):
    s=''.join(chr(ord(c)-96) if 'ァ'<=c<='ヶ' else c for c in s)
    out=[];geminate=False;i=0
    while i<len(s):
        c=s[i];i+=1
        if c=='っ':geminate=True;continue
        if c=='ー':
            if not out or out[-1][-1:] not in 'aeiou':return None
            out.append(out[-1][-1]);continue
        v=_KANA.get(c)
        if not v:return None
        if i<len(s) and s[i] in 'ゃゅょ' and v.endswith('i'):
            end={'ゃ':'a','ゅ':'u','ょ':'o'}[s[i]];i+=1
            v=(v[:-1] if v in ('shi','chi','ji') else v[:-1]+'y')+end
        if geminate:
            v=('t' if v.startswith('ch') else v[0])+v;geminate=False
        out.append(v)
    return ''.join(out).capitalize() if out and not geminate else None

def annotated_names(text):
    for m in READING.finditer(text):
        surname=kana_romaji(m[2]);given=kana_romaji(m[3]) if m[3] else None
        if surname and (not m[3] or given):
            yield m,surname+(' '+given if given else ''),given

def model_names(text,alias=False):
    for m,name,given in reversed(list(annotated_names(text))):
        replacement=name.split(' ')[0] if alias and given else name
        text=text[:m.start()]+replacement+text[m.end():]
    return text

def repair_names(src,dst,alias=False):
    # La lectura del autor, no una suposición de OPUS, tiene prioridad.
    for mark,name,given in annotated_names(src):
        full=re.compile(r'(?<!\w)'+re.escape(name)+r'(?!\w)',re.I)
        if not full.search(dst) and given:
            if alias:
                found=list(re.finditer(r'(?<!\w)'+re.escape(name.split(' ')[0])+r'(?!\w)',dst,re.I))
            else:
                found=list(re.finditer(r'(?<!\w)'+re.escape(given)+r'(?!\w)',dst,re.I))
            if len(found)==1:
                m=found[0];at=m.start()
                if not alias:
                    prior=re.search(r'([A-Z][a-z]+)\s+$',dst[:at])
                    if prior:
                        from difflib import SequenceMatcher
                        if SequenceMatcher(None,prior[1].casefold(),name.split(' ')[0].casefold()).ratio()>=0.55:at=prior.start()
                dst=dst[:at]+name+dst[m.end():]
        # Conservar comillas explícitas de un nombre anotado sin inventar otras.
        if mark.start()>0 and mark.end()<len(src) and src[mark.start()-1]==src[mark.end()]=='"' and '"' not in dst:
            found=list(full.finditer(dst))
            if len(found)==1:
                m=found[0];dst=dst[:m.start()]+'"'+name+'"'+dst[m.end():]
    return dst

def dialogue_cache(role,text):
    return role=='dialogue' and bool(JP.search(text)) and (len(text.strip())>=12 or fragment_input(text,role)!=text)

def model_input(text,role):
    if JP_UNSAFE.search(text):return text
    if role not in ('dialogue','legacy'):
        normalized=unicodedata.normalize('NFKC',text)
        # Los compuestos de indicadores suelen omitir la partícula posesiva.
        # OPUS interpreta el compuesto unido como «periodo» o «procedimiento».
        if role in ('layout','glossary','choice') and re.fullmatch(r'[ぁ-ヿ一-鿿々〆ヶー・]{1,35}進行度',normalized) and not normalized.endswith('の進行度'):
            normalized=normalized[:-3]+'の進行度'
        return normalized
    source=fragment_input(text,role)
    # Normalización lingüística de compuestos y de un modismo de fantasía,
    # sólo en narración; nunca sustituir valores ni comandos.
    if len(source)>=12 and not JP_UNSAFE.search(source):
        source=re.sub(r'(?<=[一-鿿])進行度', 'の進行度',source)
        source=source.replace('怪異の手にかかる','超自然的な存在に襲われる').replace('クエスト','任務')
    return model_names(source)

def retry_input(text,role):
    # Cambiar únicamente separadores japoneses, nunca espacios de nombres latinos.
    if role not in ('dialogue','legacy') or JP_UNSAFE.search(text):return text
    prepared=model_names(text,True)
    compact=re.sub(r'(?<=[ぁ-ヿ一-鿿々）]) +(?=[ぁ-ヿ一-鿿々「（])','',prepared)
    return model_input(compact,role)

def repair_candidate(src,value,role,alias=False):
    value=fragment_output(src,repair_names(src,repair_anchors(src,value),alias),role)
    if role in ('layout','glossary','choice') and re.fullmatch(r'[ぁ-ヿ一-鿿々〆ヶー・]{1,35}進行度',src) and isinstance(value,str):
        # Etiquetas nominales compactas: conservar el referente y el grado.
        value=re.sub(r'^(?:el |la )?(?:progreso|avance) (?:de la |del |de los |de las |de )','Avance de ',value.strip(),flags=re.I)
        value=value.rstrip('.')
    return value

def recovery_inputs(text,role):
    """Variantes lingüísticas acotadas; nunca debilitar las comprobaciones."""
    if JP_UNSAFE.search(text):return []
    raw=model_names(text) if role in ('dialogue','legacy') else text
    normalized=unicodedata.normalize('NFKC',raw)
    compact=re.sub(r'(?<=[ぁ-ヿ一-鿿々]) +(?=[ぁ-ヿ一-鿿々])','',normalized)
    seen={model_input(text,role),retry_input(text,role)}
    out=[]
    for value in (raw,normalized,compact):
        if value and value not in seen:seen.add(value);out.append(value)
    return out[:2]

def fallback_clauses(text):
    """Separar únicamente cláusulas naturales, fuera de comillas/paréntesis.
    No publicar una oración incompleta como una traducción completa."""
    if JP_UNSAFE.search(text) or len(text)<18 or len(text)>600:return []
    start=0;stack=[];parts=[]
    pairs={'（':'）','(':')','「':'」','『':'』','“':'”','【':'】'}
    for i,c in enumerate(text):
        if c=='"':
            if stack and stack[-1]=='"':stack.pop()
            else:stack.append('"')
        elif c in pairs:stack.append(pairs[c])
        elif stack and c==stack[-1]:stack.pop()
        elif not stack and c in '、。！？' and 7<=len(text[start:i+1]) and len(text[i+1:].strip())>=7:
            parts.append(text[start:i+1].strip());start=i+1
    if not parts or stack:return []
    parts.append(text[start:].strip())
    return parts if 2<=len(parts)<=4 and all(JP.search(p) and len(p)>=7 for p in parts) else []
