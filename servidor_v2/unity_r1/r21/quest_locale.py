"""R21: documented native quest localization sidecar, not quest logic rewriting.
The original publisher archive is the source. Only reviewed centered messages
are admitted; QBN and the original quest file are never changed.
"""
import hashlib,json,re,sys,textwrap,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14"):sys.path.insert(0,str(HERE.parent/part))
from unity_pipeline import Queue,valid
from segmented_queue import run_slice
from loose_catalog import _write_new
from release_probe import PINS
from player import ordinary,digest,relative_parts
from installer import sidecar,operation_lock,canonical
QUEST="_TUTOR__"
SUFFIX="DaggerfallUnity_Data/StreamingAssets/Quests/"+QUEST+".txt"
DEST="DaggerfallUnity_Data/StreamingAssets/Text/Quests/"+QUEST+"-LOC.txt"
# Independent semantic anchors are minimum checks, not target answers.
RULES={
 1010:("tutorial","jug|partida","notas|apunt","quier|dese"),
 1013:("inventario","armadura","arma","material","segundo","tutorial"),
 1015:("arma","retras|demora|tiempo|esper","pu[nñ]o|mano","ataqu","segundo","tutorial"),
 1020:("descans|repos","salud","resist|energ|aguante","magia|m[aá]gic","segundo","tutorial"),
 1030:("guard|salv","juego|partida","avanz","segundo","tutorial"),
 1057:("tutorial","mec[aá]nic|mecanism","jugador","mod","obsesi[oó]n"),
}
HEADER=re.compile(r"^(Message|QuestLogEntry):\s*(?:\[(\d+)\]|(\d+))\s*$")
# Fixed physical key names and game names, not arbitrary user text.
CONTROL=re.compile(r"->|\b(?:Daggerfall Unity|Daggerfall|Escape|Backspace|Mouse1|WASD|F(?:[1-9]|1[0-2])|Z|R|Q|No)\b")
TOKEN=re.compile(r"\{ia_quest_(\d+)\}")
SCHEMA="ia-unity-r21-quest-locale-v1"
MAX_BYTES=256*1024
WIDTH=55
MAX_LINES=24

def sha(raw):return hashlib.sha256(raw).hexdigest()
def parse(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_BYTES:raise ValueError("quest-size")
    s=raw.decode("utf-8-sig")
    lines=s.splitlines()
    if lines.count("QRC:")!=1 or lines.count("QBN:")!=1 or lines.count("Quest: "+QUEST)!=1:raise ValueError("quest-identity")
    qrc,qbn=lines.index("QRC:"),lines.index("QBN:")
    if qrc>=qbn or "DisplayName: Tutorial" not in lines[:qrc]:raise ValueError("quest-sections")
    result={};i=qrc+1
    while i<qbn:
        m=HEADER.fullmatch(lines[i].strip())
        if not m:i+=1;continue
        key=int(m.group(2) or m.group(3))
        if key not in RULES:i+=1;continue
        if key in result:raise ValueError("duplicate-message")
        header=lines[i].strip();i+=1
        body=[]
        while i<qbn and lines[i].strip() and not lines[i].lstrip().startswith("--"):
            line=lines[i].strip()
            if not line.startswith("<ce>"):raise ValueError("non-centered-selected-message")
            body.append(line[4:].strip());i+=1
        if not body or len(body)>MAX_LINES:raise ValueError("message-body")
        # <ce> empty lines delimit paragraphs. Reflow only within a paragraph.
        paragraphs=[];current=[]
        for line in body:
            if line:current.append(line)
            elif current:paragraphs.append(" ".join(current));current=[]
        if current:paragraphs.append(" ".join(current))
        if not paragraphs:raise ValueError("empty-message")
        result[key]=(header,tuple(paragraphs))
    if set(result)!=set(RULES):raise ValueError("missing-selected-message")
    return result

def mask(text):
    if any(c in text.replace("->","") for c in "<>{}%\r\n\0"):raise ValueError("unsupported-message-control")
    tokens=[]
    def replace(m):
        tokens.append(m.group());return "{ia_quest_"+str(len(tokens)-1)+"}"
    return CONTROL.sub(replace,text),tuple(tokens)

def reconstruct(source,answer):
    masked,items=mask(source)
    if not isinstance(answer,str) or not valid(masked,answer):raise ValueError("message-structure")
    seen=[]
    def replace(m):
        n=int(m.group(1))
        if n!=len(seen) or n>=len(items):raise ValueError("control-order")
        seen.append(n);return items[n]
    out=TOKEN.sub(replace,answer)
    if len(seen)!=len(items) or mask(out)!=(answer,items):raise ValueError("control-drift")
    return out

def validate_paragraph(source,answer):
    masked,items=mask(answer)
    if reconstruct(source,masked)!=answer:raise ValueError("paragraph-control-drift")
    return answer

def wrap(paragraphs):
    out=[]
    for i,p in enumerate(paragraphs):
        if i:out.append("<ce>")
        # Preserve every word; this is a character budget, NOT pixel proof.
        if not p or p!=p.strip() or any(c in p.replace("->","") for c in "\r\n\0<>") or len(p)>4000:
            raise ValueError("paragraph-shape")
        if any(len(word)>WIDTH for word in p.split()):raise ValueError("unbreakable-word")
        lines=textwrap.wrap(p,width=WIDTH,break_long_words=False,break_on_hyphens=False,replace_whitespace=False)
        if " ".join(lines)!=" ".join(p.split()):raise ValueError("wrap-loss")
        out.extend("<ce> "+line for line in lines)
    if len(out)>MAX_LINES:raise ValueError("page-budget-hold")
    return out

def render(raw,plan):
    source=parse(raw)
    if not isinstance(plan,dict) or set(plan)!={"schema","source_sha256","messages"} or plan["schema"]!=SCHEMA or plan["source_sha256"]!=sha(raw):raise ValueError("plan-identity")
    messages=plan["messages"]
    if not isinstance(messages,dict) or set(messages)!={str(x) for x in RULES}:raise ValueError("plan-scope")
    lines=["Quest: "+QUEST,"DisplayName: Tutorial","QRC:",""]
    for key in RULES:
        header,original=source[key];answers=messages[str(key)]
        if not isinstance(answers,list) or len(answers)!=len(original):raise ValueError("paragraph-count")
        for a,b in zip(original,answers):validate_paragraph(a,b)
        if not all(re.search(anchor," ".join(answers),re.I) for anchor in RULES[key]):raise ValueError("semantic-anchor:"+str(key))
        lines.extend([header,*wrap(answers),""])
    result=("\n".join(lines)+"\n").encode("utf8")
    if b"QBN:" in result or len(result)>MAX_BYTES:raise ValueError("logic-in-localization")
    return result

def prepare(root,raw,client,model,on_case=None):
    source=parse(raw);q=Queue(root);jobs={}
    try:
        for key,(_,paragraphs) in source.items():
            jobs[key]=[]
            for i,paragraph in enumerate(paragraphs):
                masked,_=mask(paragraph)
                jobs[key].append(q.enqueue(json.dumps(["dfu-r21-quest",QUEST,key,i],separators=(",",":")),"en",masked,model=model,priority=0))
        for _ in range(2000):
            if run_slice(q,client,model=model)=="idle":break
        messages={};fail={}
        for key,(_,paragraphs) in source.items():
            try:
                answers=[reconstruct(p,q.get(job)) for p,job in zip(paragraphs,jobs[key])]
                if on_case is not None:on_case(key,answers)
                if not all(re.search(a," ".join(answers),re.I) for a in RULES[key]):raise ValueError("semantic-anchor")
                wrap(answers)
                messages[str(key)]=answers
            except (ValueError,TypeError) as e:fail[str(key)]=str(e)
        return {"schema":SCHEMA,"source_sha256":sha(raw),"messages":messages},fail
    finally:q.close()

def archive_quest(archive,arch="x64"):
    _,size,pin=PINS[arch]
    if not ordinary(archive) or archive.stat().st_size!=size or digest(archive)!=pin:raise ValueError("publisher-pin")
    with zipfile.ZipFile(archive) as z:
        entries=[i for i in z.infolist() if not i.is_dir() and i.filename.endswith(SUFFIX)]
        if len(entries)!=1 or not 0<entries[0].file_size<=MAX_BYTES:raise ValueError("quest-archive")
        relative_parts(entries[0].filename)
        return z.read(entries[0])

def publish(root,raw,plan):
    # Internal disposable QA copy only; do not claim universal installation.
    root=Path(root).resolve(strict=True)
    source=root/SUFFIX
    if not ordinary(source) or source.read_bytes()!=raw:raise ValueError("source-changed")
    target=root/DEST
    if not ordinary(target.parent,True):raise ValueError("native-quest-folder")
    data=render(raw,plan);side=sidecar(root,True);rec=side/"r21-quest-receipt.json"
    proof=canonical({"schema":SCHEMA,"source":sha(raw),"target":DEST,"output":sha(data)})
    with operation_lock(side):
        if not ordinary(source) or source.read_bytes()!=raw:raise ValueError("source-changed")
        if rec.exists() or rec.is_symlink():
            if not ordinary(rec) or rec.read_bytes()!=proof:raise ValueError("quest-receipt-conflict")
        elif target.exists() or target.is_symlink():raise ValueError("foreign-quest-localization")
        else:_write_new(rec,proof)
        if target.exists() or target.is_symlink():
            if not ordinary(target) or target.read_bytes()!=data:raise ValueError("quest-localization-changed")
            return "already-installed"
        _write_new(target,data);return "installed"

def restore(root,raw,plan):
    root=Path(root).resolve(strict=True);source=root/SUFFIX;target=root/DEST
    data=render(raw,plan);side=sidecar(root);rec=side/"r21-quest-receipt.json"
    proof=canonical({"schema":SCHEMA,"source":sha(raw),"target":DEST,"output":sha(data)})
    with operation_lock(side):
        if not ordinary(source) or source.read_bytes()!=raw or not ordinary(rec) or rec.read_bytes()!=proof:raise ValueError("quest-receipt-conflict")
        if not target.exists() and not target.is_symlink():return "not-installed"
        if not ordinary(target) or target.read_bytes()!=data:raise ValueError("quest-localization-changed")
        target.unlink();return "restored"
