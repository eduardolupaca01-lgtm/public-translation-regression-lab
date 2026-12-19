"""Read-only NeXAS 1.05 live-dialogue translation, isolated from other engines."""
from __future__ import annotations
import argparse, base64, hashlib, json, re, time, types, unicodedata
from pathlib import Path
from nexas_runtime import PROFILE, MARKER, Memory, fail, scan, verified_inputs, RESOURCE
from nexas_session import digest, is_link, write_json

def key(s):
    return re.sub(r"\s+", " ", MARKER.sub(" ", unicodedata.normalize("NFC",s))).strip()
# The actual renderer confirms visibility; the PAC catalog is still required.
# Additional unprefixed lines are accepted only if they resemble prose, not paths,
# symbols, resource identifiers, config values or unknown commands.
VISIBLE = re.compile(r"[A-Za-z]{2,}(?:[ \t]+[A-Za-z]{2,})+")
TAG = re.compile(r"@v[A-Z]{0,3}[0-9]{8}|@s[0-9]{4}|@i[0-9]{2}|@w[0-9]{4}|@[nake](?![A-Za-z0-9_])")
SPANISH = "áéíóúüñÁÉÍÓÚÜÑ¿¡"
GLYPHS = {c:0xa1+i for i,c in enumerate(SPANISH)}

def native_parts(text):
    if not text or len(text)>2048 or any(ord(c)<32 for c in text):return None
    parts=[];last=0
    for m in TAG.finditer(text):
        if last<m.start():parts.append((False,text[last:m.start()]))
        parts.append((True,m.group()));last=m.end()
    if last<len(text):parts.append((False,text[last:]))
    out=[]
    for protected,t in parts:
        if protected:out.append((True,t));continue
        if "@" in t or RESOURCE.search(t.strip()):return None
        left=len(t)-len(t.lstrip());body=t.strip();right=len(t)-len(t.rstrip())
        if not body:out.append((True,t));continue
        if left:out.append((True,t[:left]))
        if re.search(r"[A-Za-z]",body):out.append((False,body))
        else:out.append((True,body))
        if right:out.append((True,t[-right:]))
    return out if any(not p for p,_ in out) else None

def catalog_index(catalog):
    index={}
    for script,rows in catalog.values():
        for i,raw in enumerate(script.strings):
            text=raw.decode("cp932")
            if i not in rows and (not VISIBLE.search(text) or not native_parts(text)):continue
            s=key(text)
            if s and len(s)<=1800:index[s]=s
    return index

def encode_native(text,wide):
    # Dedicated one-byte proxy glyphs are rendered through GetGlyphOutlineW
    # only inside a verified translated object. Legacy path is safely ASCII.
    text=unicodedata.normalize("NFC",text).translate(str.maketrans({"‘":"'","’":"'","“":'"',"”":'"',"«":'"',"»":'"',"…":"...","–":"-","—":"-","\u00a0":" "}))
    text=re.sub(r"\s+"," ",text).strip()
    if not text or any(c in text for c in "@\\\x00"):return None
    b=bytearray()
    for c in text:
        if wide and c in GLYPHS:b.append(GLYPHS[c]);continue
        if not wide and c in "¿¡":continue
        for a in unicodedata.normalize("NFKD",c):
            if unicodedata.combining(a):continue
            if not 32<=ord(a)<=126:return None
            b.append(ord(a))
    return bytes(b) if b else None

def native_payload(parts,translations,wide):
    out=bytearray()
    for protected,s in parts:
        if protected:
            # Original engine controls, voice and layout are not synthesized.
            try:
                raw=s.encode("cp932","strict")
                # Never confuse original halfwidth Japanese with the Spanish proxy alphabet.
                if wide and any(0xa1<=b<=0xb0 for b in raw):return None
                out.extend(raw)
            except UnicodeError:return None
        else:
            encoded=encode_native(translations[s],wide)
            if not encoded:return None
            out.extend(encoded)
    return base64.b64encode(out).decode("ascii") if 0<len(out)<=2048 else None

def clean_translation(source,t,quality):
    if not isinstance(t,str) or quality("en",source,t):return None
    t=unicodedata.normalize("NFC",t).strip()
    if not t or len(t)>1800 or any(unicodedata.category(c).startswith("C") and c!="\n" for c in t):return None
    if not re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]",t):return None
    return t
def process_request(path,index,model,memory,quality):
    ident=path.stem
    result={"schema":"ia-nexas-live-v2","id":ident,"code":"unknown"}
    try:
        if not re.fullmatch("[0-9a-f]{64}",ident) or is_link(path) or path.stat().st_size>8192:return result
        req=json.loads(path.read_text("utf8"))
        raw=base64.b64decode(req["raw"],validate=True)
        if req["id"]!=ident or not 0<len(raw)<=2048 or hashlib.sha256(raw).hexdigest()!=ident:return result
        text=raw.decode("cp932","strict")
        s=index.get(key(text))
        if not s:return result
        parts=native_parts(text)
        if not parts:return result
    except (ValueError, KeyError, TypeError, OSError):return result
    try:
        all_cached=True;translations={};missing=[]
        for source in dict.fromkeys(t for p,t in parts if not p):
            cached=clean_translation(source,memory.get(source),quality)
            if cached:translations[source]=cached
            else:missing.append(source)
        if missing:
            all_cached=False
            for start in range(0,len(missing),6):
                batch=missing[start:start+6];new=model.translate_many("en",batch)
                if len(new)!=len(batch):result["code"]="error";return result
                for source,t in zip(batch,new):
                    t=clean_translation(source,t,quality)
                    if not t:result["code"]="rejected";return result
                    translations[source]=t
            memory.put_many([(source,translations[source]) for source in missing])
        native=native_payload(parts,translations,True);ascii=native_payload(parts,translations,False)
        if not ascii:result["code"]="rejected";return result
        if not native:native=ascii
        visible=" ".join(translations[t] for p,t in parts if not p)
        result.update(code="cached" if all_cached else "translated",text=visible,native=native,ascii=ascii)
    except Exception:result["code"]="error"
    return result
def run(game,side,ipc,provider):
    engine=side/"engine"
    if any(is_link(p) for p in (side,engine,ipc,ipc/"requests",ipc/"results")):fail("RUTA")
    report={"schema":"ia-nexas-live-v2","code":"loading","catalog":0,"cached":0,"translated":0,"unknown":0,"rejected":0,"error":0}
    diag=ipc/"diagnostic.json"
    write_json(diag,report)
    entries,_=verified_inputs(types.SimpleNamespace(exe=game,script=game.parent/"Script.pac",config=game.parent/"Config.pac"))
    _,catalog=scan(entries);index=catalog_index(catalog)
    Model,quality=provider
    fp=hashlib.sha256((PROFILE+"|live-v2|"+ "|".join(digest(engine/"models"/"opus_en_es"/n) for n in ("model.bin","config.json","source.spm","target.spm"))).encode()).hexdigest()
    model=Model(engine,pilot_threads=2)
    memory=Memory(side/"translation-memory-nexas-live-v2.sqlite3",fp)
    try:
        report.update(code="ready",catalog=len(index));write_json(diag,report)
        while not (ipc/"stop.json").exists():
            # Prefer the line currently requested, not a whole-game preprocessing batch.
            pending=sorted((p for p in (ipc/"requests").glob("*.json") if not (ipc/"results"/p.name).exists()),key=lambda p:p.stat().st_mtime_ns,reverse=True)
            if not pending:time.sleep(.1);continue
            p=pending[0];result=process_request(p,index,model,memory,quality)
            write_json(ipc/"results"/p.name,result)
            report[result["code"]]+=1;write_json(diag,report)
    finally:memory.close()
    return 0
def selftest(engine,provider):
    Model,quality=provider
    model=Model(engine,pilot_threads=2)
    lines=["The girl is waiting for the train.","We will meet again tomorrow."]
    out=model.translate_many("en",lines)
    if len(out)!=len(lines) or not any(clean_translation(s,t,quality) for s,t in zip(lines,out)):fail("OPUS_REAL")
    return {"schema":"ia-nexas-live-v2","code":"IA_NEXAS_OPUS_REAL_VERIFICADO"}
def cli(argv,provider):
    parser=argparse.ArgumentParser()
    for n in ("game","side","ipc","selftest-engine","diagnostic-file"):parser.add_argument("--"+n,type=Path)
    a=parser.parse_args(argv)
    diag=a.diagnostic_file or (a.ipc/"diagnostic.json" if a.ipc else None)
    try:
        if a.selftest_engine and diag:write_json(diag,selftest(a.selftest_engine,provider));return 0
        if not a.game or not a.side or not a.ipc:fail("ARGUMENTOS")
        game=a.game.absolute();side=a.side.absolute();ipc=a.ipc.absolute()
        if side!=game.parent/"IA Traductora"/".local"/"NeXAS" or ipc.parent!=side or not ipc.name.startswith("live-"):fail("RUTA")
        return run(game,side,ipc,provider)
    except Exception:
        if diag:
            try:write_json(diag,{"schema":"ia-nexas-live-v2","code":"worker-error"})
            except Exception:pass
        return 1
