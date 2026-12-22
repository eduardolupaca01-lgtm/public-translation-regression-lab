"""Memoria local por perfil y versión, separada de los datos del juego."""
import hashlib,json,re,sqlite3
from pathlib import Path
from regiones import UI
from calidad_ja import JP,literal,quality_reason,candidates,area_name,area_value,context_parts,reflow_context,fragment_input,fragment_output,repair_anchors,model_input,retry_input,repair_candidate,dialogue_cache,join_visible,numeric_signature,recovery_inputs,fallback_clauses,truncated_ja
CONTROL=re.compile(r'(\r\n|[\r\n]|\\n(?=$|[^A-Za-z0-9_\[])|\\(?:[a-zA-Z]{1,12}\[[0-9,+\- :]{1,36}\]|[.!|><^]|E(?![A-Za-z[]))|%\d*\$?[dsif]|\{[A-Za-z_]\w{0,32}\}|@[0-9]+(?=\r?\n))')
SPEAKER=re.compile(r"^(?:\[([A-Za-zÀ-ÿぁ-ヿ一-鿿 ・.'’-]{1,35})\][ \t]*\r?\n|([A-Z][a-zA-Z'-]{1,20}(?: [A-Z][a-zA-Z'-]{1,20})?)(?:\s*:\s+|\s+\(\s*))")
BAD=re.compile(r'[\\/\[\]{}$%<>_@#=|;^\x60\x00-\x1f]|\w+\.\w{2,5}\b|[A-Za-z0-9_]\(|\b(?:https?|data|file):|\b(?:function|var|const|let|return|import|class|eval|goto|switch|call|script|cmd)\s+[a-zA-Z_]\w*',re.I)
def plain(text):
    return ((len(text)>=2 or literal(text)) and len(text)<=400 and not BAD.search(text) and bool(re.search('[a-zA-Zぁ-ヿ一-鿿]',text)))
def allowed(src,dst):
    return (isinstance(dst,str) and not quality_reason(src,dst) and plain(dst) and src.casefold()!=dst.casefold()
        and len(dst)<=max(24,len(src)*(4 if JP.search(src) else 2)+5) and numeric_signature(src)==numeric_signature(dst)
        and not re.search(r'(\b\w+\b)(?:\s+\1){3,}',dst,re.I))
def pieces(text):
    speaker=SPEAKER.match(text)
    if speaker:yield False,speaker[0];text=text[speaker.end():]
    for i,v in enumerate(CONTROL.split(text)):
        if not v:continue
        if i%2 or not v.strip():yield False,v;continue
        before=v[:len(v)-len(v.lstrip())];after=v[len(v.rstrip()):]
        yield False,before
        yield True,v.strip()
        yield False,after

class Bank:
    def __init__(self,root,side,sha,stats):
        self.root=Path(root);self.stats=stats
        self.names=set();self.known={};self.rejected=set();self.rejected_reasons={};self.context_units={}
        self.db=sqlite3.connect(str(Path(side)/('memoria-3-'+sha+'.sqlite')))
        self.db.execute('CREATE TABLE IF NOT EXISTS traduccion(k TEXT PRIMARY KEY,dst TEXT NOT NULL)')
        self.models={};self.outputs=set()
    def load(self,lang):
        if lang in self.models:return self.models[lang]
        import ctranslate2 as ct,sentencepiece as sp
        path=self.root/'models'/('opus_'+lang+'_es')
        src=sp.SentencePieceProcessor(model_file=str(path/'source.spm'))
        dst=sp.SentencePieceProcessor(model_file=str(path/'target.spm'))
        cfg=json.loads((path/'config.json').read_bytes())
        eos=[] if cfg['add_source_eos'] else [cfg['eos_token']]
        self.models[lang]=(ct.Translator(str(path),device='cpu',compute_type='int8',intra_threads=2,inter_threads=1),src,dst,eos)
        self.stats['ready']=True;self.stats['state']='ready'
        return self.models[lang]
    def key(self,role,text):
        prefix='n3/opus-4.8-dialogue/' if dialogue_cache(role,text) else 'n3/opus-4.6/'
        return hashlib.sha256((prefix+role+'\0'+text).encode()).hexdigest()
    def remember_context(self,role,parts):
        for active,original,key in parts:
            if active and original!=key:
                from calidad_ja import LINEBREAK
                units=[v.strip() for v in LINEBREAK.split(original) if v.strip()]
                if 2<=len(units)<=4:self.context_units[(role,key)]=units
    def recover(self,item,validator):
        role,source=item
        if not JP.search(source):return None
        m,src,dst,eos=self.load("ja")
        def decode(rows,beam=4):
            return m.translate_batch([src.encode(t,out_type=str)+eos for t in rows],beam_size=beam,num_hypotheses=min(beam,4),max_decoding_length=400,no_repeat_ngram_size=3,repetition_penalty=1.08,max_batch_size=6)
        def select(text,result,valid):
            return candidates(text,(repair_candidate(text,dst.decode(h).strip(),role) for h in result.hypotheses),valid,role)
        variants=recovery_inputs(source,role)
        if variants:
            for result in decode(variants):
                value=select(source,result,validator)
                if value:return value
        # Solo aplicar una combinación si TODAS las cláusulas son válidas,
        # conservan números y superan también la validación del bloque entero.
        if role=="dialogue":
            units=self.context_units.get(item) or fallback_clauses(source)
            if units and all(len(t)<len(source) for t in units):
                values=[]
                for text,result in zip(units,decode([model_input(t,role) for t in units])):
                    value=select(text,result,validator)
                    if not value:break
                    values.append(value)
                if len(values)==len(units):
                    value=' '.join(values)
                    if validator(source,value) and not quality_reason(source,value,role):return value
        return None
    def save_recovery(self,item,value):
        self.stats['translated']+=1;self.stats['recovered']=self.stats.get('recovered',0)+1
        self.known[item]=value;self.outputs.add(value)
        self.db.execute('INSERT OR REPLACE INTO traduccion VALUES (?,?)',(self.key(*item),value))
    def explain(self,role,text):
        keys=self.segments(role,text)
        if not keys:return "FILTERED_OR_CONTROL"
        if any(k in self.rejected for k in keys):return "MODEL_REJECTED"
        if any(not self.prior(*k) for k in keys):return "NO_RESULT"
        return "PRESENTATION_STRUCTURE"
    def segments(self,role,text):
        if role in ('choice','dialogue') and literal(text,role):return [(role,text)]
        area=area_name(text,role)
        if area:return [(role,area)]
        if role not in ('choice','dialogue') or not 1<len(text)<=1200 or text in self.outputs:return []
        parts=list(context_parts(pieces(text),role))
        self.remember_context(role,parts)
        if any(active and BAD.search(t) for active,_,t in parts):return []
        return [(role,t) for active,_,t in parts if active and plain(t) and t.casefold() not in self.names and
            (t.casefold() in UI or JP.search(t) or ' ' in t or not re.fullmatch(r'[A-Z][a-z]+',t))]
    def acceptable(self,src,dst):return allowed(src,dst)
    def prior(self,role,text):
        k=(role,text)
        if k in self.known:return self.known[k]
        dst=literal(text,role) or UI.get(text.casefold())
        if dst and (literal(text,role)==dst or self.acceptable(text,dst)):
            self.stats['dictionary']+=1;self.known[k]=dst;self.outputs.add(dst);return dst
        row=self.db.execute('SELECT dst FROM traduccion WHERE k=?',(self.key(*k),)).fetchone()
        if row and self.acceptable(text,row[0]) and not quality_reason(text,row[0],role):
            self.stats['cached']+=1;self.known[k]=row[0];self.outputs.add(row[0]);return row[0]
        self.known[k]=None
    def infer(self,items):
        items=list(dict.fromkeys(t for t in items if t not in self.rejected and not self.prior(*t)))
        for lang in ('en','ja'):
            batch=[t for t in items if bool(JP.search(t[1]))==(lang=='ja')]
            if not batch:continue
            m,src,dst,eos=self.load(lang)
            inputs=[src.encode(model_input(t,r) if lang=="ja" else t,out_type=str)+eos for r,t in batch]
            results=m.translate_batch(inputs,beam_size=3,num_hypotheses=3,max_decoding_length=480 if lang=="ja" else 192,no_repeat_ngram_size=3,repetition_penalty=1.12,max_batch_size=6)
            def accept(item,result,alias=False):
                t=item[1];variants=[repair_candidate(t,dst.decode(h).strip(),item[0],alias) if lang=="ja" else dst.decode(h).strip() for h in result.hypotheses]
                value=candidates(t,variants,self.acceptable,item[0])
                remember=getattr(self,'remember_alternatives',None)
                if remember:remember(item,variants)
                if not value:return False
                self.stats['translated']+=1
                self.known[item]=value;self.outputs.add(value)
                self.db.execute('INSERT OR REPLACE INTO traduccion VALUES (?,?)',(self.key(*item),value))
                return True
            failed=[item for item,result in zip(batch,results) if not accept(item,result)]
            if lang=="ja" and failed:
                results=m.translate_batch([src.encode(retry_input(t,r),out_type=str)+eos for r,t in failed],beam_size=4,num_hypotheses=4,max_decoding_length=480,no_repeat_ngram_size=3,repetition_penalty=1.10,max_batch_size=6)
                failed=[item for item,result in zip(failed,results) if not accept(item,result,True)]
            for item in failed:
                value=self.recover(item,self.acceptable) if lang=="ja" else None
                if value:self.save_recovery(item,value)
                else:self.rejected.add(item);self.stats['rejected']+=1
            self.db.commit()
    def lookup(self,role,text):
        fixed=literal(text,role)
        if fixed:return self.prior(role,text) or fixed
        area=area_name(text,role)
        if area:return area_value(text,self.prior(role,area))
        keys=set(self.segments(role,text))
        if not keys:return text
        out=[]
        for active,original,t in context_parts(pieces(text),role):
            if active and (role,t) in keys:
                target=self.prior(role,t)
                if not target:
                    if role!="dialogue" or not JP.search(text) or (role,t) not in self.rejected:return text
                    out.append(original);continue
                localized=reflow_context(original,t,target)
                if localized is None:return text
                out.append(localized)
            else:out.append(original)
        value=join_visible(out)
        if CONTROL.findall(text)!=CONTROL.findall(value):return text
        if any(text.count(n)!=value.count(n) for n in re.findall(r"\b[A-Z][a-z]{2,}\b",text) if n.casefold() in self.names):return text
        if role=='choice' and len(value)>max(24,int(len(text)*(4 if JP.search(text) else 1.65))):return text
        if role=='dialogue' and (len(value)>max(35,int(len(text)*(4 if JP.search(text) else 1.65))) or truncated_ja(text,value,role)):return text
        return value
    def close(self):self.db.close()



