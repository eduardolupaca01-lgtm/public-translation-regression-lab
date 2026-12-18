"""Read-only QLIE/FilePack v1 English profile; private asynchronous OPUS.
No original archive, script, executable, font or save is modified.
The v2 name-byte transform is documented by GARbro (morkt, MIT).
"""
from __future__ import annotations
import hashlib, json, os, re, struct, time, unicodedata
from pathlib import Path
from collections import OrderedDict, deque

PROFILE="qlie-ansi-draw-v1"
REVISION="literal-quotes-v3"
EXE_SHA="aec925897646253f1e03d8dd90158735559afcf6bd05b5a18cb6d10b0c132a6f"
PACK_SHA="9c9d8b358833972adf055f88c905aab1e3bf73e4778cb836311de0b335277225"
MAX_PACK=32*1024*1024
# NeuralOPUS.translate_many accepts at most six independent inputs.
OPUS_BATCH=6
VOICE=re.compile(r"^(?:none|[A-Za-z0-9]+_[A-Za-z0-9_]+\d{3}),[^,\r\n]{1,100},")
PUNCT=str.maketrans({"､":",","「":'"',"」":'"',"『":'"',"』":'"',"“":'"',"”":'"',"‘":"'","’":"'","…":"...","―":"-","─":"-","ー":"-","～":"~","　":" ","♪":" ","＆":"&","{":"'","}":"'"})
BAD_START=("^","@","\\","//","*","#","$",";","[","|","<",">","!")
def sha(raw):return hashlib.sha256(raw).hexdigest()
def abort(reason):raise ValueError("IA_QLIE_"+reason)
def good_file(p,limit):
    if p.is_symlink() or not p.is_file() or getattr(p.lstat(),"st_file_attributes",0)&0x400 or not 0<p.stat().st_size<=limit:abort("ARCHIVO_INVALIDO")
    return p.read_bytes()
def load_json(p,limit=8192):return json.loads(good_file(p,limit))
def save_json(p,v):
    t=p.with_name(p.name+".tmp")
    if t.is_symlink():abort("IPC_INVALIDO")
    t.write_text(json.dumps(v,ensure_ascii=True,separators=(",",":")),encoding="utf8")
    # Windows readers (including antivirus and the native badge) may briefly
    # retain a handle. The previous single rename could terminate the worker
    # and misclassify a progress-file sharing error as a missing model.
    for attempt in range(6):
        try:
            os.replace(t,p)
            return
        except PermissionError:
            if attempt==5:raise
            time.sleep(.025*(attempt+1))
def source_key(text):return sha(text.encode("ascii"))
def cache_key(text):return sha(("qlie-en-v1\0"+text).encode("ascii"))
# In the verified English edition curly braces are printed as emphasis/
# quotations, even across physical lines. Convert them to ordinary single
# quotes BEFORE validating; never send raw script syntax or emit braces.
def lexical(text):
    return bool(re.search(r"[A-Za-z]{2}",text) or re.fullmatch(r"[ '\".,!?():;\-]*[AIaiYyOoEe][ '\".,!?():;\-]*",text))

def normalize(text):
    text=" ".join(text.translate(PUNCT).split())
    if text.startswith('"') and text.endswith('"') and len(text)>2:text=text[1:-1].strip()
    if not 1<=len(text)<=650 or any(ord(c)<32 or ord(c)>126 for c in text):return None
    if text.startswith(BAD_START) or re.search(r"[\[\]{}\\<>|^@]",text):return None
    if not lexical(text):return None
    return text
def filepack(raw):
    # FilePackVer1.0 with hashed v2 index layout. This profile accepts only
    # plaintext, uncompressed entries; no key/DRM handling or archive writes.
    if len(raw)<28 or len(raw)>MAX_PACK or raw[-28:-12]!=b"FilePackVer1.0\0\0":abort("PACK_VERSION")
    count,index=struct.unpack_from("<IQ",raw,len(raw)-12)
    if not 0<count<=10000 or not 0<=index<len(raw)-28:abort("PACK_INDICE")
    pos=index;end=len(raw)-28;names=set();result=[];ranges=[]
    for _ in range(count):
        if pos+2>end:abort("PACK_INDICE")
        n=struct.unpack_from("<H",raw,pos)[0];pos+=2
        if not 1<=n<=512 or pos+n+28>end:abort("PACK_INDICE")
        enc=raw[pos:pos+n];pos+=n
        key=n+0xfa
        name=bytes(c^((((i+1)^key)+i+1)&255) for i,c in enumerate(enc)).decode("cp932")
        off,stored,unpacked,packed,encrypted,_=struct.unpack_from("<QIIIII",raw,pos);pos+=28
        if packed or encrypted or stored!=unpacked or stored>MAX_PACK or off+stored>index:abort("PACK_ENTRADA_NO_ADMITIDA")
        parts=name.replace("\\","/").split("/")
        if any(p in ("",".","..") or ":" in p or "\0" in p for p in parts) or name.casefold() in names:abort("PACK_NOMBRE_INVALIDO")
        names.add(name.casefold())
        ranges.append((off,off+stored));result.append((name,raw[off:off+stored]))
    ordered=sorted(ranges)
    if pos!=end or any(b>c for (_,b),(c,_) in zip(ordered,ordered[1:])):abort("PACK_INDICE")
    return result
def normalize_piece(text):
    # Native QLIE supplies physical lines, including unmatched outer quotes
    # on the first/last line. Keep those delimiters at the rendering boundary.
    text=" ".join(text.translate(PUNCT).split())
    if text.startswith('"'):text=text[1:].lstrip()
    if text.endswith('"'):text=text[:-1].rstrip()
    return normalize(text)

def script_records(blob):
    text=blob.decode("cp932")
    group=[]
    def finish():
        if not group:return None
        physical=tuple(normalize_piece(line) for line in group)
        full=normalize(" ".join(group));group.clear()
        return full,physical
    for line in text.splitlines():
        s=line.strip()
        if not s or s.startswith(BAD_START):
            result=finish()
            if result:yield result
            continue
        speech=VOICE.match(s)
        if speech:
            result=finish()
            if result:yield result
            s=s[speech.end():]
        group.append(s)
    result=finish()
    if result:yield result

def script_groups(blob):
    for full,_ in script_records(blob):
        if full:yield full

def catalogue_details(raw):
    entries=filepack(raw)
    scripts=[(n,b) for n,b in entries if n.lower().endswith(".s") and n.startswith("シナリオ\\")]
    if not scripts:abort("GUIONES_AUSENTES")
    scripts.sort(key=lambda v: (not v[0].rsplit("\\",1)[-1].startswith("kyo_"),v[0]))
    texts=OrderedDict();primary=[];layouts={};physical={};refs={};pairs={}
    for _,b in scripts:
        for full,pieces in script_records(b):
            parent=source_key(full) if full else None
            if parent and parent not in texts:
                texts[parent]=full;primary.append(parent)
            # Only a complete, unambiguous physical layout may inherit a
            # paragraph translation. Otherwise translate legal lines separately.
            valid=bool(parent and len(pieces)>1 and all(pieces) and " ".join(pieces)==full)
            record=tuple(pieces) if valid else None
            for i,part in enumerate(pieces):
                if not part:continue
                k=source_key(part)
                if k==parent:continue
                physical.setdefault(k,part)
                refs.setdefault(k,set()).add((parent,record,i) if valid else (None,None,0))
            if valid:
                layouts.setdefault(parent,set()).add(record)
                for i in range(1,len(record)):
                    pair=(source_key(record[i-1]),source_key(record[i]))
                    pairs.setdefault(pair,set()).add((parent,record,i))
    aliases={}
    for k,locations in refs.items():
        if k in texts or len(locations)!=1:continue
        parent,record,i=next(iter(locations))
        if parent is not None:aliases[k]=(parent,record,i)
    # Publish all exact physical keys, including ambiguous fragments; never
    # replace a complete dialogue by the translation of an unrelated fragment.
    parent_layouts={}
    for parent,records in layouts.items():
        for record in sorted(records):
            keys=tuple(source_key(part) for part in record)
            slots=tuple(k if aliases.get(k)==(parent,record,i) else None for i,k in enumerate(keys))
            contexts=tuple(None if i==0 or pairs.get((keys[i-1],k))!={(parent,record,i)} else (keys[i-1],k) for i,k in enumerate(keys))
            if any(slots) or any(contexts):parent_layouts.setdefault(parent,[]).append((record,slots,contexts))
    independent=set(physical)-set(texts)-set(aliases)
    owners={}
    for k in independent:
        # Put independent physical pieces next to their first paragraph, not
        # at the end of the 50k-line catalogue.
        parents={v[0] for v in refs[k] if v[0] is not None}
        if parents:owners[k]=parents
    parent_extra={}
    for k in physical:
        for parent in owners.get(k,()):parent_extra.setdefault(parent,[]).append(k)
    order=[];seen=set()
    for k in primary:
        for item in (k,*parent_extra.get(k,())):
            if item not in seen:order.append(item);seen.add(item)
    for k in physical:
        if k in independent and k not in seen:order.append(k);seen.add(k)
    texts.update(physical)
    return len(scripts),texts,order,parent_layouts

def catalog(raw):
    # Historical API reports unique complete paragraphs. The production
    # worker additionally receives the physical source-line layout.
    entries=filepack(raw)
    scripts=[(n,b) for n,b in entries if n.lower().endswith(".s") and n.startswith("シナリオ\\")]
    scripts.sort(key=lambda v:(not v[0].rsplit("\\",1)[-1].startswith("kyo_"),v[0]))
    paragraphs=OrderedDict()
    for _,blob in scripts:
        for full in script_groups(blob):paragraphs.setdefault(source_key(full),full)
    return len(scripts),paragraphs,list(paragraphs)

def split_rendered(out,lines):
    """Partition the complete OPUS output at word boundaries, in source order.
    Exactly reconstruct the complete translation; no guessed translation or
    character truncation. Keep the number of native physical lines unchanged."""
    words=out.split()
    count=len(lines)
    if count<2 or len(words)<count:return None
    # Choose each cut by the target proportional length. Prefer punctuation
    # boundaries, but never force a very short/empty native line.
    weights=[len(line) for line in lines];total=sum(weights)
    offsets=[0]
    for word in words:offsets.append(offsets[-1]+len(word)+1)
    used=0;weight=0;pieces=[]
    cap=max(64,max(weights)+3,(len(out)+count-1)//count+5)
    for i in range(count-1):
        weight+=weights[i]
        goal=(len(out)+1)*weight/total
        candidates=range(used+1,len(words)-(count-i-1)+1)
        cut=min(candidates,key=lambda j:abs(offsets[j]-goal)
                +4*max(0,offsets[j]-offsets[used]-1-cap)
                +4*max(0,offsets[-1]-offsets[j]-1-cap*(count-i-1))
                -(2 if words[j-1][-1] in ",.;:!?" else 0))
        pieces.append(" ".join(words[used:cut]));used=cut
    pieces.append(" ".join(words[used:]))
    if any(not lexical(part) or len(part)>650 for part in pieces):return None
    return pieces if " ".join(pieces)==out else None

def rendered(out):
    if not isinstance(out,str):return None
    out=out.translate(str.maketrans({"¿":"","¡":"","“":'"',"”":'"',"‘":"'","’":"'","…":"...","–":"-","—":"-","{":"'","}":"'"}))
    out=unicodedata.normalize("NFKD",out)
    out=" ".join("".join(c for c in out if not unicodedata.combining(c)).split())
    if not 1<=len(out)<=650 or not lexical(out) or any(ord(c)<32 or ord(c)>126 for c in out) or any(c in out for c in "[]{}\\<>|^@"):return None
    return out
# The shared OPUS quality gate checks double quotation marks. A model
# can prefer them even when the QLIE source used apostrophe-style emphasis.
# Retry only failed quoted segments, never ordinary contractions.
EMPHASIS=re.compile(r"(?<![A-Za-z0-9])'(?=[A-Za-z0-9])(.+?)(?<!\s)'(?![A-Za-z0-9])")
def quote_variant(text,plain=False):
    if '"' in text:return text
    return EMPHASIS.sub(lambda m:m[1] if plain else '"'+m[1]+'"',text)

def quote_output(text):
    return text.translate(str.maketrans({'"':"'",'“':"'",'”':"'",'«':"'",'»':"'"})) if isinstance(text,str) else None

def valid_output(source,out,quality):
    return bool(out and not quality("en",source,out) and rendered(out))

def translate_quoted(model,items,quality):
    outputs=model.translate_many("en",items)
    if len(outputs)!=len(items):abort("OPUS_RESPUESTA")
    # Keep the original source and its cache key. A quoted-source variant
    # is exclusively an inference fallback; neither raw braces nor tags
    # are published, and all results pass the original quality gate.
    retries=0
    for plain in (False,True):
        indices=[i for i,src in enumerate(items) if not valid_output(src,outputs[i],quality) and quote_variant(src,plain)!=src]
        if not indices:continue
        variants=[quote_variant(items[i],plain) for i in indices]
        translated=model.translate_many("en",variants)
        if len(translated)!=len(indices):abort("OPUS_RESPUESTA")
        retries+=len(indices)
        for i,out in zip(indices,translated):
            out=quote_output(out)
            if valid_output(items[i],out,quality):outputs[i]=out
    return outputs,retries

def owner_alive(pid):
    if os.name!="nt":return True
    import ctypes
    k=ctypes.windll.kernel32
    k.OpenProcess.restype=ctypes.c_void_p
    h=k.OpenProcess(0x100000,False,pid)
    if not h:return False
    try:return k.WaitForSingleObject(ctypes.c_void_p(h),0)==0x102
    finally:k.CloseHandle(ctypes.c_void_p(h))
def run(root,engine,session,model_factory,memory_factory,quality):
    root=root.resolve();side=root/"IA Traductora"/".local"/"QLIE"
    if not re.fullmatch(r"live-[0-9a-f]{32}",session or ""):abort("SESION_INVALIDA")
    ipc=side/session
    for p in (side.parent.parent,side.parent,side,ipc):
        if not p.is_dir() or p.is_symlink() or getattr(p.lstat(),"st_file_attributes",0)&0x400:abort("SESION_INVALIDA")
    owner=load_json(ipc/"owner.json")
    if owner.get("schema")!="ia-qlie-owner-v1" or type(owner.get("pid")) is not int or not 0<owner["pid"]<2**32:abort("SESION_INVALIDA")
    if not owner_alive(owner["pid"]):abort("SESION_CERRADA")
    rc=load_json(root/".ia-qlie-install-v1",65536)
    exe=rc.get("game_exe","")
    if rc.get("schema")!="ia-qlie-install-v1" or rc.get("profile")!=PROFILE or not exe or Path(exe).name!=exe or sha(good_file(root/exe,64*1024*1024))!=EXE_SHA:abort("EDICION_NO_VERIFICADA")
    raw=good_file(root/"GameData"/"data10.pack",MAX_PACK)
    if sha(raw)!=PACK_SHA:abort("PACK_CAMBIADO")
    scenes,texts,order,layouts=catalogue_details(raw); del raw
    return run_catalog(root,engine,side,ipc,owner,scenes,texts,order,model_factory,memory_factory,quality,layouts)

def run_catalog(root,engine,side,ipc,owner,scenes,texts,order,model_factory,memory_factory,quality,layouts=None):
    """The real queue, used after production validation and by the neutral probe."""
    pos={k:i for i,k in enumerate(order)}
    layouts=layouts or {}
    alias_parent={k:parent for parent,records in layouts.items() for _,slots,_ in records for k in slots if k}
    pair_parent={pair:parent for parent,records in layouts.items() for _,_,contexts in records for pair in contexts if pair}
    pair_done=set()
    alias_done=set()
    seen_requests=set()
    active=deque();active_set=set();done=set();attempted=set()
    memory=memory_factory(root,"QLIE")
    model=None;cached=new=rejected=captures=quote_retries=0
    failures=0;streak=0;retry_at=0
    phase="loading";reason=""
    report={"schema":"ia-qlie-opus-v1","profile":PROFILE,"revision":REVISION,"state":"loading","scenes":scenes,"eligible":len(order)}
    def status(state=None):
        report.update(state=state or phase,reason=reason,errors=failures,cached=cached,new=new,rejected=rejected,captured=captures,ready=len(done)-len(alias_done),fragments_ready=len(alias_done),fragment_keys=len(alias_parent),context_ready=len(pair_done),quote_retries=quote_retries)
        # A temporarily busy diagnostics file must not stop inference.
        for target in (side/"opus.json",ipc/"progress.json"):
            try:save_json(target,report)
            except PermissionError:pass
    def publish(k,out):
        if k in done:return
        for lines,slots,contexts in layouts.get(k,()):
            pieces=split_rendered(out,lines)
            if pieces is None:
                queue_front([key for key in slots if key])
                continue
            for pair,part in zip(contexts,pieces):
                if pair and pair not in pair_done:
                    prev,current=pair
                    save_json(ipc/("out-"+prev+"-"+current+".json"),{"schema":"ia-qlie-result-v1","id":current,"previous":prev,"text":part})
                    pair_done.add(pair)
            for key,part in zip(slots,pieces):
                if key and key not in done:
                    save_json(ipc/("out-"+key+".json"),{"schema":"ia-qlie-result-v1","id":key,"text":part})
                    done.add(key);alias_done.add(key)
        save_json(ipc/("out-"+k+".json"),{"schema":"ia-qlie-result-v1","id":k,"text":out});done.add(k)
    def prior(k):
        nonlocal cached
        s=texts[k];out=memory.get(cache_key(s),"en",s)
        out=rendered(out) if out and not quality("en",s,out) else None
        if out:
            publish(k,out);cached+=1;return True
        return False
    def alive():return not (ipc/"stop.json").exists() and owner_alive(owner["pid"])
    def queue_front(keys):
        for k in reversed(keys):
            if k not in done and k not in attempted and k not in active_set:
                active.appendleft(k);active_set.add(k)
    def error(stage,exc):
        nonlocal phase,reason,failures,streak,retry_at
        failures+=1;streak+=1
        phase="model-error" if stage in ("MODEL_LOAD","INFERENCE") else "worker-error"
        # Only safe category codes, never paths or dialogue from exceptions.
        code=str(exc)
        if not re.fullmatch(r"IA_[A-Z0-9_]{1,64}",code):
            code="ACCESS" if isinstance(exc,OSError) else "MEMORY" if isinstance(exc,MemoryError) else "FAILED"
        reason=stage+":"+code
        retry_at=time.monotonic()+min(20,2**min(streak,5))
        status()
    next_index=0;last_stat=0
    status()
    try:
        while alive():
            # One durable mailbox per exact fragment. Multiple draw calls can
            # arrive before OPUS finishes a batch; none may overwrite another.
            requests=[]
            try:
                files=sorted(ipc.glob("req-*.json"),key=lambda p:p.stat().st_mtime_ns)[:128]
            except OSError:files=[]
            # Backward-compatible single mailbox for older installations/tests.
            for path in [ipc/"request.json",*files]:
                try:
                    req=load_json(path);key=req.get("id","");s=req.get("text","")
                    previous=req.get("previous","")
                    if not isinstance(previous,str) or not re.fullmatch(r"[0-9a-f]{64}",previous):previous=""
                    expected="req-"+key+("-"+previous if previous else "")+".json" if isinstance(key,str) else ""
                    if (req.get("schema")=="ia-qlie-request-v1" and
                        isinstance(s,str) and normalize(s)==s and source_key(s)==key and
                        (path.name=="request.json" or path.name==expected)):
                        pair=(previous,key)
                        if pair not in seen_requests:
                            seen_requests.add(pair);captures+=1;texts.setdefault(key,s)
                            parent=pair_parent.get(pair,alias_parent.get(key,key))
                            actual=parent if parent not in done and parent not in attempted else key
                            requested=[actual]
                            if parent in pos:requested+=order[pos[parent]+1:pos[parent]+121]
                            requests.append(requested)
                        if path.name!="request.json":path.unlink(missing_ok=True)
                except (OSError,ValueError,TypeError):pass
            if requests:
                # All directly observed lines first, then their lookahead.
                priority=list(dict.fromkeys([r[0] for r in reversed(requests)]+[k for r in reversed(requests) for k in r[1:]]))
                wanted=set(priority)
                active=deque(k for k in active if k not in wanted)
                active_set=set(active);queue_front(priority)
            # Keep the failure state visible until a real successful operation.
            if time.monotonic()<retry_at:
                time.sleep(.08)
            else:
                batch=[];k=None;stage="CACHE"
                try:
                    swept=0
                    while len(batch)<OPUS_BATCH and swept<64 and (active or next_index<len(order)):
                        swept+=1
                        if active:k=active.popleft();active_set.discard(k)
                        else:k=order[next_index];next_index+=1
                        if k in done or k in attempted or k in batch:continue
                        if prior(k):continue
                        batch.append(k)
                    k=None
                    if batch:
                        if model is None:
                            stage="MODEL_LOAD";model=model_factory(engine)
                        stage="INFERENCE"
                        outputs,retries=translate_quoted(model,[texts[k] for k in batch],quality)
                        quote_retries+=retries
                        stage="CACHE_IPC"
                        for k,out in zip(batch,outputs):
                            s=texts[k];display=rendered(out) if out else None
                            if not out or quality("en",s,out) or not display:
                                attempted.add(k);rejected+=1
                                queue_front([key for _,slots,_ in layouts.get(k,()) for key in slots if key]);continue
                            if memory.put(cache_key(s),"en",s,out):
                                publish(k,display);new+=1
                            else:
                                rejected+=1
                                queue_front([key for _,slots,_ in layouts.get(k,()) for key in slots if key])
                            attempted.add(k)
                        phase="running";reason="";streak=0
                    else:
                        if not active and next_index>=len(order):
                            if not reason:phase="running"
                            time.sleep(.08)
                except Exception as exc:
                    # A failed load can be retried; an already initialized
                    # model is retained rather than loaded over and over.
                    queue_front(batch+([k] if k is not None else []))
                    error(stage,exc)
            if time.monotonic()-last_stat>.5:status();last_stat=time.monotonic()
    finally:
        status("exited")
        if hasattr(memory,"close"):memory.close()
        elif hasattr(memory,"db"):memory.db.close()

def selftest(engine,model_factory,memory_factory,quality):
    """Exercise the same full queue with actual frozen OPUS and SQLite.
    Neutral authored phrases only; no bypass of production edition checks."""
    import tempfile,threading
    phrases=["Thank you for your help.","Good morning, my friend.",
             "The garden is very beautiful. We will visit it tomorrow.","I will see you tomorrow.",
             "Please close the door.","The train leaves in the evening.",
             "We are going to the library.","The weather is very pleasant."]
    quoted=list(script_records("none,A,「She said､\r\n{The garden is beautiful}.」".encode("cp932")))
    if len(quoted)!=1 or not quoted[0][0] or len(quoted[0][1])!=2:abort("SELFTEST_LITERAL_QUOTES")
    phrases.append(quoted[0][0])
    with tempfile.TemporaryDirectory(prefix="ia-qlie probe ") as tmp:
        root=Path(tmp);side=root/"IA Traductora"/".local"/"QLIE"
        ipc=side/("live-"+"a"*32);ipc.mkdir(parents=True)
        texts=OrderedDict((source_key(s),s) for s in phrases)
        order=list(texts);errors=[]
        layouts={}
        for full,lines in [(phrases[2],("The garden is very beautiful.","We will visit it tomorrow.")),quoted[0]]:
            keys=tuple(source_key(line) for line in lines)
            parent=source_key(full)
            layouts[parent]=[(lines,keys,(None,(keys[0],keys[1])))]
            texts.update(zip(keys,lines))
        def work():
            try:run_catalog(root,engine,side,ipc,{"pid":os.getpid()},1,texts,order,model_factory,memory_factory,quality,layouts)
            except Exception as exc:errors.append(exc)
        def session(expect_cached):
            (ipc/"stop.json").unlink(missing_ok=True)
            for p in ipc.glob("out-*.json"):p.unlink()
            (ipc/"progress.json").unlink(missing_ok=True)
            for records in layouts.values():
                for lines,keys,_ in records:
                    for i,(key,line) in enumerate(zip(keys,lines)):
                        previous=keys[i-1] if i else ""
                        save_json(ipc/("req-"+key+("-"+previous if previous else "")+".json"),{"schema":"ia-qlie-request-v1","id":key,"previous":previous,"text":line})
            worker=threading.Thread(target=work,daemon=True);worker.start()
            try:
                deadline=time.monotonic()+120
                while time.monotonic()<deadline and worker.is_alive() and not errors:
                    try:
                        progress=load_json(ipc/"progress.json")
                        if progress.get("errors"):abort("SELFTEST_OPUS_ERROR")
                        if progress.get("ready")==len(phrases):
                            break
                    except FileNotFoundError:pass
                    except ValueError as exc:
                        if str(exc).startswith("IA_QLIE_SELFTEST"):raise
                    time.sleep(.1)
                else:abort("SELFTEST_TIMEOUT")
                if progress["cached"]!=expect_cached or progress["new"]!=len(phrases)-expect_cached:
                    abort("SELFTEST_CACHE")
                if progress["fragments_ready"]!=4 or progress["context_ready"]!=2 or progress["captured"]!=4:
                    abort("SELFTEST_PHYSICAL_LINES")
                for parent,records in layouts.items():
                    for _,keys,_ in records:
                        whole=load_json(ipc/("out-"+parent+".json"))["text"]
                        parts=[load_json(ipc/("out-"+key+".json"))["text"] for key in keys]
                        context=load_json(ipc/("out-"+keys[0]+"-"+keys[1]+".json"))
                        if " ".join(parts)!=whole or context["text"]!=parts[1] or context["previous"]!=keys[0]:
                            abort("SELFTEST_PHYSICAL_LINES")
                for k,s in texts.items():
                    result=load_json(ipc/("out-"+k+".json"))
                    if result["id"]!=k or not result["text"] or result["text"]==s:abort("SELFTEST_RESULT")
                if "gracias" not in load_json(ipc/("out-"+order[0]+".json"))["text"].lower():abort("SELFTEST_SPANISH")
            finally:
                save_json(ipc/"stop.json",{})
                worker.join(15)
                if worker.is_alive() or errors:abort("SELFTEST_WORKER")
        session(0)
        session(len(phrases))
