"""In-memory OPUS review. Reads a pinned local server and never writes a game file."""
from pathlib import Path
import re,json,zipfile,hashlib
from core import require,ordinary,small,sha
from profiles import candidate,safe_translation,TOKEN,map_events,common_events

BASE_SHA='371a7008581ca712b42a2f1ac669ac8d2af8534ec924ea507b10d2d295384cd8'

def js_fields(blob):
    def unique(pairs):
        require(len(dict(pairs))==len(pairs),'CLAVE_DUPLICADA')
        return dict(pairs)
    doc=json.loads(blob,object_pairs_hook=unique)
    require(type(doc) is dict and len(doc)<5000)
    for key,role in [('dialogue','dialogue'),('choices','choice'),('menus','menu'),('descriptions','description')]:
        items=doc.get(key,{})
        if type(items)!=dict:continue
        for tag,value in items.items():
            if not re.fullmatch('[a-zA-Z0-9_.-]{1,120}',tag):continue
            if candidate(value,role):yield key+'.'+tag,role,value

def bakin_fields(blob,role,column,rows):
    """Read only user-designated plain text cells in a toolkit export."""
    from openpyxl import load_workbook
    import io
    require(role in ('dialogue','choice','menu','description') and 1<=column<=128 and 1<=rows[0]<=rows[1]<=50000 and rows[1]-rows[0]<100)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        require(len(z.infolist())<=128 and sum(e.file_size for e in z.infolist())<=32<<20,'LIBRO_GRANDE')
        require(not any('vba' in n.lower() or 'externallink' in n.lower() or 'embedding' in n.lower() for n in z.namelist()),'LIBRO_ACTIVO')
    wb=load_workbook(io.BytesIO(blob),read_only=True,data_only=False,keep_links=False)
    try:
        for row in wb.worksheets[0].iter_rows(min_row=rows[0],max_row=rows[1],min_col=column,max_col=column):
            cell=row[0]
            if cell.data_type=='s' and candidate(cell.value,role):
                yield cell.coordinate,role,cell.value
    finally:wb.close()

def wolf_fields(root):
    d=ordinary(root/'Data',True)
    loose=ordinary(d/'BasicData'/'CommonEvent.dat')
    folder=d/'MapData'
    maps=sorted(ordinary(folder,True).glob('*.mps')) if folder.exists() else []
    require(len(maps)<=2048)
    for p in [loose,*maps]:
        lines=[]
        try:(common_events if p==loose else map_events)(small(p,32<<20),lines)
        except (OSError,ValueError):continue
        for k,role,s in lines:yield p.name+' #'+str(k),role,s

def fields(index,path,params=None):
    if index==17:yield from wolf_fields(path.parent)
    if index==18:yield from bakin_fields(small(path,8<<20),*params)
    if index==19:
        for d in ('i18n','locales','assets/i18n','assets/locales'):
            for name in ('en.json','ja.json'):
                p=path.parent/d/name
                if p.is_file():
                    for k,r,v in js_fields(small(p,2<<20)):yield d+'/'+name+' '+k,r,v

def translate(server,rows):
    import sentencepiece as spm
    import ctranslate2 as ct
    require(ct.__version__=='4.6.0')
    results=[v for _,_,v in rows]
    with ordinary(server).open('rb') as file:
        require(hashlib.file_digest(file,'sha256').hexdigest()==BASE_SHA,'VERSION_SERVIDOR')
        file.seek(0)
        with zipfile.ZipFile(file) as z:
            for lang in ('en','ja'):
                selected=[i for i,(_,role,v) in enumerate(rows) if candidate(v,role) and len(v)<256 and not TOKEN.search(v)
                          and ('ja' if re.search('[ぁ-ヿ一-鿿]',v) else 'en')==lang]
                if not selected:continue
                prefix='models/opus_'+lang+'_es/'
                get=lambda name:z.read(prefix+name)
                src=spm.SentencePieceProcessor(model_proto=get('source.spm'))
                tgt=spm.SentencePieceProcessor(model_proto=get('target.spm'))
                files={k:get(k) for k in ('model.bin','config.json','shared_vocabulary.json','source_vocabulary.json','target_vocabulary.json','vocabulary.json') if prefix+k in z.namelist()}
                cfg=json.loads(files['config.json'])
                require(type(cfg.get('add_source_eos'))==bool)
                eos=[] if cfg['add_source_eos'] else [cfg['eos_token']]
                if eos:require(src.eos_id()>=0 and src.id_to_piece(src.eos_id())==eos[0])
                model=ct.Translator('Conectar_'+lang,files=files,device='cpu',compute_type='int8',intra_threads=2,inter_threads=1)
                batch=[src.encode(rows[i][2],out_type=str)+eos for i in selected]
                out=model.translate_batch(batch,beam_size=4,max_decoding_length=160,no_repeat_ngram_size=3,repetition_penalty=1.12)
                for i,answer in zip(selected,out,strict=True):
                    key,role,v=rows[i]
                    results[i]=safe_translation(v,tgt.decode(answer.hypotheses[0]).strip(),role,key,key)
                del model,files
    return results
