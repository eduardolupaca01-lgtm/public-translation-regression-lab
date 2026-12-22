"""WOLF presentation and local OPUS; no changes to logic or game process."""
import re,json
from memoria import Bank,plain,SPEAKER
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
}
# A standalone speaker line followed by quoted speech is not dialogue.
ACTOR=re.compile(r"^((?:[A-ZÀ-Ü][A-Za-zÀ-ÿ'-]{1,23}(?: [A-ZÀ-Ü][A-Za-zÀ-ÿ'-]{1,23}){0,2}|[ぁ-ヿ一-鿿]{1,12}))(\r?\n)(?=[\t ]*[“\"「『])")
BREAKS=re.compile(r'(\r\n|\r|\n)')
def speaker(text):
    # Preserve optional leading formatting and speaker line together.
    pos=0
    while (match:=ESCAPE.match(text,pos)) is not None:pos=match.end()
    tail=text[pos:];m=SPEAKER.match(tail) or ACTOR.match(tail)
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
            # A complete visible [sentence] is punctuation, not a WOLF
            # escape/variable. Keep the brackets byte-for-byte; never unwrap
            # identifier-like bracket tokens or speaker labels.
            match=re.fullmatch(r'\[([A-Za-z][^\[\]\r\n]{3,399})\]',visible)
            if match and ' ' in match[1] and plain(match[1]):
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
class WolfBank(Bank):
    def __init__(self,root,side,sha,stats):
        super().__init__(root,side,sha,stats)
        from wolf_memory import local_vault
        self.vault=local_vault(sha,self.db,stats)
    def infer(self,items):
        super().infer(items)
        if self.vault:self.vault.checkpoint()
    def close(self):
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
    def native_keys(self,role,text):
        return list(dict.fromkeys((role,key) for active,_,key in units(text,role)
            if active and key.strip() not in LANGUAGE_IDS and key.casefold() not in self.names and (role=='choice' and key.casefold() in LABELS or plain(key) and
            (role=='choice' or JP.search(key) or ' ' in key or not re.fullmatch(r'[A-Z][a-z]+',key)))))
    def segments(self,role,text):
        if not 1<=len(text)<=1200 or text.strip() in LANGUAGE_IDS:return []
        new=self.native_keys(role,text)
        old=Bank.segments(self,role,text)
        # A soft-wrapped sentence needs one contextual translation, even if
        # both individual lines already have legacy cached translations.
        if new and all(self.prior(*k) for k in new):return new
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
        return super().prior(role,text)
    def lookup(self,role,text):
        if text.strip() in LANGUAGE_IDS:return text
        keys=set(self.native_keys(role,text))
        actor=speaker(text)
        if keys:
            output=[];complete=True
            for active,src,key in units(text,role):
                if active and (role,key) in keys:
                    value=self.prior(role,key)
                    localized=reflow_context(src,key,value) if value else None
                    if localized is None:complete=False;break
                    output.append(localized)
                else:output.append(src)
            if complete:
                value=join_visible(output)
                if (ESCAPE.findall(value)==ESCAPE.findall(text) and (not actor or value.startswith(actor)) and
                    not any(text.count(n)!=value.count(n) for n in re.findall(r"\b[A-Z][a-z]{2,}\b",text) if n.casefold() in self.names) and
                    len(value)<=max(35,int(len(text)*(4 if JP.search(text) else 1.8)))):
                    return value
        old=Bank.lookup(self,role,text)
        if old and old!=text and ESCAPE.findall(old)==ESCAPE.findall(text) and (not actor or old.startswith(actor)):
            return old
        return text
