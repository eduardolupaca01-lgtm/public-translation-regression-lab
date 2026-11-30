"""R21: documented native quest localization sidecar, not quest logic rewriting.
The original publisher archive is the source. Only reviewed centered messages
are admitted; QBN and the original quest file are never changed.
"""
import hashlib,json,re,sys,textwrap,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for part in ("r2","r5","r8","r14"):sys.path.insert(0,str(HERE.parent/part))
from unity_pipeline import Queue,valid
from unity_worker_client import PermanentError,TemporaryError
from loose_catalog import _write_new
from release_probe import PINS
from player import ordinary,digest,relative_parts
from installer import sidecar,operation_lock,canonical
QUEST="_TUTOR__"
SUFFIX="DaggerfallUnity_Data/StreamingAssets/Quests/"+QUEST+".txt"
DEST="DaggerfallUnity_Data/StreamingAssets/Text/Quests/"+QUEST+"-LOC.txt"
# Independent semantic anchors are minimum checks, not target answers.
RULES={
 1010:("tutorial","jueg|jug|partida","notas|apunt","quier|dese","ense[ñn]|aprend"),
 1013:("inventario","armadura","arma","material","segundo","tutorial"),
 1015:("arma","retras|demora|tiempo|esper","pu[nñ]o|mano","ataqu","segundo","tutorial"),
 1020:("descans|repos","salud","resist|energ|aguante","magia|m[aá]gic","segundo","tutorial"),
 1030:("guard|salv","juego|partida","avanz","segundo","tutorial"),
 1057:("tutorial","mec[aá]nic|mecanism","jugador","mod","obsesi[oó]n"),
}
HEADER=re.compile(r"^(Message|QuestLogEntry):\s*(?:\[(\d+)\]|(\d+))\s*$")
# Fixed physical key names and game names, not arbitrary user text.
CONTROL=re.compile(r'->|\b(?:Daggerfall Unity|Daggerfall|Escape|Backspace|Mouse1|WASD|F(?:[1-9]|1[0-2])|Z|R|Q)\b|(?<=Press )No\b|(?<=")No(?=")|(?<=«)No(?=»)|(?<=“)No(?=”)|(?<=botón )No\b|(?<=boton )No\b|(?<=Pulsa )No\b|(?<=pulsa )No\b|(?<=Presiona )No\b|(?<=presiona )No\b')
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

# Explicit source-only disambiguation of known authored phrases. Physical key
# names are static public text, not player data. Translate complete sentences
# including the key to avoid dropping its verb. Only validated answers persist.
HINTS=(
    ("Press No to end tutorial.", 'Press the button labeled "No" to end the tutorial.'),
    ("Now press F6 to open your inventory.", "Press the F6 key now to open your inventory."),
    ("When it's ready, press Z to bring it out.", "When the weapon is ready, press the Z key to take it out of its sheath."),
    ("Swing Weapon button.", "weapon attack button."),
    ("(ie: Elven, Dwarven).", "(for example, elven or dwarven materials)."),
    ("at the bottom of the Controls screen, in Controls -> Advanced.", "at the bottom of the control settings screen, in Controls -> Advanced."),
    ("Press R to rest when", "Press the R key to rest when"),
    ("Press Escape and click on Save Game.", "Press the Escape key and click Save Game."),
    ("The Quicksave button, defined in Controls -> Advanced (at the bottom of the Controls screen) is something you can also use to save.",
     "You can also use the quick save button to save your game. This button is defined at the bottom of the Controls screen, in Controls -> Advanced."),
    ("Daggerfall is a game with many unique and intricate mechanics, so learn from other players about the game's quirks.",
     "Daggerfall has many unique and complex game mechanics. Learn from other players about the particular features of the game."),
)
def sentences(paragraph):
    hint=paragraph
    for original,replacement in HINTS:
        hint=hint.replace(original,replacement)
    masked,markers=mask(paragraph);adapted,am=mask(hint)
    from unity_pipeline import controls
    if am!=markers or controls(adapted)!=controls(masked):raise ValueError("source-hint-control-drift")
    # Parenthetical timed prompts remain parenthetical after reconstruction.
    outer=hint.startswith("(") and hint.endswith(")")
    body=hint[1:-1] if outer else hint
    parts=tuple(re.split(r"(?<=[.!?])\s+(?=[A-Z\"])",body))
    if not parts or any(not s.strip() or len(s)>400 for s in parts):raise ValueError("sentence-budget")
    return parts,outer

def semantic(key,original,answers):
    text=" ".join(answers)
    if not all(re.search(a,text,re.I) for a in RULES[key]):raise ValueError("semantic-anchor")
    # Reject incomplete instructions even when a literal key survives.
    for source,answer in zip(original,answers):
        if "Press No to end tutorial." in source and not re.search(r"(?:pulsa|presion|oprim|apriet|bot[oó]n|haz clic|haga clic)",answer,re.I):
            raise ValueError("button-action-missing")
        if "press Z to bring it out." in source:
            if not re.search(r"(?:pulsa|presion|oprim|apriet|tecla)[^.!?]{0,36}\bZ\b",answer,re.I):raise ValueError("weapon-key-action")
            if not re.search(r"sac|desenvain|desenfund|extra|despleg|empuñ|desenva|retir",answer,re.I):raise ValueError("weapon-draw-action")
        if "Press Escape and click on Save Game." in source and not re.search(r"(?:pulsa|presion|oprim|apriet|tecla)[^.!?]{0,36}\bEscape\b",answer,re.I):
            raise ValueError("save-key-action")
        if "Press R to rest" in source and not re.search(r"(?:pulsa|presion|oprim|apriet|tecla)[^.!?]{0,36}\bR\b",answer,re.I):
            raise ValueError("rest-key-action")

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
        semantic(key,original,answers)
        lines.extend([header,*wrap(answers),""])
    result=("\n".join(lines)+"\n").encode("utf8")
    if b"QBN:" in result or len(result)>MAX_BYTES:raise ValueError("logic-in-localization")
    return result

def prepare(root,raw,client,model,on_case=None):
    source=parse(raw);q=Queue(root);jobs={};work={}
    model=model+"-whole-sentence-v2"
    try:
        for key,(_,paragraphs) in source.items():
            jobs[key]=[]
            for i,paragraph in enumerate(paragraphs):
                parts,outer=sentences(paragraph);ids=[]
                for j,part in enumerate(parts):
                    masked,_=mask(part)
                    context=json.dumps(["dfu-r21-quest-whole",QUEST,key,i,j,sha(paragraph.encode("utf8"))],separators=(",",":"))
                    job=q.enqueue(context,"en",masked,model=model,priority=0)
                    work[job]=part;ids.append((part,job))
                jobs[key].append((ids,outer))
        # The queue stores the masked source and answer; the model receives
        # one complete static authored sentence with its original key names.
        for _ in range(2000):
            claimed=q.claim(6,lease_seconds=300,model=model)
            if not claimed:break
            for key,lease,lang,masked,_ in claimed:
                try:
                    part=work[key]
                    answer=client.infer(lang,part).strip()
                    result,_=mask(answer)
                    if reconstruct(part,result)!=answer or not q.complete(key,lease,result):
                        raise ValueError("sentence-control-drift")
                except TemporaryError:q.fail(key,lease,"temporary",retry=True)
                except (ValueError,TypeError,KeyError,PermanentError):q.fail(key,lease,"sentence-rejected")
        messages={};fail={}
        for key,(_,paragraphs) in source.items():
            try:
                answers=[]
                for paragraph,(ids,outer) in zip(paragraphs,jobs[key]):
                    values=[]
                    for part,job in ids:
                        value=q.get(job)
                        if value is None:raise ValueError("sentence-incomplete:"+str(len(answers))+":"+str(len(values)))
                        values.append(reconstruct(part,value))
                    answer=" ".join(values)
                    if outer:answer="("+answer+")"
                    validate_paragraph(paragraph,answer);answers.append(answer)
                if on_case is not None:on_case(key,answers)
                semantic(key,paragraphs,answers)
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
