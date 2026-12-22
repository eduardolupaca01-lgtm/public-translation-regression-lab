"""WOLF presentation and local OPUS; no changes to logic or game process."""
import re,json
from memoria import Bank,plain,SPEAKER,BAD,literal
from wolf_text import ESCAPE,LANGUAGE_IDS
from calidad_ja import JP,reflow_context,context_parts,join_visible

LABELS={
 'start':'Jugar','continue':'Seguir','game end':'Salir','quit game':'Salir',
 'new game':'Nuevo','load game':'Cargar','save game':'Guardar','item':'Objetos',
 'equip':'Equipo','save':'Guardar','load':'Cargar','system':'Sistema',
 'tutorial':'Tutorial','yes':'Sí','no':'No','title screen':'Título',
 'change settings':'Ajustes','settings':'Ajustes','options':'Opciones',
 'option':'Opción','quit':'Salir','exit':'Salir','back':'Volver','go back':'Volver',
 'confirm':'Aceptar','cancel':'Cancelar','delete':'Borrar','keyboard input':'Teclado',
 'lower':'minús.','upper':'MAYÚS.','case':'Letra','critical':'Crítico',
 'condition:':'Estado:','affection:':'Afecto:','interest:':'Interés:',
 'day':'Día','next':'Sig.','wary':'Cauta','change name':'Cambiar nombre',
 'sun':'Dom','mon':'Lun','tue':'Mar','wed':'Mié','thu':'Jue','fri':'Vie','sat':'Sáb',
 'you have nothing.':'No tienes nada.','no label':'Sin etiqueta',
 'escape success chance':'Prob. de huida','go for delivery':'Ir a entrega','stop':'Parar','to destination':'A destino',
 'food:':'Comida:','lord points:':'Puntos:',
 'info':'Info','renovate':'Renovar','go out':'Salir','view events':'Eventos','sleep':'Dormir',
 'bulletin board':'Tablón','reservations':'Reservas','facilities':'Instalaciones','my room':'Mi cuarto','late night':'Madrugada',
}
# A standalone speaker line followed by quoted speech is not dialogue.
ACTOR=re.compile(r"^((?:[A-ZÀ-Ü][A-Za-zÀ-ÿ'-]{1,23}(?: [A-ZÀ-Ü][A-Za-zÀ-ÿ'-]{1,23}){0,2}|[ぁ-ヿ一-鿿]{1,12}))(\r?\n)(?=[\t ]*[“\"「『])")
COLON_ACTOR=re.compile(r"^([A-ZÀ-Üぁ-ヿ一-鿿][A-Za-zÀ-ÿぁ-ヿ一-鿿 ・.'’-]{0,34})[:：][ \t]*(?:\r\n|\n|\r)")
AT_ACTOR=re.compile(r"^[＠@]([A-Za-zÀ-ÿぁ-ヿ一-鿿 ・.'’-]{1,35})(?:\r\n|\n|\r)")
NARRATION=re.compile(r'^[>＞]+[ \t]*')
HONORIFIC=re.compile(r'-(?:kun|chan|san|sama|sensei|senpai)[.!?,…]*\Z',re.I)
BREAKS=re.compile(r'(\r\n|\r|\n)')
# Structurally selected display slots are already proven to be text. The
# shared filter treats natural phrases like "let your friend" as JavaScript.
# Keep all path/control/punctuation checks, but not bare English keywords.
WOLF_BAD=re.compile(BAD.pattern.split(r'|\b(?:function|var|const|let|return|',1)[0],BAD.flags)
def wolf_plain(text):
    return (2<=len(text)<=400 or bool(literal(text))) and not WOLF_BAD.search(text) and bool(re.search('[a-zA-Zぁ-ヿ一-鿿]',text))

def speaker(text):
    # Preserve optional leading formatting and speaker line together.
    pos=0
    while (match:=ESCAPE.match(text,pos)) is not None:pos=match.end()
    tail=text[pos:];m=COLON_ACTOR.match(tail) or SPEAKER.match(tail) or ACTOR.match(tail) or AT_ACTOR.match(tail)
    return text[:pos+m.end()] if m else ''
def parts(text):
    prefix=speaker(text)
    if prefix:yield False,prefix;text=text[len(prefix):]
    for i,part in enumerate(re.split('('+ESCAPE.pattern+')',text)):
        if not part:continue
        if i%2:yield False,part;continue
        for j,line in enumerate(BREAKS.split(part)):
            if j%2 or not line.strip():yield False,line;continue
            if line!=line.lstrip():yield False,line[:len(line)-len(line.lstrip())]
            visible=line.strip()
            # A leading narration glyph is presentation, not a script expression.
            marker=NARRATION.match(visible)
            if marker and len(visible)>marker.end()+2:
                yield False,marker[0];visible=visible[marker.end():]
            if i>=2 and HONORIFIC.fullmatch(visible):
                yield False,visible
                if line!=line.rstrip():yield False,line[len(line.rstrip()):]
                continue
            # A complete visible [sentence] is punctuation, not a WOLF
            # escape/variable. Keep the brackets byte-for-byte; never unwrap
            # identifier-like bracket tokens or speaker labels.
            match=re.fullmatch(r'\[([A-Za-z][^\[\]\r\n]{3,399})\]',visible)
            if match and ' ' in match[1] and wolf_plain(match[1]):
                yield False,'[';yield True,match[1];yield False,']'
            else:yield True,visible
            if line!=line.rstrip():yield False,line[len(line.rstrip()):]
def units(text,role):
    # Merge incomplete English lines without crossing control codes or pages.
    p=list(parts(text));i=0
    while i<len(p):
        active,src=p[i];key=src;j=i
        if active and role=='dialogue':
            while j+2<len(p) and not p[j+1][0] and BREAKS.fullmatch(p[j+1][1]) and p[j+2][0] and not re.search(r'[.!?…。！？]["”」』]?$',key) and len(key)+len(p[j+2][1])<400:
                src+=p[j+1][1]+p[j+2][1];key+=' '+p[j+2][1];j+=2
        yield active,src,key;i=j+1
ENGLISH_MARKERS=frozenset(("the","you","your","you're","you've","they","their","this","that","these","those","with","without","don't","doesn't","didn't","would","could","should","have","has","had","there","were","what","when","where","which","from","because","will","won't","can't","cannot","not"))
def english_residual(source,target):
    # Reject only an intact English phrase copied from the source. Shared
    # international words, names and isolated ambiguous words are not evidence.
    if JP.search(source):return False
    tokens=lambda v:re.findall(r"[a-z]+(?:'[a-z]+)?",v.lower().replace('’',"'"))
    a=tokens(source);b=tokens(target)
    for n in (2,3,4):
        copied={tuple(a[i:i+n]) for i in range(len(a)-n+1) if sum(w in ENGLISH_MARKERS for w in a[i:i+n])>=(2 if n<=3 else 1)}
        if any(tuple(b[i:i+n]) in copied for i in range(len(b)-n+1)):return True
    return False

class WolfBank(Bank):
    def __init__(self,root,side,sha,stats,content_id=None):
        super().__init__(root,side,content_id or sha,stats)
        from wolf_memory import local_vault,legacy_rows
        self.vault=local_vault(content_id or sha,self.db,stats)
        self.legacy=legacy_rows(side,sha) if content_id and content_id!=sha else {}
        self.partial_pairs=set();self.incomplete_pairs=set()
        self.db.execute("CREATE TABLE IF NOT EXISTS wolf_fit(k TEXT,dst TEXT,PRIMARY KEY(k,dst))")
    def acceptable(self,src,dst):
        return super().acceptable(src,dst) and not english_residual(src,dst)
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
        active=[v for active,v in parts(source) if active and self.eligible(role,v)]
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
        return None
    def infer(self,items):
        items=list(items);before=set(self.rejected)
        super().infer(items)
        # Retry at most two newly rejected English segments with a different
        # search width. All old validators still apply; no forced translation.
        failed=[k for k in items if k in self.rejected and k not in before and not JP.search(k[1])][:2]
        if failed:
            from calidad_ja import candidates
            model,src,dst,eos=self.load('en')
            try:
                decoded=model.translate_batch([src.encode(k[1],out_type=str)+eos for k in failed],beam_size=5,num_hypotheses=5,max_decoding_length=192,no_repeat_ngram_size=3,repetition_penalty=1.06,max_batch_size=2)
                for item,result in zip(failed,decoded):
                    value=candidates(item[1],(dst.decode(h).strip() for h in result.hypotheses),self.acceptable,item[0])
                    if value:
                        self.rejected.discard(item);self.stats['rejected']=max(0,self.stats.get('rejected',0)-1);self.save_recovery(item,value)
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
    def protected(self,key):
        return (key.strip() in LANGUAGE_IDS or key.casefold() in self.names or
                bool(re.fullmatch(r'[0-9\W]+',key)) or key in ('HP','MP','SP','EXP','LV','OK'))
    def eligible(self,role,key):
        if self.protected(key):return False
        return (role=='choice' and key.casefold() in LABELS or bool(literal(key,role)) or wolf_plain(key) and
            (role=='choice' or JP.search(key) or ' ' in key or not re.fullmatch(r'[A-Z][a-z]+',key)
             or key.casefold() in ('hello','hi','hey','thanks','sorry','wait','stop','welcome','goodbye','yes','no','please','okay')))
    def native_keys(self,role,text):
        return list(dict.fromkeys((role,key) for active,_,key in units(text,role) if active and self.eligible(role,key)))
    def needs_translation(self,role,text):
        return any(active and not self.protected(key) and re.search(r'[A-Za-zぁ-ヿ一-鿿]',key) for active,key in parts(text))
    def segments(self,role,text):
        if not 1<=len(text)<=1200 or text.strip() in LANGUAGE_IDS:return []
        new=self.native_keys(role,text)
        if role=='dialogue':
            # Queue a whole contextual sentence first; independently cached
            # pieces are useful only when every visible fragment is ready.
            fallback=[(role,k) for active,k in parts(text) if active and self.eligible(role,k)]
            if new and all(self.prior(*k) for k in new):return new
            if fallback and all(self.prior(*k) for k in fallback):return fallback
            return list(dict.fromkeys(new+fallback))
        old=Bank.segments(self,role,text)
        return list(dict.fromkeys(k for k in new+old if k[1].strip() not in LANGUAGE_IDS))
    def prior(self,role,text):
        if text.strip() in LANGUAGE_IDS:return text
        if role=='choice' and text.casefold() in LABELS:
            k=role,text
            if k not in self.known:
                value=LABELS[text.casefold()]
                if text.isupper():value=value.upper()
                self.known[k]=value;self.stats['dictionary']+=1
            return self.known[k]
        value=super().prior(role,text)
        if value:return value
        # Old executable-keyed stores are migration sources only. Copy just
        # the exact requested text/role after normal validation, not entire DBs.
        legacy=self.legacy.get(self.key(role,text))
        if legacy and self.acceptable(text,legacy):
            from calidad_ja import quality_reason
            if not quality_reason(text,legacy,role):
                self.known[(role,text)]=legacy;self.outputs.add(legacy)
                self.db.execute('INSERT OR IGNORE INTO traduccion VALUES (?,?)',(self.key(role,text),legacy))
                self.stats['legacy_memory_imported']=self.stats.get('legacy_memory_imported',0)+1
                return legacy
        return value
    def lookup(self,role,text):
        item=(role,text);self.partial_pairs.discard(item);self.incomplete_pairs.discard(item)
        if text.strip() in LANGUAGE_IDS:return text
        actor=speaker(text)
        def valid(value):
            return (value and value!=text and ESCAPE.findall(value)==ESCAPE.findall(text) and
                    (not actor or value.startswith(actor)) and
                    not any(text.count(n)!=value.count(n) for n in re.findall(r"\b[A-Z][a-z]{2,}\b",text) if n.casefold() in self.names) and
                    len(value)<=max(35,int(len(text)*(4 if JP.search(text) else 1.8))))
        plans=[list(units(text,role))]
        if role=='dialogue':plans.append([(active,k,k) for active,k in parts(text)])
        found=False
        for plan in plans:
            out=[];complete=True
            for active,src,key in plan:
                if not active or self.protected(key):out.append(src);continue
                if self.eligible(role,key):
                    value=self.prior(role,key)
                    localized=reflow_context(src,key,value) if value and value!=key else None
                    if localized is not None:found=True;out.append(localized);continue
                # A linguistic fragment never ships mixed with a localized one.
                if role=='dialogue' and re.search(r'[A-Za-zぁ-ヿ一-鿿]',key):complete=False
                elif role!='dialogue' and self.eligible(role,key):complete=False
                out.append(src)
            if complete:
                value=join_visible(out)
                if valid(value):return value
        if role=='dialogue':
            if found:self.incomplete_pairs.add(item)
            return text
        old=Bank.lookup(self,role,text)
        if valid(old):return old
        return text
