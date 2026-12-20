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
