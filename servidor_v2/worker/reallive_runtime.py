"""Verified RealLive English HD profile. Only read original files; native
slot replacements or the engine-owned temporary text buffer preserve script offsets and command bytes."""
from pathlib import Path
from collections import deque
import hashlib, json, os, re, struct, time, unicodedata
from mages_runtime import good_file, load, save, owner_alive

PROFILE="reallive-quoted-slot-v1"
REVISION="native-parser-choices-v5"
# NeuralOPUS.translate_many has a hard upper bound of six inputs.
OPUS_BATCH_LIMIT=6
# Only punctuation and fullwidth Latin glyphs observed in verified dialogue.
PAIRS={bytes.fromhex(h) for h in ("849f","81f4","8189","8140","818a","817c","826f","8169","816a","8160","8267","8260","8278","8264","826d","8263")}
EXE_SHA="92cd33cdca4cac6958548a84368e6bb5706ad21f5ffa934ddd7edfbe1033fee4"
SEEN_SHA="cd5cfc47d3010076f0ca4dbcc78f3b7ef5c7176758564b1bb428fbc0445fb59a"
MASK_OFFSET=2161776
SUFFIX=b"#\x00\x03\x11\x00\x00\x00\x00"
QUOTE=rb'"(?:[^"\\\x00-\x1f]|\\["\\])*"'
# Extra text boundaries observed after verified @ dialogue records.
# They are command headers, not text. Never change any of their bytes.
TAILS=tuple(bytes.fromhex(h) for h in (
    "2300031100000000","2300010c00020001","2300011200010000",
    "2301212000010000","230003cd00000000","2301047a00010000",
    "2300036500000001","2300030300000000","2301046400010000",
    "2301150000010000","2301146900010000","2301211f00040000"))
PREFIX=rb'@[\s\S]{2}(?:\x81\x79[^\x00-\x1f]{0,128}?\x81\x7a)?'
RECORD=re.compile(PREFIX+rb'('+QUOTE+rb')(?=(?:'+b'|'.join(re.escape(t) for t in TAILS)+rb'))')
DIRECT=re.compile(rb'('+QUOTE+rb')'+re.escape(SUFFIX))
CHOICE_START=re.compile(rb'#\x00\x02[\x01\x03]\x00(..)\x00\{',re.S)
CHOICE_QUOTE=re.compile(QUOTE)
def choices_in(data):
    """Strict literal selection blocks: line markers, count and closing brace.
    Conditional/PRINT blocks remain original; never translate the expression."""
    for start in CHOICE_START.finditer(data):
        count=int.from_bytes(start.group(1),"little")
        if not 1<=count<=64:continue
        pos=start.end();labels=[]
        for _ in range(count):
            if data[pos:pos+1]!=b"\n":break
            m=CHOICE_QUOTE.match(data,pos+3)
            if not m or m.end()-m.start()>1024 or data[m.end():m.end()+1]!=b"\n":break
            labels.append((m.start(),m.group()));pos=m.end()
        if len(labels)==count and data[pos:pos+1]==b"\n" and data[pos+3:pos+4]==b"}":
            yield from labels
def choice_key(body):return sha(b"choice\0"+body)
def sha(data):return hashlib.sha256(data).hexdigest()
def fail(code):raise ValueError("IA_REALLIVE_"+code)
def decode_scene(raw,mask):
    if len(raw)<0x1d0 or struct.unpack_from("<II",raw)!=(0x1d0,10002):fail("ESCENA_FORMATO")
    off,size,csize=struct.unpack_from("<III",raw,0x20)
    if not (0x1d0<=off<=len(raw)-8 and 0<size<=8<<20 and 8<=csize<=len(raw)-off):fail("ESCENA_TAMANO")
    data=bytes(x^mask[i%256] for i,x in enumerate(raw[off:off+csize]))
    if struct.unpack_from("<II",data)!=(csize,size):fail("ESCENA_CABECERA")
    out=bytearray();i=8
    while len(out)<size:
        if i>=len(data):fail("LZ_TRUNCADO")
        flags=data[i];i+=1
        for bit in range(8):
            if len(out)==size:break
            if flags&(1<<bit):
                if i>=len(data):fail("LZ_TRUNCADO")
                out.append(data[i]);i+=1
            else:
                if i+2>len(data):fail("LZ_TRUNCADO")
                v=int.from_bytes(data[i:i+2],"little");i+=2
                distance=v>>4;n=(v&15)+2
                if not 0<distance<=len(out) or len(out)+n>size:fail("LZ_REFERENCIA")
                for _ in range(n):out.append(out[-distance])
    if i!=len(data):fail("LZ_RESTOS")
    return bytes(out)
def literal(raw):
    if len(raw)>1024 or len(raw)<3 or raw[0]!=34 or raw[-1]!=34:return None
    buf=bytearray();i=1
    while i<len(raw)-1:
        c=raw[i]
        if c==92:
            i+=1
            if i>=len(raw)-1 or raw[i] not in (34,92):return None
            buf.append(raw[i]);i+=1
        elif 32<=c<=126 and c!=34:
            buf.append(c);i+=1
        elif raw[i:i+2] in PAIRS:
            buf.extend(raw[i:i+2]);i+=2
        else:return None
    return bytes(buf)
def source(raw):
    buf=literal(raw)
    if buf is None:return None
    try:s=unicodedata.normalize("NFKC",buf.decode("cp932")).replace("─","—")
    except UnicodeError:return None
    return s if re.search(r"[A-Za-z]",s) and s.strip() else None
def display(translation):
    if not translation or not isinstance(translation,str):return None
    text=translation.translate(str.maketrans({"¿":"","¡":"","“":'"',"”":'"',"‘":"'","’":"'","—":"-","–":"-","…":"...","«":'"',"»":'"'}))
    text="".join(x for x in unicodedata.normalize("NFKD",text) if not unicodedata.combining(x))
    # The English HD interpreter accepts printable ASCII and the exact
    # existing music-note glyph. Do not emit arbitrary control/DBCS bytes.
    if not re.search(r"[A-Za-z]",text) or any((ord(c)<32 or ord(c)>126) and c!="♪" for c in text):return None
    body=text.encode("cp932")
    return body if len(body)<=1024 else None
def slot(raw,translation):
    body=display(translation)
    if not body:return None
    quoted=b'"'+body.replace(b'\\',b'\\\\').replace(b'"',b'\\"')+b'"'
    if len(quoted)>len(raw):return None
    return quoted+b","*(len(raw)-len(quoted))
def catalogue(archive,mask):
    if len(archive)<80000 or len(mask)!=256:fail("INDICE")
    entries=[];ranges=[]
    for scene,(off,n) in enumerate(struct.iter_unpack("<II",archive[:80000])):
        if not off and not n:continue
        if off<80000 or n<0x1d0 or off+n>len(archive):fail("INDICE")
        entries.append((scene,off,n));ranges.append((off,off+n))
    if not entries or any(a[1]>b[0] for a,b in zip(sorted(ranges),sorted(ranges)[1:])):fail("INDICE_SOLAPADO")
    records={};scenes={};locations={};choices=set();eligible=unsupported=choice_count=extra=0
    for scene,off,n in entries:
        data=decode_scene(archive[off:off+n],mask)
        ids=[];matched=0;found={}
        for m in DIRECT.finditer(data):
            matched+=1
            found[m.start(1)]=(m.group(1),False)
        for m in RECORD.finditer(data):
            if m.start(1) not in found:found[m.start(1)]=(m.group(1),False)
        for pos,raw in choices_in(data):
            found[pos]=(raw,True)
        for pos,(raw,is_choice) in sorted(found.items()):
            s=source(raw)
            if s is None:unsupported+=1;continue
            id=choice_key(literal(raw)) if is_choice else sha(raw)
            records[id]=(raw,s);ids.append(id);eligible+=1
            if is_choice:choices.add(id);choice_count+=1
            elif data[pos+len(raw):pos+len(raw)+8]!=SUFFIX:extra+=1
            locations.setdefault(id,[]).append((scene,len(ids)-1))
        unsupported+=max(0,data.count(SUFFIX)-matched)
        scenes[scene]=ids
    return records,scenes,locations,eligible,unsupported,choices,choice_count,extra
def order_scenes(scenes):
    return sorted(scenes,key=lambda x:(0 if x==9030 else 1 if x==9032 else 2 if x<9000 else 3,x))
def candidates(model,texts):
    """One bounded second pass; never truncate a hypothesis to fit."""
    with model.lock:
        from __main__ import encode_source,decoding_budget,recover_numeric_surface
        tr,src,dst=model._ready("en")
        encoded=[encode_source(src,t,model.source_end_tokens["en"]) for t in texts]
        results=tr.translate_batch(encoded,beam_size=5,num_hypotheses=5,length_penalty=.45,
            repetition_penalty=1.12,no_repeat_ngram_size=3,
            max_decoding_length=max(decoding_budget("en",len(t)) for t in encoded),
            batch_type="tokens",max_batch_size=512)
        return [[recover_numeric_surface("en",t,unicodedata.normalize("NFC",dst.decode(h)).strip()) for h in r.hypotheses] for t,r in zip(texts,results)]
def run_catalog(root,engine,side,ipc,owner,catalog,model_factory,memory_factory,quality,alternatives=candidates):
    records,scenes,locations,eligible,unsupported=catalog[:5]
    choices,choice_count,extra=catalog[5:] if len(catalog)>5 else (set(),0,0)
    memory=memory_factory(root,"RealLive");model=None
    ordered=list(dict.fromkeys(id for sc in order_scenes(scenes) for id in scenes[sc]))
    background=deque(ordered);priority_choices=deque(id for id in ordered if id in choices);urgent=deque();ahead=deque();looked=set();seen=set();done=set();rejected=set();too_long=set();expanded=set();active_scene=None
    cached=new=errors=0;reason="";state="restoring"
    batch_calls=max_batch=cache_entries=0;last_error="";consecutive_errors=0
    ready_choices=set();snapshot={};last_snapshot=0.;snapshot_count=0;restored=False
    cache_dir=side/"cache";snapshot_path=cache_dir/"native-ready-v4.json"
    def alive():return not (ipc/"stop.json").exists() and owner_alive(owner["pid"])
    def report(s=None):
        v=dict(schema="ia-reallive-opus-v1",profile=PROFILE,revision=REVISION,state=s or state,reason=reason,scenes=len(scenes),eligible=eligible,unique=len(records),unsupported=unsupported,cached=cached,new=new,ready=len(done),captured=len(seen),capacity_rejected=len(too_long),expanded_ready=len(expanded),choice_catalog=choice_count,choice_unique=len(choices),choice_ready=len(ready_choices),extra_dialogues=extra,captured_ready=len(done&seen),captured_pending=len(seen-done-rejected-too_long),rejected=len(rejected),errors=errors,cache_entries=cache_entries,opus_batches=batch_calls,max_batch=max_batch,last_error=last_error)
        for p in (side/"opus.json",ipc/"progress.json"):
            try:save(p,v)
            except OSError:pass
    def fault(stage,exc):
        nonlocal errors,last_error
        errors+=1
        # Never emit path names, dialogue text or external exception details.
        code=str(exc)
        if not re.fullmatch(r"IA_[A-Z0-9_]{1,70}",code):
            code=type(exc).__name__
        last_error=(stage+"_"+code)[:96]
    def usable(id,t):
        raw,s=records[id]
        body=display(t)
        # Previously rejected merely because Spanish required more bytes.
        # Store complete valid translations rather than forcing a short one.
        return bool(body and (id not in choices or b"#" not in body and b"\\" not in body) and not quality("en",s,t) and body!=display(s))
    def publish(id,t):
        raw,s=records[id]
        body=display(t);fit=None if id in choices else slot(raw,t)
        value={"id":id,"hex":fit.hex() if fit else "","text_hex":body.hex()}
        save(ipc/"results"/(id+".json"),value)
        snapshot[id]=value
        if id in choices:ready_choices.add(id)
        elif not fit:expanded.add(id)
        done.add(id)
    def flush_snapshot(force=False):
        nonlocal last_snapshot,snapshot_count
        if not restored or not cache_dir.is_dir() or cache_dir.is_symlink():return
        if len(snapshot)==snapshot_count or (not force and time.monotonic()-last_snapshot<8):return
        try:
            # Atomic, verified data-only fast path for subsequent launches.
            save(snapshot_path,{"revision":REVISION,"game_sha":EXE_SHA,"results":snapshot})
            last_snapshot=time.monotonic();snapshot_count=len(snapshot)
        except OSError:pass
    def publish_reject(id,reason):
        save(ipc/"results"/(id+".json"),{"id":id,"rejected":reason})
    def lookup(id):
        nonlocal cached,errors
        if id in looked:return
        looked.add(id)
        try:
            t=memory.get(id,"en",records[id][1])
            if usable(id,t):publish(id,t);cached+=1
        except Exception as exc:fault("CACHE_LOOKUP",exc)
    def capture():
        nonlocal active_scene
        found=[]
        for p in (ipc/"requests").glob("*.json"):
            if p.stem in seen:continue
            try:v=load(p,512)
            except (OSError,ValueError):continue
            id=v.get("id")
            if id!=p.stem or id not in records or type(v.get("seq"))!=int:continue
            found.append((v["seq"],id))
        latest=None
        for _,id in sorted(found):
            seen.add(id)
            urgent.appendleft(id)
            loc=locations[id]
            latest=None
            if len(loc)==1:latest=loc[0]
            elif active_scene is not None:
                same=[x for x in loc if x[0]==active_scene[0]]
                if same:latest=min(same,key=lambda x:abs(x[1]-active_scene[1]))
            if latest is not None:active_scene=latest
        if found and active_scene is not None:
            latest=active_scene
            scene,pos=latest
            # Actual requests never compete with an unbounded backlog of
            # speculative requests. Refresh the active scene's lookahead.
            ahead.clear()
            ahead.extend(scenes[scene][pos+1:pos+65])
    try:
        report()
        # Restore only recorded cache keys; avoid 79,000 useless cache
        # queries before the first inference on a cold launch.
        if hasattr(memory,"db"):
            try:
                with memory.lock:keys={row[0] for row in memory.db.execute("SELECT key_sha256 FROM translations")}
                cache_entries=len(keys)
                warm=list(dict.fromkeys([id for id in ordered if id in choices and id in keys]+[id for id in ordered if id in keys]))
                for i,id in enumerate(warm):
                    if not alive():return
                    if i%32==0:
                        capture()
                        for q in list(urgent)[:32]+list(ahead)[:32]:
                            if q in keys:lookup(q)
                    lookup(id)
            except Exception as exc:fault("CACHE_RESTORE",exc)
        restored=True;flush_snapshot(True)
        # Service active requests before each background batch.
        while alive():
            capture()
            group=[]
            def take(q,limit):
                while q and len(group)<min(limit,OPUS_BATCH_LIMIT):
                    id=q.popleft()
                    if id in done or id in rejected or id in too_long or id in group:continue
                    lookup(id)
                    if id not in done:group.append(id)
            # Serve visible dialogue immediately, then prepare the next
            # lines in that scene before unrelated background stories.
            # Four immediate sources, one forward line, one literal choice.
            # Fill unused slots normally, but never call OPUS with >6.
            take(urgent,4);take(ahead,5);take(priority_choices,OPUS_BATCH_LIMIT)
            take(urgent,OPUS_BATCH_LIMIT);take(ahead,OPUS_BATCH_LIMIT);take(background,OPUS_BATCH_LIMIT)
            if not group:
                state="running";report();flush_snapshot();time.sleep(.25);continue
            texts=[records[id][1] for id in group]
            try:
                if model is None:model=model_factory(engine)
                batch_calls+=1;max_batch=max(max_batch,len(texts))
                if not 1<=len(texts)<=OPUS_BATCH_LIMIT:fail("LOTE_LIMITE")
                answers=model.translate_many("en",texts)
                if len(answers)!=len(group):fail("LOTE")
                retry=[i for i,(id,t) in enumerate(zip(group,answers)) if not usable(id,t)]
                try:extras=alternatives(model,[texts[i] for i in retry]) if retry else []
                except Exception as exc:
                    fault("OPUS_ALTERNATIVES",exc)
                    extras=[[] for _ in retry]
                if len(extras)!=len(retry):fail("LOTE")
                more=dict(zip(retry,extras))
                for i,(id,t) in enumerate(zip(group,answers)):
                    if not alive():break
                    pool=[t]+more.get(i,[])
                    chosen=next((x for x in pool if usable(id,x)),None)
                    if chosen:
                        publish(id,chosen);new+=1
                        try:memory.put(id,"en",texts[i],chosen)
                        except Exception as exc:fault("CACHE_WRITE",exc)
                    elif any(x and not quality("en",texts[i],x) and display(x) is None and len(x)>1024 for x in pool):
                        too_long.add(id);publish_reject(id,"capacity")
                    else:
                        rejected.add(id);publish_reject(id,"quality")
                state="running";reason="";consecutive_errors=0
            except Exception as exc:
                fault("OPUS_BATCH",exc)
                reason="OPUS_REINTENTO";state="model-error"
                consecutive_errors=min(4,consecutive_errors+1)
                for id in group:
                    if id in done or id in rejected or id in too_long:continue
                    # A model/IPC exception is not a quality rejection.
                    # Keep work available for retry instead of poisoning the cache.
                    (urgent if id in seen else priority_choices if id in choices else background).append(id)
                report()
                end=time.monotonic()+min(8,2**consecutive_errors)
                while alive() and time.monotonic()<end:time.sleep(.1)
            report();flush_snapshot()
    finally:
        flush_snapshot(True);report("exited")
        if hasattr(memory,"close"):memory.close()
def run(root,engine,session,model_factory,memory_factory,quality):
    root=root.resolve();side=root/"IA Traductora"/".local"/"RealLive"
    if not re.fullmatch(r"live-[0-9a-f]{32}",session or ""):fail("SESION")
    ipc=side/session
    for p in (side,ipc,ipc/"requests",ipc/"results"):
        if p.is_symlink() or not p.is_dir() or getattr(p.lstat(),"st_file_attributes",0)&0x400:fail("RUTA")
    owner=load(ipc/"owner.json")
    if owner.get("schema")!="ia-reallive-owner-v1" or type(owner.get("pid"))!=int or owner["pid"]<=0 or not owner_alive(owner["pid"]):fail("PROPIETARIO")
    exe=good_file(root/"SiglusEngine_Steam.exe",16<<20);archive=good_file(root/"Seen.txt",32<<20)
    if sha(exe)!=EXE_SHA or sha(archive)!=SEEN_SHA:fail("EDICION_NO_VERIFICADA")
    cat=catalogue(archive,exe[MASK_OFFSET:MASK_OFFSET+256])
    if len(cat[1])!=235:fail("CATALOGO")
    # Transfer only verified hashes, not game dialogue, to the supervisor.
    tmp=ipc/"catalog.tmp";tmp.write_bytes(b"".join(bytes.fromhex(id) for id in sorted(cat[0])));os.replace(tmp,ipc/"catalog.bin")
    run_catalog(root,engine,side,ipc,owner,cat,model_factory,memory_factory,quality)
def selftest(engine,model_factory,memory_factory,quality):
    import tempfile,threading
    # A realistic queue is essential: a one-entry probe missed the v3
    # regression. Exercise the frozen model with >6 distinct sources,
    # choices, ordinary dialogue, and the existing persistent cache.
    labels=(
        "Thank you for your help.", "We are going home.", "She lives near the school.",
        "The weather is beautiful today.", "I have a new book.", "The door is open.",
        "We will meet tomorrow.", "Please wait here.", "Open the window.",
        "Close the door.", "Keep walking.")
    records={};ids=[];choices=set()
    for i,label in enumerate(labels):
        raw=b'"'+label.encode("ascii")+b'"'
        id=choice_key(literal(raw)) if i>=8 else sha(raw)
        records[id]=(raw,source(raw));ids.append(id)
        if i>=8:choices.add(id)
    cat=(records,{9030:ids},{id:[(9030,i)] for i,id in enumerate(ids)},len(ids),0,choices,len(choices),0)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);side=root/"IA Traductora"/".local"/"RealLive";ipc=side/"probe"
        for p in (ipc/"requests",ipc/"results"):p.mkdir(parents=True)
        ready_ids=set()
        for warm in (False,True):
            (ipc/"stop.json").unlink(missing_ok=True)
            for id in ids:(ipc/"results"/(id+".json")).unlink(missing_ok=True)
            def factory(e):
                if warm:fail("SELFTEST_CACHE")
                return model_factory(e)
            # Warm probe only the previously verified translations, since
            # genuine quality QA can reject a phrase; never cheat with seeds.
            probe=cat if not warm else (
                {id:records[id] for id in ids if id in ready_ids},
                {9030:[id for id in ids if id in ready_ids]},
                {id:[(9030,i)] for i,id in enumerate(id for id in ids if id in ready_ids)},
                len(ready_ids),0,choices&ready_ids,len(choices&ready_ids),0)
            t=threading.Thread(target=run_catalog,args=(root,engine,side,ipc,{"pid":os.getpid()},probe,factory,memory_factory,quality),daemon=True);t.start()
            try:
                end=time.monotonic()+120
                while t.is_alive() and time.monotonic()<end:
                    try:
                        v=load(side/"opus.json")
                        if v["state"]=="running" and v["ready"]+v["rejected"]+v["capacity_rejected"]==len(probe[0]):break
                    except (OSError,ValueError):pass
                    time.sleep(.1)
                else:fail("SELFTEST_TIMEOUT")
                if v["errors"] or v["ready"]<8 or not v["choice_ready"]:fail("SELFTEST_BATCH")
                if warm:
                    if v["cached"]!=len(ready_ids) or v["opus_batches"]!=0:fail("SELFTEST_CACHE")
                elif v["max_batch"]!=OPUS_BATCH_LIMIT or v["opus_batches"]<2:fail("SELFTEST_BATCH")
                got=set()
                for id in probe[0]:
                    p=ipc/"results"/(id+".json")
                    if not p.exists():continue
                    row=load(p)
                    if row.get("rejected"):continue
                    dst=bytes.fromhex(row["hex"])
                    raw=records[id][0]
                    if not bytes.fromhex(row["text_hex"]) or (dst and (len(dst)!=len(raw) or dst==raw or not dst.startswith(b'"'))) or (id in choices and dst):fail("SELFTEST")
                    got.add(id)
                if warm and got!=ready_ids:fail("SELFTEST_CACHE")
                ready_ids=got
            finally:save(ipc/"stop.json",{"normal":True});t.join(20)
            if t.is_alive():fail("SELFTEST_STOP")
