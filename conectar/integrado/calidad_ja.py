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
    'ステータス':'Estado', 'コマンド':'Comandos', '購入':'Comprar', '売却':'Vender',
    '火':'Fuego', '水':'Agua', '風':'Viento', '土':'Tierra', '光':'Luz', '闇':'Oscuridad',
    '毒':'Veneno', '麻痺':'Parálisis', '睡眠':'Sueño', '混乱':'Confusión', '死亡':'Muerte',
    '戦闘不能':'Fuera de combate', '回復':'Curación', '耐性':'Resistencia', '弱点':'Debilidad',
    '公式ホームページ':'Página web oficial', '公式サイト':'Sitio web oficial',
    '主人公':'Protagonista', '侵食':'Erosión', '浸食':'Erosión', '侵蝕':'Erosión',
}
# Verbos ambiguos: como opción, no como texto narrativo ni nombre.
CHOICE_JA={'やめる':'Cancelar','止める':'Cancelar','買う':'Comprar','売る':'Vender','逃げる':'Huir'}
AREA = re.compile(r'エリア\[([^\[\]\\\r\n]{1,24})\]へ')
PLACES = ('平原','森','洞窟','砂漠','山','町','村','港')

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
    v=LABELS_JA.get(normalized)
    if not v and role in ('choice','layout','glossary','legacy'):v=CHOICE_JA.get(normalized)
    if not v and role in ('choice','layout','glossary'):
        m=AREA.fullmatch(normalized)
        if m and m[1] in PLACES:v='Ir a zona ['+LABELS_JA[m[1]]+']'
    if not v and re.search(r'\b(?:Lv|HP|MP)\s*[0-9０-９]+',s,re.I) and not re.search(r'[\\\[\]{}<>%$@=|]',s):
        runs=list(re.finditer(r'[ぁ-ヿ一-鿿々〆ヶー]+',s))
        if runs and all(m.group() in LABELS_JA for m in runs):
            v=re.sub(r'[ぁ-ヿ一-鿿々〆ヶー]+',lambda m:LABELS_JA[m.group()],s)
    return text[:len(text)-len(text.lstrip())]+v+text[len(text.rstrip()):] if v else None

def quality_reason(src,dst,role=''):
    if not isinstance(dst,str) or not JP.search(src) or role=='name':return None
    if JP.search(dst):return 'IA_QUALITY_JAPANESE_RESIDUAL'
    if STAGE_ONLY.fullmatch(dst) and not STAGE_JA.search(src):return 'IA_QUALITY_JA_STAGE_CHAIN'
    if re.search(r'\bD[uú]nedain\b',dst,re.I) and not re.search(r'ド[ゥウュ]ー?ネダ[イィ]ン|D[uú]nedain',src,re.I):return 'IA_QUALITY_JA_INVENTED_ENTITY'
    for anchor,*required in ANCHORS:
        if anchor.search(src) and not all(pattern.search(dst) for pattern in required):return 'IA_QUALITY_JA_MISSING_ANCHOR'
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
    if len(q)<8 or not JP.search(q) or len(q)>800 or JP_UNSAFE.search(q) or ENDS_SENTENCE.search(q) or not INCOMPLETE.search(q):return text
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
       and not left.rstrip().endswith(('」','』','】')) and not right.lstrip().startswith(('「','『','【')))

def context_parts(parts,role):
    """Elemento (activo, original, entrada), agrupando solo líneas de una oración."""
    parts=[(active,src) for active,src in parts if src];i=0
    while i<len(parts):
        active,src=parts[i];j=i;key=src
        if active and role=='dialogue':
            while j+2<len(parts) and not parts[j+1][0] and LINEBREAK.fullmatch(parts[j+1][1]) and parts[j+2][0] and can_join(parts[j][1],parts[j+2][1]) and len(key)+len(parts[j+2][1])<=600:
                src+=parts[j+1][1]+parts[j+2][1];key+=parts[j+2][1];j+=2
        yield active,src,key
        i=j+1

def context_input(text,role='legacy'):
    """Ruta de los workers clásicos cuando reciben un bloque entero."""
    if role not in ('dialogue','legacy') or not isinstance(text,str) or len(text)>600:return text
    parts=LINEBREAK.split(text)
    if len(parts)>=2 and all(can_join(a,b) for a,b in zip(parts,parts[1:])):
        return ''.join(parts)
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
    out.append(' '.join(words[at:]));return ''.join(out)

# Controla omisiones de contenido inequívoco y cadenas de acotaciones alucinadas.
# No pretende comprobar toda la semántica de una traducción.
STAGE = re.compile(r'(?:risas?|aplausos?|ovaci[oó]n|jajaja|ja ja ja|m[uú]sica|silencio)',re.I)
STAGE_ONLY = re.compile(r'^[\s(\[（【「『]*(?:(?:risas?|aplausos?|ovaci[oó]n|jajaja|ja ja ja|m[uú]sica|silencio)[\s.!…()\[\]（）【】「」『』,;:-]*)+$',re.I)
STAGE_JA = re.compile(r'笑|わら|拍手|喝采|パチパチ|ぱちぱち|ハハ|フフ|へへ|ふふ|はは|ハッ|フッ|[wｗ]{2,}|音楽|無音|沈黙|静寂')
ANCHORS = (
    (re.compile(r'公式(?:の)?(?:ホームページ|ウェブサイト|サイト)'), re.compile(r'oficial',re.I), re.compile(r'p[aá]gina|sitio|web|portal',re.I)),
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
