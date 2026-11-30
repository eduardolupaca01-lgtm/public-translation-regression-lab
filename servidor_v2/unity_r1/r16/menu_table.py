"""R16: documented startup-table route, restricted to two visible setup labels.
No third-party code is imported. Only an isolated, publisher-pinned QA copy
is edited; this is not a production install route.
"""
import hashlib,json,re,sys,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for name in ("r2","r8","r14"):sys.path.insert(0,str(HERE.parent/name))
from unity_pipeline import valid
from player import digest,relative_parts,ordinary
from release_probe import PINS
KEYS=("exit","hiddenFolders")
ANCHORS={"exit":r"^(?:salir|salida)$","hiddenFolders":r"carpet.*ocult|ocult.*carpet"}
MENU_SUFFIX="DaggerfallUnity_Data/StreamingAssets/Text/MainMenu.txt"
SCHEMA="ia-unity-r16-setup-visual-v1"

def sha(raw):return hashlib.sha256(raw).hexdigest()

def read_menu(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=256*1024:raise ValueError("menu-size")
    text=raw.decode("utf-8-sig")
    rows={};found=False
    for line in text.splitlines(keepends=True):
        clean=line.strip()
        if not clean or clean.startswith("-"):continue
        if clean=="schema: *key,text":
            if found:raise ValueError("duplicate-schema")
            found=True;continue
        if not found:raise ValueError("schema-before-rows")
        key,sep,value=clean.partition(",")
        if not sep or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*",key.strip()) or key.strip() in rows:
            raise ValueError("menu-row")
        rows[key.strip()]=value.strip()
    if not found or not set(KEYS).issubset(rows):raise ValueError("required-keys")
    return rows

def safe_answer(key,source,answer):
    return (isinstance(answer,str) and 0<len(answer)<=80 and answer==answer.strip() and
            not any(c in answer for c in (",","\r","\n","\0","//","\\","<",">","{","}")) and
            valid(source,answer) and re.search(ANCHORS[key],answer,re.I) is not None)

def translate(raw,infer):
    rows=read_menu(raw)
    translations={}
    for key in KEYS:
        answer=infer("en",rows[key]).strip()
        if not safe_answer(key,rows[key],answer):raise ValueError("semantic-hold:"+key)
        translations[key]=answer
    return {"schema":SCHEMA,"source_sha256":sha(raw),"source":{k:rows[k] for k in KEYS},
            "translated":translations,"actual_model":True,"native_certified":False}

def apply(raw,plan,keys=KEYS):
    keys=tuple(keys)
    if not keys or len(keys)!=len(set(keys)) or not set(keys).issubset(KEYS):raise ValueError("selected-keys")
    if set(plan)!={"schema","source_sha256","source","translated","actual_model","native_certified"} or plan["schema"]!=SCHEMA or plan["source_sha256"]!=sha(raw) or plan["actual_model"] is not True or plan["native_certified"] is not False:
        raise ValueError("plan-shape")
    rows=read_menu(raw)
    if plan["source"]!={k:rows[k] for k in KEYS} or set(plan["translated"])!=set(KEYS):raise ValueError("plan-identity")
    for key in KEYS:
        if not safe_answer(key,rows[key],plan["translated"][key]):raise ValueError("plan-answer")
    bom=b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
    text=raw.decode("utf-8-sig")
    out=[]
    for line in text.splitlines(keepends=True):
        key=line.partition(",")[0].strip()
        if key not in keys:out.append(line);continue
        m=re.fullmatch(r"([ \t]*[A-Za-z][A-Za-z0-9_]*,[ \t]*)([^\r\n]*)(\r\n|\r|\n)?",line)
        if not m or m.group(2).strip()!=rows[key]:raise ValueError("selected-row-shape")
        trailing=m.group(2)[len(m.group(2).rstrip(" \t")):]
        out.append(m.group(1)+plan["translated"][key]+trailing+(m.group(3) or ""))
    result=bom+"".join(out).encode("utf8")
    wanted=dict(rows);wanted.update({k:plan["translated"][k] for k in keys})
    if read_menu(result)!=wanted:raise ValueError("changed-unselected-row")
    return result

def archive_menu(archive):
    _,size,pin=PINS["x64"]
    if not ordinary(archive) or archive.stat().st_size!=size or digest(archive)!=pin:raise ValueError("publisher-pin")
    with zipfile.ZipFile(archive) as z:
        entries=[i for i in z.infolist() if not i.is_dir() and i.filename.endswith(MENU_SUFFIX)]
        if len(entries)!=1 or entries[0].file_size>256*1024:raise ValueError("menu-archive")
        relative_parts(entries[0].filename)
        return z.read(entries[0])
