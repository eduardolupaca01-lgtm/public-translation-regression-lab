"""WOLF presentation and local OPUS; no changes to logic or game process."""
import re,json,collections
from memoria import Bank,plain,SPEAKER,BAD,literal
from wolf_text import ESCAPE,LANGUAGE_IDS,visible_payload,ordinary_price_context
from calidad_ja import JP,reflow_context,context_parts,join_visible,quality_reason,numeric_signature

LABELS={
 'start':'Jugar','continue':'Seguir','game end':'Salir','quit game':'Salir',
 'new game':'Nuevo','load game':'Cargar','save game':'Guardar','item':'Objetos',
 'skills':'Habilidades','job change':'Cambiar clase','fast travel':'Viaje rápido','equip':'Equipo','save':'Guardar','load':'Cargar','system':'Sistema',
 'tutorial':'Tutorial','yes':'Sí','no':'No','title screen':'Título',
 # Ordinary native menu labels, selected only after structural UI parsing.
 'items':'Objetos','techniques':'Técnicas','status':'Estado','equipment':'Equipo',
 'config':'Ajustes','return to office':'Volver a oficina','title':'Título',
 'objective':'Objetivo','objectives':'Objetivos',
 'map':'Mapa','help':'Ayuda','inventory':'Inventario','journal':'Diario','controls':'Controles',
 'change settings':'Ajustes','settings':'Ajustes','options':'Opciones',
 'option':'Opción','quit':'Salir','exit':'Salir','back':'Volver','go back':'Volver',
 'confirm':'Aceptar','cancel':'Cancelar','delete':'Borrar','keyboard input':'Teclado',
 'lower':'minús.','upper':'MAYÚS.','case':'Letra','critical':'Crítico',
 'townsfolk opinion':'Opinión local','condition:':'Estado:','affection:':'Afecto:','interest:':'Interés:',
 'name':'Nombre','day':'Día','next':'Sig.','wary':'Cauta','change name':'Cambiar nombre',
 'unlock skill':'Habilidades','skill point':'Puntos hab.','skill points':'Puntos hab.',
 'skill point:':'Puntos hab.:','skill points:':'Puntos hab.:',
 'sun':'Dom','mon':'Lun','tue':'Mar','wed':'Mié','thu':'Jue','fri':'Vie','sat':'Sáb',
 'you have nothing.':'No tienes nada.','no label':'Sin etiqueta',
 'escape success chance':'Prob. de huida','go for delivery':'Ir a entrega','stop':'Parar','to destination':'A destino',
 'food:':'Comida:','lord points:':'Puntos:',
 '値':'Valor','info':'Info','renovate':'Renovar','go out':'Salir','view events':'Eventos','sleep':'Dormir',
 'physical':'Físico','talk':'Hablar','take a bath':'Bañarse','go to bed':'Dormir','energy':'Energía',
 'bulletin board':'Tablón','reservations':'Reservas','facilities':'Instalaciones','my room':'Mi cuarto','late night':'Madrugada',
}
MY_UI_LABELS={**LABELS,'easy':'Fácil','normal':'Normal','hard':'Difícil',
              'profile':'Perfil','full name':'Nombre','occupation':'Ocupación',
              'student':'Estudiante','follow':'Seguidos','follower':'Seguidores',
              'followers':'Seguidores','hobbies':'Aficiones','money':'Dinero',
              'unlock skill':'Habilidades','confirm  :unlock skill':'Confirmar habilidad','skill point':'Puntos hab.',
              'blood flow ctrl':'Circulación','self-care':'Autocuidado',
              'self-control':'Autocontrol','training':'Entrenar',
              'dark heart':'Corazón oscuro','hysteric':'Histeria',
              'sublimation':'Sublimación','hunger burst':'Hambre súbita',
              'fickle heart':'Corazón voluble','noble bloodline':'Linaje noble',
              "smiles' mask":'Máscara sonriente',"smiles’ mask":'Máscara sonriente'}
# Exact ordinary system notices; never apply them to a longer, arbitrary
# dialogue or use them to discover another resource. Preserves neutral UI.
SYSTEM_NOTICES={
    'messages have been hidden.':'Los mensajes están ocultos.',
    'press the confirm button to show them again.':'Pulsa confirmar para mostrarlos.',
    'are you sure you want to proceed?':'¿Seguro que quieres continuar?',
    'same as usual':'Como siempre',
    'press the cancel button to close the menu.':'Pulsa cancelar para cerrar el menú.',
    'use the arrow keys to move.':'Usa las flechas para moverte.',
    'select an item from the list.':'Selecciona un objeto de la lista.',
    'your progress has been saved.':'Se ha guardado tu progreso.',
    'there is no saved game.':'No hay ninguna partida guardada.',
    'return to the main menu.':'Vuelve al menú principal.',
}
# Exact ordinary short phrases, used only as fallback after existing memory
# and its normal validation. This does not change page guards or name rules.
_NEUTRAL_SHORT_NOTICES={
    'see you later':'Hasta luego','see you tomorrow':'Hasta mañana',
    'see you':'Hasta luego','thank you':'Gracias','thank you very much':'Muchas gracias',
    'excuse me':'Disculpa','okay':'De acuerdo','all right':'De acuerdo',
    'of course':'Por supuesto','got it':'Entendido','take care':'Cuídate',
    'good luck':'Buena suerte','nice to meet you':'Mucho gusto',
    'sorry':'Lo siento',
}
NEUTRAL_SHORT_NOTICES={
    src+end:('¡' if end=='!' else '')+dst+end
    for src,dst in _NEUTRAL_SHORT_NOTICES.items() for end in ('','.','!','...','…')
}
# A fixed set of independently intelligible everyday confirmation questions.
# Keep the source closing punctuation verbatim, use Spanish opening marks,
# and leave all other phrases, names and page guards unchanged.
for _src,_dst in {'okay':'De acuerdo','all right':'De acuerdo','got it':'Entendido'}.items():
    for _end in ('?', '?!', '!!?', '...?', '…?', '...!', '…!'):
        _prefix='¿¡' if _end=='?!' else '¡¿' if _end=='!!?' else '¿' if _end.endswith('?') else '¡'
        NEUTRAL_SHORT_NOTICES[_src+_end]=_prefix+_dst+_end

# A standalone speaker line followed by quoted speech is not dialogue.
ACTOR=re.compile(r"^((?:[A-ZÀ-Ü][A-Za-zÀ-ÿ'-]{1,23}(?: [A-ZÀ-Ü][A-Za-zÀ-ÿ'-]{1,23}){0,2}|[ぁ-ヿ一-鿿]{1,12}))(\r?\n)(?=[\t ]*[“\"「『])")
COLON_ACTOR=re.compile(r"^([A-ZÀ-Üぁ-ヿ一-鿿][A-Za-zÀ-ÿぁ-ヿ一-鿿 ・.'’-]{0,34})[:：][ \t]*(?:\r\n|\n|\r)")
AT_ACTOR=re.compile(r"^[＠@]([A-Za-zÀ-ÿぁ-ヿ一-鿿 ・.'’-]{1,35})(?:\r\n|\n|\r)")
NARRATION=re.compile(r'^[>＞]+[ \t]*')
HONORIFIC=re.compile(r'-(?:kun|chan|san|sama|sensei|senpai)[.!?,…]*\Z',re.I)
# Inferred speaker roles are not proper names. Preserve the speaker
# prefix itself, but don't prevent its ordinary words from being localized.
GENERIC_ACTOR=re.compile(r"(?:townsfolk|townsman|townswoman|villager|merchant|shopkeeper|guard|narrator|student|teacher|passerby|man|woman|boy|girl|citizen|customer|worker|name)(?:[ -]+[A-Z0-9])?",re.I)
def actor_name_is_generic(name):
    return bool(GENERIC_ACTOR.fullmatch(name.strip()))
BRACKET_LABEL=re.compile(r"\[(Name)\]([ \t]*[:：][ \t]*)(.*)",re.I)
BREAKS=re.compile(r'(\r\n|\r|\n)')
# Letter-only vocalizations are sound, not a proper noun or a command.
# Never ask MT to turn a repeated phonetic noise into a new sentence.
PHONETIC=re.compile(r'(?:a+h+|o+h+|u+h+|e+h+|h+m+|m{2,}|h+a+h*|h+e+h*|n+g+h+|n+h+|h+n+|h+g+h+)',re.I)
FUNCTION_FRAGMENTS=frozenset(('it','this','that','these','those','then','and','but','because','from','with','without','the','an','he','she','we','they','you','your','our','their','my','his','her','its','are','was','were','have','has','had','will','would','could','should','not','now','here','there','again','also','only'))

# Standalone numeric labels in multi-line native display pages. The number,
# operator, sign and spacing are not passed to MT. A variable name is kept.
DISPLAY_ASSIGNMENT=re.compile(r'(?P<label>値|[A-Za-z])(?P<suffix>[ \t]+=[ \t]+[+-]?[0-9]{1,9})\Z')
# Structurally selected display slots are already proven to be text. The
# shared filter treats natural phrases like "let your friend" as JavaScript.
# Keep all path/control/punctuation checks, but not bare English keywords.
WOLF_BAD=re.compile(BAD.pattern.split(r'|\b(?:function|var|const|let|return|',1)[0],BAD.flags)
def prose_punctuation(text):
    # A semicolon followed by a word in a verified display field is prose,
    # not a command delimiter. Keep it in the actual source and result.
    return re.sub(r'(?<=\w);(?=\s+[A-Za-zÀ-ÿぁ-ヿ一-鿿])',',',text)
# The generic code filter rejects slash, percent and backslash. In
# ordinary price prose they may instead be visible fractions or amounts.
# Match only bounded numbers; paths and WOLF controls remain untouched.
PRICE_DISPLAY_TOKEN=re.compile(r"(?<![\w/\\])(?:\d+/\d+|\d+(?:[.,]\d+)?%|[\\$¥]\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|[$¥]\d+(?:\.\d{1,2})?)(?![\w/\\])")
def price_display_tokens(text):
    return tuple(PRICE_DISPLAY_TOKEN.findall(ESCAPE.sub('',text))) if ordinary_price_context(text) else ()

def price_filter_view(text):
    if not ordinary_price_context(text):return text
    return PRICE_DISPLAY_TOKEN.sub(lambda m:re.sub(r'[^0-9]','',m[0]),text)

def wolf_plain(text):
    return (2<=len(text)<=400 or bool(literal(text))) and not WOLF_BAD.search(prose_punctuation(price_filter_view(text))) and bool(re.search('[a-zA-Zぁ-ヿ一-鿿]',text))

def speaker(text):
    # Preserve optional leading formatting and speaker line together.
    pos=0
    while (match:=ESCAPE.match(text,pos)) is not None:pos=match.end()
    tail=text[pos:];m=COLON_ACTOR.match(tail) or SPEAKER.match(tail) or ACTOR.match(tail) or AT_ACTOR.match(tail)
    return text[:pos+m.end()] if m else ''
VOCATIVE=re.compile(r"^([A-ZÀ-Ü][A-Za-zÀ-ÿ'-]{1,30}(?: [A-ZÀ-Ü][A-Za-zÀ-ÿ'-]{1,23}){0,2})([?!,.:…]{1,4}[ \t]+)(?=[A-Za-zÀ-ÿぁ-ヿ一-鿿])")
def parts(text,names=()):
    prefix=speaker(text)
    if prefix:yield False,prefix;text=text[len(prefix):]
    for i,part in enumerate(re.split('('+ESCAPE.pattern+')',text)):
        if not part:continue
        if i%2:yield False,part;continue
        for j,line in enumerate(BREAKS.split(part)):
            if j%2 or not line.strip():yield False,line;continue
            if line!=line.lstrip():yield False,line[:len(line)-len(line.lstrip())]
            visible=line.strip()
            label=BRACKET_LABEL.fullmatch(visible)
            if label and (not label[3] or label[3].casefold() in names or re.fullmatch(r"[A-ZÀ-Ü][A-Za-zÀ-ÿ'-]{0,23}(?: [A-ZÀ-Ü][A-Za-zÀ-ÿ'-]{0,23}){0,2}",label[3])):
                yield False,'[';yield True,label[1];yield False,']'+label[2]+label[3]
                if line!=line.rstrip():yield False,line[len(line.rstrip()):]
                continue
            numeric=DISPLAY_ASSIGNMENT.fullmatch(visible) if BREAKS.search(text) else None
            if numeric:
                label=numeric['label']
                yield label=='値',label
                yield False,numeric['suffix']
                if line!=line.rstrip():yield False,line[len(line.rstrip()):]
                continue
            # A leading narration glyph is presentation, not a script expression.
            marker=NARRATION.match(visible)
            if marker and len(visible)>marker.end()+2:
                yield False,marker[0];visible=visible[marker.end():]
            if i>=2 and HONORIFIC.fullmatch(visible):
                yield False,visible
                if line!=line.rstrip():yield False,line[len(line.rstrip()):]
                continue
            # A known initial vocative is presentation context. Never ask MT
            # to infer whether it can be dropped, and never invent a name.
            vocative=VOCATIVE.match(visible)
            if vocative and vocative[1].casefold() in names:
                yield False,vocative[0];visible=visible[vocative.end():]
            # A complete visible [sentence] is punctuation, not a WOLF
            # escape/variable. Keep the brackets byte-for-byte; never unwrap
            # identifier-like bracket tokens or speaker labels.
            match=re.fullmatch(r'\[([A-Za-z][^\[\]\r\n]{3,399})\]',visible)
            if match and ' ' in match[1] and wolf_plain(match[1]):
                yield False,'[';yield True,match[1];yield False,']'
            elif len(visible)>400 and not ESCAPE.search(visible):
                # Bounded sentence chunks preserve every separator. If a
                # sentence cannot be safely segmented it remains unmodified.
                chunks=re.split(r'(?<=[.!?。！？])([ \t]+)',visible)
                for turn,chunk in enumerate(chunks):
                    if chunk:yield turn%2==0,chunk
            else:yield True,visible
            if line!=line.rstrip():yield False,line[len(line.rstrip()):]
def units(text,role,names=()):
    # Merge incomplete English lines without crossing control codes or pages.
    p=list(parts(text,names));i=0
    while i<len(p):
        active,src=p[i];key=src;j=i
        if active and role=='dialogue':
            while j+2<len(p) and not p[j+1][0] and BREAKS.fullmatch(p[j+1][1]) and p[j+2][0] and not re.search(r'[.!?…。！？]["”」』]?$',key) and len(key)+len(p[j+2][1])<400:
                src+=p[j+1][1]+p[j+2][1];key+=' '+p[j+2][1];j+=2
        yield active,src,key;i=j+1
def sentence_plan(text,names=()):
    for active,part in parts(text,names):
        if not active or len(part)<80 or JP.search(part) or ESCAPE.search(part):
            yield active,part,part;continue
        # Only strong English sentence boundary. Avoid common abbreviations
        # and initials; never divide WOLF escape tokens or change separators.
        cuts=list(re.finditer(r'(?<=[.!?])([ \t]+)(?=[A-Z])',part))
        start=0
        for m in cuts:
            preceding=part[start:m.start()].rstrip()
            if len(preceding)<16 or re.search(r'(?i)\b(?:mr|mrs|ms|dr|st|vs|etc|[A-Z])\.$',preceding):continue
            yield True,preceding,preceding
            yield False,m[0],m[0];start=m.end()
        if start<len(part):yield True,part[start:],part[start:]

ENGLISH_MARKERS=frozenset(("the","you","your","you're","you've","they","their","this","that","these","those","with","without","don't","doesn't","didn't","would","could","should","have","has","had","there","were","what","when","where","which","from","because","will","won't","can't","cannot","not"))
# Unambiguous English function words copied from an English source into
# Spanish. Avoid words with valid Spanish readings (he, no, a, me, etc.).
ENGLISH_ONLY=frozenset(("the","you","with","what","when","from","were","this","that","who","why","how","there","they","their","your","should","would","could","without","cannot","because","where","which","these","those","now","about","through","exactly","anyway","yeah","well","here's","you've","you're","don't","doesn't","didn't","please"))
def english_residual(source,target,names=()):
    # Revalidate even a cached result. An exact copied English function word
    # is meaningful, but a shared term, a name, or Spanish "he leído" is not.
    if JP.search(source):return False
    tokens=lambda v:re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?",v.casefold().replace('’',"'"))
    a=tokens(source);b=tokens(target)
    # All positive rules need a repeated English marker. Skip the more
    # expensive name-span matching on ordinary Spanish results.
    if not set(a)&set(b)&(ENGLISH_MARKERS|ENGLISH_ONLY|{'he'}):return False
    # Mask only exact token spans of known names, including multiword
    # names such as a fictional place beginning with "The". A copied
    # function word outside the name is still caught independently.
    if names:
        protected={tuple(tokens(n)) for n in names}
        protected.discard(())
        lengths=sorted({len(n) for n in protected},reverse=True)
        def masked(words):
            result=list(words);i=0
            while i<len(words):
                size=next((n for n in lengths if i+n<=len(words) and tuple(words[i:i+n]) in protected),0)
                if size:result[i:i+size]=['__name__']*size;i+=size
                else:i+=1
            return result
        a=masked(a);b=masked(b)
    if set(a)&set(b)&ENGLISH_ONLY:return True
    if 'he' in a and re.search(r'(?i)\bhe[ \t]+(?:ella|ellas|ellos|él|yo|tú|usted|ustedes|nosotros|nosotras)\b',target):return True
    for n in (2,3,4):
        copied={tuple(a[i:i+n]) for i in range(len(a)-n+1) if '__name__' not in a[i:i+n] and sum(w in ENGLISH_MARKERS for w in a[i:i+n])>=(2 if n<=3 else 1)}
        if any(tuple(b[i:i+n]) in copied for i in range(len(b)-n+1)):return True
    return False

PROPER_WORD=re.compile(r"(?<!\w)[A-ZÀ-Ü][A-Za-zÀ-ÿ]{2,}(?!\w)")
def lost_names(source,target,names):
    required=collections.Counter(n for n in PROPER_WORD.findall(source) if n.casefold() in names)
    observed=collections.Counter(PROPER_WORD.findall(target))
    if any(observed[n]!=count for n,count in required.items()):return True
    # Compound known actors/places must be kept verbatim as well.
    lower=source.casefold()
    for name in names:
        if ' ' not in name or name.casefold() not in lower:continue
        pattern=r'(?<!\w)'+re.escape(name)+r'(?!\w)'
        matches=collections.Counter(m.group() for m in re.finditer(pattern,source,re.I))
        if any(len(re.findall(r'(?<!\w)'+re.escape(n)+r'(?!\w)',target))!=count for n,count in matches.items()):return True
    return False

def display_reflow(src,key,dst):
    result=reflow_context(src,key,dst)
    # A contextual sentence with fewer words than original soft-wrapped
    # lines remains complete. No WOLF escapes/pages are added or removed.
    if result is None and src!=key and dst and not ESCAPE.search(src+dst) and not re.search(r'[\r\n]',dst) and ' '.join(src.split())==key:
        return dst
    return result


# Literal words that appear between paired emphasis marks in display text.
# Keep punctuation and embedded WOLF controls out of individual model keys.
MIXED_CUES={
    'knock':'Toc','cough':'Tos','sigh':'Suspiro','slam':'Pum','bam':'Pum','smack':'Zas',
    'gulp':'Glup','glug':'Glu','drip':'Gota','swish':'Fiu','slosh':'Chapoteo',
    'pant':'Jadeo','twitch':'Espasmo','shudder':'Escalofrío','spasm':'Espasmo',
    'shake':'Sacudida','jerk':'Tirón','spray':'Rocío','splash':'Chapoteo',
    'spurt':'Chorro','squirt':'Chorro','squelch':'Chof','squish':'Chof',
    'splat':'Plaf','sploosh':'Chof','splut':'Chof','splort':'Chof','splurt':'Chof',
    'schplort':'Chof','schplurt':'Chof','squorch':'Chof','glop':'Glup',
    'schlorp':'Glup','schlurp':'Glup','slurp':'Sorbido','suck':'Succión',
    'kiss':'Beso','smooch':'Muac','lick':'Lamido','thrust':'Empuje',
    'rub':'Roce','grind':'Fricción','flick':'Golpecito','squeeze':'Apretón',
}
MIXED_NOTICES={'hint':'pista','obtained':'Obtenido','endings':'Finales'}
MIXED_HINT=re.compile(r"\[((?:[A-Z][0-9]{2,4}: )?)([A-Za-z][A-Za-zÀ-ÿ0-9 :.'’!?-]{1,140})\]([ \t]+)(hint)",re.I)
MIXED_STAR=re.compile(r"\*([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ .,'!?-]{0,45})\*")
def mixed_cue(text):
    if len(text)>48 or not text.startswith('*') or not MIXED_STAR.fullmatch(text):return None
    key=re.sub(r'([a-z])\1{2,}',r'\1',text[1:-1].casefold())
    return '*'+MIXED_CUES[key]+'*' if key in MIXED_CUES else None

def mixed_plan(text,names):
    hint=MIXED_HINT.fullmatch(text)
    if hint:
        return [(False,'['+hint[1],'['+hint[1]),(True,hint[2],hint[2]),
                (False,']'+hint[3],']'+hint[3]),(True,hint[4],hint[4])]
    if '*' not in text or not MIXED_STAR.search(text):return None
    result=[]
    for active,part in parts(text,names):
        if not active:
            result.append((False,part,part));continue
        pos=0
        def tail(src):
            if src:
                for a,k in parts(src,names):
                    result.append((a and bool(re.search('[A-Za-zÀ-ÿぁ-ヿ一-鿿]',k)),k,k))
        for m in MIXED_STAR.finditer(part):
            tail(part[pos:m.start()])
            if mixed_cue(m[0]):result.append((True,m[0],m[0]))
            else:result.extend(((False,'*','*'),(True,m[1],m[1].lower()),(False,'*','*')))
            pos=m.end()
        tail(part[pos:])
    return result

class WolfBank(Bank):
    def __init__(self,root,side,sha,stats,content_id=None,related_content=()):
        super().__init__(root,side,content_id or sha,stats)
        from wolf_memory import local_vault,legacy_rows
        self.vault=local_vault(content_id or sha,self.db,stats)
        self.legacy=legacy_rows(side,sha) if content_id and content_id!=sha else {}
        # Same executable, separately verified locale identities. Reuse only
        # exact requested source/role hashes; prior() revalidates the value.
        for identity in related_content:
            if identity not in (sha,content_id):
                for key,value in legacy_rows(side,identity).items():self.legacy.setdefault(key,value)
        self.partial_pairs=set();self.incomplete_pairs=set();self.last_lookup_reason="";self.fit_requests={};self.fit_tried=set()
        self.db.execute("CREATE TABLE IF NOT EXISTS wolf_fit(k TEXT,dst TEXT,PRIMARY KEY(k,dst))")
        self.db.execute("CREATE TABLE IF NOT EXISTS wolf_fit_attempt(k TEXT,n INTEGER,PRIMARY KEY(k,n))")
    def acceptable(self,src,dst):
        return (isinstance(dst,str) and wolf_plain(dst) and not quality_reason(src,dst)
                and src.casefold()!=dst.casefold() and len(dst)<=max(24,len(src)*(4 if JP.search(src) else 2)+5)
                and numeric_signature(src)==numeric_signature(dst) and price_display_tokens(src)==price_display_tokens(dst) and not re.search(r'(\b\w+\b)(?:\s+\1){3,}',dst,re.I)
                and not english_residual(src,dst,self.names) and not lost_names(src,dst,self.names))
    def remember_alternatives(self,item,values):
        # Fit alternatives only for short, single-slot UI strings; never
        # shorten narration or discard words just to fit a rectangle.
        from calidad_ja import quality_reason
        if item[0]!='choice' or len(item[1])>80:return
        for value in values:
            if self.acceptable(item[1],value) and not quality_reason(item[1],value,item[0]):
                self.db.execute('INSERT OR IGNORE INTO wolf_fit VALUES (?,?)',(self.key(*item),value))
    def fit_alternative(self,role,source,primary,limit,legacy=False):
        from wolf_text import width,compatible
        from calidad_ja import quality_reason
        if role!='choice' or len(source)>80:return None
        active=[v for active,v in parts(source,self.names) if active and self.eligible(role,v)]
        if len(active)!=1 or source.count(active[0])!=1:return None
        key=active[0]
        if '\n' in source or '\r' in source:return None
        for (candidate,) in self.db.execute('SELECT dst FROM wolf_fit WHERE k=? ORDER BY length(dst)',(self.key(role,key),)):
            if not self.acceptable(key,candidate) or quality_reason(key,candidate,role):continue
            prev=self.prior(role,key)
            if prev and len(candidate.split())<max(1,int(len(prev.split())*.8)):continue
            value=source.replace(key,candidate,1)
            if legacy:value=''.join(v if i%2 else compatible(v) for i,v in enumerate(re.split('('+ESCAPE.pattern+')',value)))
            if width(value)<=limit and ESCAPE.findall(value)==ESCAPE.findall(source):return value
        self.queue_fit((role,key),limit)
        return None
    def queue_fit(self,item,limit):
        if (item[0]!='choice' or not isinstance(limit,(int,float)) or not 0<limit<=10000
            or (item,limit) in self.fit_tried or self.db.execute('SELECT 1 FROM wolf_fit_attempt WHERE k=? AND n=?',(self.key(*item),limit)).fetchone()):
            return
        if item in self.fit_requests:
            # Identical wording can be used in multiple rectangles. Prefer
            # the narrower verified constraint, not the first visited file.
            self.fit_requests[item]=min(limit,self.fit_requests[item])
        elif len(self.fit_requests)<1000:self.fit_requests[item]=limit
    def resume_fit(self,requests,keys):
        resumed=0
        for item,limit in requests.items():
            if item not in keys:continue
            self.queue_fit(item,limit)
            resumed+=int(item in self.fit_requests)
        return resumed
    def retry_fit(self,limit=4):
        # Cache-only translations from old revisions never had a second
        # hypothesis. Run a bounded new search; do not truncate any phrase.
        from calidad_ja import model_input,repair_candidate
        items=list(self.fit_requests)[:limit];done=[]
        for lang in ('en','ja'):
            batch=[item for item in items if bool(JP.search(item[1]))==(lang=='ja')]
            if not batch:continue
            try:
                m,src,dst,eos=self.load(lang)
                inputs=[src.encode(model_input(t,r) if lang=='ja' else t,out_type=str)+eos for r,t in batch]
                results=m.translate_batch(inputs,beam_size=6,num_hypotheses=6,max_decoding_length=160,no_repeat_ngram_size=3,repetition_penalty=1.06,max_batch_size=4)
                for item,result in zip(batch,results):
                    values=[dst.decode(h).strip() for h in result.hypotheses]
                    if lang=='ja':values=[repair_candidate(item[1],v,item[0]) for v in values]
                    self.remember_alternatives(item,values)
                    self.db.execute('INSERT OR IGNORE INTO wolf_fit_attempt VALUES (?,?)',(self.key(*item),self.fit_requests[item]))
                    self.fit_tried.add((item,self.fit_requests[item]));self.fit_requests.pop(item,None);done.append(item)
                self.db.commit()
            except (ValueError,RuntimeError,OSError):
                for item in batch:
                    if item in self.fit_requests:self.fit_tried.add((item,self.fit_requests.pop(item)))
                self.stats['fit_retry_error']='REINTENTO_AJUSTE_OMITIDO'
        self.stats['fit_retried']=self.stats.get('fit_retried',0)+len(done)
        return done
    def rejected_reason(self,item,values):
        """One reason per unresolved key, never the text or any hypothesis."""
        role,source=item
        if not values:return 'empty'
        v=values[0]
        if not v:return 'empty'
        if v.casefold()==source.casefold():return 'unchanged'
        if not wolf_plain(v):return 'format'
        if numeric_signature(source)!=numeric_signature(v) or price_display_tokens(source)!=price_display_tokens(v):return 'numbers'
        if lost_names(source,v,self.names):return 'name'
        if english_residual(source,v,self.names):return 'residual'
        if len(v)>max(24,len(source)*2+5):return 'length'
        return 'quality'
    def retry_terminal_marks(self,failed,model,src,dst,eos):
        # A final bounded retry only for already rejected dialogue with
        # repeated terminal marks. Never remove a word, number or command.
        attempts=[]
        for item in failed:
            role,source=item
            if item not in self.rejected or role!='dialogue' or self.protected(source):continue
            m=re.fullmatch(r"([A-Za-z][A-Za-z ',’\-]{1,196}[A-Za-z])([.?!…]{2,8})",source)
            if not m or len(m[1].split())<2:continue
            end='?' if '?' in m[2] else '!' if '!' in m[2] else '.'
            attempts.append((item,m[1]+end,m[2]))
        if not attempts:return
        inputs=[src.encode(short,out_type=str)+eos for _,short,_ in attempts]
        answers=model.translate_batch(inputs,beam_size=4,num_hypotheses=4,max_decoding_length=192,
                                      no_repeat_ngram_size=3,repetition_penalty=1.06,max_batch_size=4)
        if len(answers)!=len(inputs):raise RuntimeError('WOLF_BATCH_LENGTH')
        for (item,short,marks),result in zip(attempts,answers):
            self.stats['terminal_retries']=self.stats.get('terminal_retries',0)+1
            for h in result.hypotheses:
                text=dst.decode(h).strip()
                if not self.acceptable(short,text):continue
                body=text.rstrip('.!?…').rstrip()
                if not body or body.lstrip('¡¿').casefold()==short[:-1].casefold():continue
                final=body+marks
                if not self.acceptable(item[1],final) or quality_reason(item[1],final,item[0]):continue
                self.rejected.discard(item);self.rejected_reasons.pop(item,None)
                self.stats['rejected']=max(0,self.stats.get('rejected',0)-1)
                self.stats['terminal_recovered']=self.stats.get('terminal_recovered',0)+1
                self.save_recovery(item,final)
                break
    def infer(self,items):
        items=list(items);before=set(self.rejected)
        if getattr(self,'bulk_profile',False) and len(items)>6:
            from calidad_ja import candidates
            batch=[k for k in dict.fromkeys(items) if not JP.search(k[1]) and k not in self.rejected and not self.prior(*k)]
            japanese=[k for k in items if JP.search(k[1])]
            if japanese:super().infer(japanese)
            if batch:
                model,src,dst,eos=self.load('en')
                inputs=[src.encode(k[1],out_type=str)+eos for k in batch]
                results=model.translate_batch(inputs,beam_size=3,num_hypotheses=3,max_decoding_length=192,no_repeat_ngram_size=3,repetition_penalty=1.12,max_batch_size=16)
                if len(results)!=len(batch):raise RuntimeError('WOLF_BATCH_LENGTH')
                for item,result in zip(batch,results):
                    values=[dst.decode(h).strip() for h in result.hypotheses]
                    self.remember_alternatives(item,values)
                    value=candidates(item[1],values,self.acceptable,item[0])
                    if value:
                        self.stats['translated']+=1;self.known[item]=value;self.outputs.add(value)
                        self.db.execute('INSERT OR REPLACE INTO traduccion VALUES (?,?)',(self.key(*item),value))
                    else:self.rejected.add(item);self.stats['rejected']+=1
                self.db.commit()
                self.stats['bulk_batches']=self.stats.get('bulk_batches',0)+1
                self.stats['bulk_items']=self.stats.get('bulk_items',0)+len(batch)
        else:super().infer(items)
        # Retry the newly rejected English segments in this bounded batch with a different
        # search width. All old validators still apply; no forced translation.
        failed=[k for k in items if k in self.rejected and k not in before and not JP.search(k[1])][:16 if getattr(self,'bulk_profile',False) else 6]
        if failed:
            from calidad_ja import candidates
            model,src,dst,eos=self.load('en')
            try:
                decoded=model.translate_batch([src.encode(k[1],out_type=str)+eos for k in failed],beam_size=5,num_hypotheses=5,max_decoding_length=192,no_repeat_ngram_size=3,repetition_penalty=1.06,max_batch_size=2)
                if len(decoded)!=len(failed):raise RuntimeError('WOLF_BATCH_LENGTH')
                for item,result in zip(failed,decoded):
                    values=[dst.decode(h).strip() for h in result.hypotheses]
                    value=candidates(item[1],values,self.acceptable,item[0])
                    if value:
                        self.rejected.discard(item);self.stats['rejected']=max(0,self.stats.get('rejected',0)-1);self.save_recovery(item,value)
                    else:self.rejected_reasons[item]=self.rejected_reason(item,values)
                self.db.commit()
                self.retry_terminal_marks(failed,model,src,dst,eos)
                self.db.commit()
            except (ValueError,RuntimeError,OSError):self.stats['english_retry_error']='REINTENTO_OMITIDO'
        if self.vault:self.vault.checkpoint()
    def close(self):
        self.db.commit()
        if self.vault:self.vault.checkpoint(True)
        super().close()
    def load(self,lang):
        if lang in self.models:return self.models[lang]
        import ctranslate2 as ct,sentencepiece as sp
        path=self.root/'models'/('opus_'+lang+'_es')
        self.stats['phase']='tokenizer'
        # SentencePiece's Windows native narrow path can fail on Japanese directories.
        src=sp.SentencePieceProcessor(model_proto=(path/'source.spm').read_bytes())
        dst=sp.SentencePieceProcessor(model_proto=(path/'target.spm').read_bytes())
        cfg=json.loads((path/'config.json').read_bytes())
        eos=[] if cfg['add_source_eos'] else [cfg['eos_token']]
        self.stats['phase']='model'
        kw=dict(device='cpu',compute_type='int8',intra_threads=2,inter_threads=1)
        try:translator=ct.Translator(str(path),**kw)
        except (OSError,RuntimeError,ValueError):
            # Use only the verified model files; never change the game's directory.
            names=('config.json','model.bin','shared_vocabulary.json','source_vocabulary.json','target_vocabulary.json','shared_vocabulary.txt','source_vocabulary.txt','target_vocabulary.txt')
            files={n:(path/n).read_bytes() for n in names if (path/n).is_file()}
            translator=ct.Translator('wolf-'+lang,files=files,**kw)
        self.models[lang]=(translator,src,dst,eos)
        self.stats.update(ready=True,state='ready',phase='ready')
        return self.models[lang]
    def choice_labels(self):
        return MY_UI_LABELS if getattr(self,'my_ui',False) else LABELS
    def protected(self,key):
        return (key.strip() in LANGUAGE_IDS or key.strip(' \t.!?,:…').casefold() in self.names or
                bool(re.fullmatch(r'[0-9\W]+',key)) or bool(PHONETIC.fullmatch(key.strip(' .!?,…'))) or key in ('HP','MP','SP','EXP','LV','OK'))
    def eligible(self,role,key,contextual=()):
        if role=='dialogue' and getattr(self,'mixed_display',False) and (key.casefold() in MIXED_NOTICES or mixed_cue(key)):return True
        notice=role=='dialogue' and key.casefold() in SYSTEM_NOTICES
        if self.protected(key) and not (notice or getattr(self,'my_ui',False) and role=='choice' and key.casefold() in self.choice_labels() and key not in LANGUAGE_IDS):return False
        if notice:return True
        return (role in ('choice','dialogue') and key.casefold() in self.choice_labels() or bool(literal(key,role)) or wolf_plain(key) and
            (role=='choice' or JP.search(key) or ' ' in key or not re.fullmatch(r'[A-Z][a-z]+',key)
             or role=='dialogue' and key in contextual
             or key.casefold() in ('hello','hi','hey','thanks','sorry','wait','stop','welcome','goodbye','yes','no','please','okay','really','what','why','when','where','who','fine','good','great','enough','help','hmm','well','sure','right','wrong','listen','look','careful')))
    def dialogue_context(self,role,text):
        # Only a later line of a verified dialogue, with independent prose
        # before it, supplies context for a title-cased short fragment.
        # Do not turn a possible leading speaker or standalone name into MT.
        if role!='dialogue':return frozenset()
        contextual=set();seen_prose=False;line_break=False
        parsed=list(parts(text,self.names))
        # Function words can be short first fragments before a formatting
        # code. Require an actual adjacent prose fragment or a speaker plus
        # prose; standalone title-cased names still stay protected.
        prose=any(active and len(re.findall(r'[A-Za-zÀ-ÿ]+',key))>=2 and wolf_plain(key) for active,key in parsed)
        if prose:
            contextual.update(key for active,key in parsed if active and key.casefold() in FUNCTION_FRAGMENTS and not self.protected(key))
        for active,key in parsed:
            if not active:
                if BREAKS.fullmatch(key):line_break=True
                continue
            if not self.protected(key):
                if seen_prose and line_break and re.fullmatch(r'[A-Z][a-z]+',key):
                    contextual.add(key)
                if self.eligible(role,key) and len(re.findall(r'[A-Za-zÀ-ÿ]+',key))>=2:
                    seen_prose=True
            line_break=False
        return frozenset(contextual)
    def plans(self,role,text):
        if role=='dialogue' and getattr(self,'mixed_display',False):
            mixed=mixed_plan(text,self.names)
            if mixed:return [mixed]
        plans=[list(units(text,role,self.names))]
        if role=='dialogue':
            plans.append([(active,k,k) for active,k in parts(text,self.names)])
            plans.append(list(sentence_plan(text,self.names)))
        return plans
    def plan_keys(self,role,plan,contextual):
        return list(dict.fromkeys((role,key) for active,_,key in plan if active and self.eligible(role,key,contextual)))
    def native_keys(self,role,text):
        return self.plan_keys(role,self.plans(role,text)[0],self.dialogue_context(role,text))
    def needs_translation(self,role,text):
        return any(active and not self.protected(key) and re.search(r'[A-Za-zぁ-ヿ一-鿿]',key) for active,key in parts(text,self.names))
    def segments(self,role,text,*,preserve_breaks=False):
        self.last_primary_keys=()
        if not 1<=len(text)<=1200 or text.strip() in LANGUAGE_IDS:return []
        contextual=self.dialogue_context(role,text)
        plans=self.plans(role,text)
        groups=[self.plan_keys(role,plan,contextual) for plan in plans]
        self.last_primary_keys=tuple(groups[0])
        if role=='dialogue':
            # Index every viable plan; a complete cached plan can skip the
            # alternatives only when the exact same assembly validates.
            for group in groups:
                if group and all(self.prior(*k) for k in group) and self.lookup(role,text,preserve_breaks=preserve_breaks)!=text:
                    self.last_primary_keys=tuple(group)
                    return group
            return list(dict.fromkeys(k for group in groups for k in group))
        old=Bank.segments(self,role,text)
        keys=list(dict.fromkeys(k for k in groups[0]+old if k[1].strip() not in LANGUAGE_IDS))
        self.last_primary_keys=tuple(keys)
        return keys
    def prior(self,role,text):
        if text.strip() in LANGUAGE_IDS:return text
        if role=='dialogue' and getattr(self,'mixed_display',False):
            mapped=MIXED_NOTICES.get(text.casefold()) or mixed_cue(text)
            if mapped:
                if self.known.get((role,text))!=mapped:
                    self.known[role,text]=mapped;self.stats['dictionary']+=1
                return mapped
        if role=='dialogue' and text.casefold() in SYSTEM_NOTICES:
            k=role,text
            value=SYSTEM_NOTICES[text.casefold()]
            if text.isupper():value=value.upper()
            if self.known.get(k)!=value:
                self.known[k]=value;self.stats['dictionary']+=1
            return self.known[k]
        if (role=='choice' or role=='dialogue' and text.casefold() in ('値','energy','name','townsfolk opinion')) and text.casefold() in self.choice_labels():
            k=role,text
            if k not in self.known or getattr(self,'my_ui',False) and self.known[k].casefold()!=self.choice_labels()[text.casefold()].casefold():
                value=self.choice_labels()[text.casefold()]
                if text.isupper():value=value.upper()
                self.known[k]=value;self.stats['dictionary']+=1
            return self.known[k]
        item=(role,text);first=item not in self.known
        value=super().prior(role,text)
        if value:return value
        if first:
            row=self.db.execute('SELECT dst FROM traduccion WHERE k=?',(self.key(*item),)).fetchone()
            if row and isinstance(row[0],str) and english_residual(text,row[0],self.names):
                self.stats['cache_language_rejected']=self.stats.get('cache_language_rejected',0)+1
        if role=='dialogue' and (len(text)>=35 and len(text.split())>=5) and wolf_plain(text):
            # Previous revisions classified long text pictures as choices.
            # Reuse only exact, independently valid same-game cached prose.
            old=super().prior('choice',text)
            if old and self.acceptable(text,old) and not quality_reason(text,old,'dialogue'):
                self.known[(role,text)]=old;self.outputs.add(old)
                self.db.execute('INSERT OR REPLACE INTO traduccion VALUES (?,?)',(self.key(role,text),old))
                self.stats['picture_memory_migrated']=self.stats.get('picture_memory_migrated',0)+1
                return old
        # Old executable-keyed stores are migration sources only. Copy just
        # the exact requested text/role after normal validation, not entire DBs.
        legacy=self.legacy.get(self.key(role,text))
        if legacy and self.acceptable(text,legacy):
            if not quality_reason(text,legacy,role):
                self.known[(role,text)]=legacy;self.outputs.add(legacy)
                self.db.execute('INSERT OR IGNORE INTO traduccion VALUES (?,?)',(self.key(role,text),legacy))
                self.stats['legacy_memory_imported']=self.stats.get('legacy_memory_imported',0)+1
                return legacy
        notice=NEUTRAL_SHORT_NOTICES.get(text.casefold()) if role=='dialogue' else None
        if notice and not self.protected(text):
            if text.isupper():notice=notice.upper()
            if self.acceptable(text,notice) and not quality_reason(text,notice,role):
                self.known[item]=notice;self.outputs.add(notice)
                self.stats['dictionary']+=1
                return notice
        return value
    def lookup(self,role,text,*,preserve_breaks=False):
        item=(role,text);self.partial_pairs.discard(item);self.incomplete_pairs.discard(item);self.last_lookup_reason="protected"
        if text.strip() in LANGUAGE_IDS:return text
        actor=speaker(text);found=False;reasons=set()
        def valid(value):
            # Imported CSV records must retain their exact physical line
            # separators. Try another indexed assembly if the contextual
            # translation collapsed a line. Native dialogue can still reflow.
            if preserve_breaks and value and BREAKS.findall(value)!=BREAKS.findall(text):
                reasons.add('line_layout');return False
            if not (value and value!=text and ESCAPE.findall(value)==ESCAPE.findall(text) and
                    price_display_tokens(text)==price_display_tokens(value) and
                    (not actor or value.startswith(actor)) and
                    (not visible_payload(text[len(actor):]) or visible_payload(value[len(actor):])) and
                    (not lost_names(text,value,self.names) or text.casefold() in self.choice_labels() and value.casefold()==self.choice_labels()[text.casefold()].casefold()) and
                    len(value)<=max(35,int(len(text)*(4 if JP.search(text) else 2))+5)):return False
            if english_residual(ESCAPE.sub('',text[len(actor):]),ESCAPE.sub('',value[len(actor):]),self.names):
                reasons.add('mixed_language');return False
            return True
        contextual=self.dialogue_context(role,text)
        plans=self.plans(role,text)
        for plan in plans:
            out=[];complete=True
            for active,src,key in plan:
                if not active or (self.protected(key) and not (role=='dialogue' and key.casefold() in SYSTEM_NOTICES or getattr(self,'my_ui',False) and role=='choice' and key.casefold() in self.choice_labels() and key not in LANGUAGE_IDS)):out.append(src);continue
                if self.eligible(role,key,contextual):
                    value=self.prior(role,key)
                    if getattr(self,'my_ui',False) and role=='choice' and value==key and key.casefold() in MY_UI_LABELS:
                        out.append(src);continue
                    localized=display_reflow(src,key,value) if value and value!=key else None
                    if localized is not None:found=True;out.append(localized);continue
                    reasons.add('rejected' if (role,key) in self.rejected else 'assembly' if value else 'pending')
                else:reasons.add('ambiguous' if role=='dialogue' and re.fullmatch(r'[A-Z][a-z]+',key) else 'filtered')
                # A linguistic fragment never ships mixed with a localized one.
                if role=='dialogue' and re.search(r'[A-Za-zぁ-ヿ一-鿿]',key):complete=False
                elif role!='dialogue' and self.eligible(role,key,contextual):complete=False
                out.append(src)
            if complete:
                value=join_visible(out)
                if valid(value):self.last_lookup_reason="applied";return value
                if value!=text:reasons.add("assembly")
        if role=='dialogue':
            if found:self.incomplete_pairs.add(item)
            self.last_lookup_reason=next((v for v in ("mixed_language","rejected","pending","ambiguous","filtered","line_layout","assembly") if v in reasons),"protected")
            return text
        old=Bank.lookup(self,role,text)
        if valid(old):self.last_lookup_reason="applied";return old
        self.last_lookup_reason=next((v for v in ("mixed_language","rejected","pending","ambiguous","filtered","line_layout","assembly") if v in reasons),"protected")
        return text

