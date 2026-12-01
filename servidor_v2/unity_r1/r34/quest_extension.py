"""Additional native DFU localization, exact public source, no QBN edits.

R34 extends only the disposable R32 candidate. Original quest files and
the six already approved tutorial messages remain byte-identical.
"""
import hashlib,json,re,sys,unicodedata,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14","r21","r22"):
    sys.path.insert(0,str(HERE.parent/part))
import quest_locale as q21
from unity_pipeline import Queue
from unity_worker_client import PermanentError,TemporaryError
from release_probe import PINS,download
from player import ordinary,digest,inside,relative_parts

BASE="DaggerfallUnity_Data/StreamingAssets/"
FILES={"_BRISIEN":("320c077298e2d20907c92d8263c89922b61459c4","Lady Brisienna"),
       "_TUTOR__":("694829e0c881dc867b3d502b22abf2e839c45446","Tutorial")}
SPECS=(
 ("_BRISIEN",1025,"say","say 1025"),
 ("_TUTOR__",1012,"say","say 1012"),
 ("_TUTOR__",1025,"prompt","prompt 1025 yes _yes4_ no _no_"),
)
RULES={
 ("_BRISIEN",1025):(r"daggerfall",r"torment",r"cueva|caverna",r"emperador",r"barco|bote|embarc"),
 ("_TUTOR__",1012):(r"tecl|control",r"escape",r"wasd",r"mouse1",r"arma|ataqu",r"segundo"),
 ("_TUTOR__",1025):(r"hechiz|conjur|sortileg",r"backspace",r"libro|grimorio",r"\bq\b",r"segundo",r"lanz|conjur|ech"),
}
MAX=q21.MAX_BYTES
def sha(raw):return hashlib.sha256(raw).hexdigest()
def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD",text.casefold()) if not unicodedata.combining(c))
def verify_source(raw,name):
    if name not in FILES or not isinstance(raw,bytes) or not 0<len(raw)<=MAX:raise ValueError("r34-quest-source")
    pin,_=FILES[name]
    clean=raw.removeprefix(b"\xef\xbb\xbf").replace(b"\r\n",b"\n")
    if b"\r" in clean:raise ValueError("r34-quest-newline")
    if not any(hashlib.sha1(b"blob "+str(len(v)).encode("ascii")+b"\0"+v).hexdigest()==pin
               for v in (raw,clean,clean.replace(b"\n",b"\r\n"))):
        raise ValueError("r34-quest-blob:"+name)
    return clean.decode("utf8")
def row(raw,name,ident,kind,action):
    text=verify_source(raw,name);lines=text.splitlines()
    if lines.count("Quest: "+name)!=1 or lines.count("QRC:")!=1 or lines.count("QBN:")!=1:
        raise ValueError("r34-quest-sections")
    a,b=lines.index("QRC:"),lines.index("QBN:")
    if a>=b or "DisplayName: "+FILES[name][1] not in lines[:a] or not any(x.strip()==action for x in lines[b+1:]):
        raise ValueError("r34-quest-action")
    hits=[i for i in range(a+1,b) if re.fullmatch(r"Message:\s*"+str(ident),lines[i].strip())]
    if len(hits)!=1:raise ValueError("r34-message-id")
    paragraphs=[];words=[];count=0
    for line in lines[hits[0]+1:b]:
        line=line.strip()
        if not line or line.startswith("--"):break
        if not line.startswith("<ce>"):raise ValueError("r34-message-not-centered")
        count+=1
        if count>24:raise ValueError("r34-message-too-many-lines")
        line=line[4:].strip()
        if line:words.append(line)
        elif words:paragraphs.append(" ".join(words));words=[]
    if words:paragraphs.append(" ".join(words))
    if not paragraphs:raise ValueError("r34-empty-message")
    for p in paragraphs:q21.mask(p)
    return {"quest":name,"id":ident,"kind":kind,"header":lines[hits[0]].strip(),
            "source_sha256":sha(raw),"paragraphs":paragraphs}
def discover(raws):
    return [row(raws[name],name,ident,kind,action) for name,ident,kind,action in SPECS]
def source_files(root):
    return {name:inside(root,BASE+"Quests/"+name+".txt").read_bytes() for name in FILES}
def archive_sources(archive):
    _,size,pin=PINS["x64"]
    if not ordinary(archive) or archive.stat().st_size!=size or digest(archive)!=pin:raise ValueError("r34-dfu-archive")
    result={}
    with zipfile.ZipFile(archive) as z:
        for name in FILES:
            suffix=BASE+"Quests/"+name+".txt"
            hits=[x for x in z.infolist() if not x.is_dir() and x.filename.endswith(suffix)]
            if len(hits)!=1 or not 0<hits[0].file_size<=MAX:raise ValueError("r34-archive-quest")
            relative_parts(hits[0].filename)
            result[name]=z.read(hits[0])
    return result
def validate_rows(rows):
    if not isinstance(rows,list) or len(rows)!=3:raise ValueError("r34-mono-count")
    for value,(name,ident,kind,_) in zip(rows,SPECS,strict=True):
        if not isinstance(value,dict) or set(value)!={"quest","id","kind","header","source_sha256","paragraphs"}:
            raise ValueError("r34-mono-fields")
        if (value["quest"],value["id"],value["kind"])!=(name,ident,kind) or not re.fullmatch(r"Message:\s*"+str(ident),value["header"]):
            raise ValueError("r34-mono-identity")
        if not re.fullmatch(r"[a-f0-9]{64}",value["source_sha256"]):raise ValueError("r34-mono-source-pin")
        parts=value["paragraphs"]
        if not isinstance(parts,list) or not 1<=len(parts)<=8 or any(not isinstance(p,str) or not 0<len(p)<=4000 for p in parts):
            raise ValueError("r34-mono-paragraphs")
        for p in parts:q21.mask(p)
    if rows[1]["source_sha256"]!=rows[2]["source_sha256"]:raise ValueError("r34-tutorial-source-drift")
    return rows
def answer(row,paragraphs):
    if not isinstance(paragraphs,list) or len(paragraphs)!=len(row["paragraphs"]):raise ValueError("r34-paragraph-count")
    for original,value in zip(row["paragraphs"],paragraphs,strict=True):q21.validate_paragraph(original,value)
    content=fold(" ".join(paragraphs))
    if not all(re.search(p,content) for p in RULES[(row["quest"],row["id"])]):
        raise ValueError("r34-mono-semantic:"+row["quest"]+":"+str(row["id"]))
    q21.wrap(paragraphs)
    return paragraphs
def translate(root,rows,client,model):
    validate_rows(rows)
    q=Queue(root);jobs=[];work={};model=model+"-r34-dfu-whole-sentence-v1"
    try:
        for value in rows:
            grouped=[]
            for i,paragraph in enumerate(value["paragraphs"]):
                parts,outer=q21.sentences(paragraph);ids=[]
                for j,part in enumerate(parts):
                    masked,_=q21.mask(part)
                    context=json.dumps(["r34-dfu",value["quest"],value["id"],i,j,sha(paragraph.encode("utf8"))],separators=(",",":"))
                    key=q.enqueue(context,"en",masked,model=model,priority=0)
                    ids.append((part,key));work[key]=part
                grouped.append((ids,outer))
            jobs.append(grouped)
        for _ in range(256):
            claimed=q.claim(6,lease_seconds=300,model=model)
            if not claimed:break
            for key,lease,lang,masked,_ in claimed:
                try:
                    original=work[key];result=client.infer(lang,original).strip()
                    masked_answer,_=q21.mask(result)
                    if q21.reconstruct(original,masked_answer)!=result or not q.complete(key,lease,masked_answer):
                        raise ValueError("r34-sentence-contract")
                except TemporaryError:q.fail(key,lease,"temporary",retry=True)
                except (ValueError,TypeError,KeyError,PermanentError):q.fail(key,lease,"r34-sentence-rejected")
        result=[]
        for value,grouped in zip(rows,jobs,strict=True):
            paragraphs=[]
            for ids,outer in grouped:
                values=[]
                for part,key in ids:
                    cached=q.get(key)
                    if cached is None:raise ValueError("r34-sentence-incomplete:"+value["quest"]+":"+str(value["id"]))
                    values.append(q21.reconstruct(part,cached))
                p=" ".join(values);paragraphs.append("("+p+")" if outer else p)
            result.append({**value,"answers":answer(value,paragraphs)})
        return result
    finally:q.close()
def payloads(raws,old_plan,old_locale,rows):
    originals=discover(raws);validate_rows(originals)
    if [{k:v for k,v in item.items() if k!="answers"} for item in rows]!=originals:
        raise ValueError("r34-local-quest-identity")
    if q21.render(raws["_TUTOR__"],old_plan)!=old_locale:raise ValueError("r34-prior-locale-drift")
    result={}
    for name in FILES:
        items=[item for item in rows if item["quest"]==name]
        # New file for the story; append only the two missing tutorial
        # headers to the exact previously validated native locale.
        prefix=old_locale if name=="_TUTOR__" else (
            "Quest: "+name+"\nDisplayName: "+FILES[name][1]+"\nQRC:\n\n").encode("utf8")
        if b"QBN:" in prefix or not prefix.endswith(b"\n"):raise ValueError("r34-localization-format")
        lines=[]
        for item in items:
            header=item["header"]
            if any(re.fullmatch(r"Message:\s*"+str(item["id"]),l.strip()) for l in prefix.decode("utf8").splitlines()):
                raise ValueError("r34-overlapping-quest-message")
            lines.extend([header,*q21.wrap(answer(item,item["answers"])),""])
        data=prefix+("\n".join(lines)+"\n").encode("utf8")
        if len(data)>MAX or b"QBN:" in data:raise ValueError("r34-localization-logic")
        result[name]=data
    return result
