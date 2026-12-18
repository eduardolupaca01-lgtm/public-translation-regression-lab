"""Verified RealLive English HD profile. Only read original files; native
slot replacements preserve script offsets and command bytes."""
from pathlib import Path
from collections import deque
import hashlib, json, os, re, struct, time, unicodedata
from mages_runtime import good_file, load, save, owner_alive

PROFILE="reallive-quoted-slot-v1"
EXE_SHA="92cd33cdca4cac6958548a84368e6bb5706ad21f5ffa934ddd7edfbe1033fee4"
SEEN_SHA="cd5cfc47d3010076f0ca4dbcc78f3b7ef5c7176758564b1bb428fbc0445fb59a"
MASK_OFFSET=2161776
SUFFIX=b"#\x00\x03\x11\x00\x00\x00\x00"
QUOTE=rb'"(?:[^"\\\x00-\x1f]|\\["\\])*"'
RECORD=re.compile(rb'@[\s\S]{2}(?:\x81\x79[^\x00-\x1f]{0,128}?\x81\x7a)?('+QUOTE+rb')'+re.escape(SUFFIX))
ASCII_QUOTE=re.compile(rb'"(?:[\x20-\x21\x23-\x5b\x5d-\x7e]|\\["\\])*"')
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
def source(raw):
    if len(raw)>1024 or not ASCII_QUOTE.fullmatch(raw):return None
    s=re.sub(rb'\\(["\\])',rb'\1',raw[1:-1]).decode("ascii")
    return s if re.search(r"[A-Za-z]",s) and s.strip() else None
def slot(raw,translation):
    if not translation or not isinstance(translation,str):return None
    text=translation.translate(str.maketrans({"¿":"","¡":"","“":'"',"”":'"',"‘":"'","’":"'","—":"-","–":"-","…":"...","«":'"',"»":'"'}))
    text="".join(x for x in unicodedata.normalize("NFKD",text) if not unicodedata.combining(x))
    try:body=text.encode("ascii")
    except UnicodeEncodeError:return None
    if not body.strip() or any(x<32 or x>126 for x in body):return None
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
    records={};scenes={};locations={};eligible=unsupported=0
    for scene,off,n in entries:
        data=decode_scene(archive[off:off+n],mask)
        ids=[];matched=0
        for m in RECORD.finditer(data):
            matched+=1
            raw=m.group(1);s=source(raw)
            if s is None:unsupported+=1;continue
            id=sha(raw);records[id]=(raw,s);ids.append(id);eligible+=1
            locations.setdefault(id,[]).append((scene,len(ids)-1))
        unsupported+=max(0,data.count(SUFFIX)-matched)
        scenes[scene]=ids
    return records,scenes,locations,eligible,unsupported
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
    records,scenes,locations,eligible,unsupported=catalog
    memory=memory_factory(root,"RealLive");model=None
    ordered=list(dict.fromkeys(id for sc in order_scenes(scenes) for id in scenes[sc]))
    background=deque(ordered);urgent=deque();looked=set();seen=set();done=set();rejected=set();too_long=set();attempts={}
    cached=new=errors=0;reason="";state="restoring"
    def alive():return not (ipc/"stop.json").exists() and owner_alive(owner["pid"])
    def report(s=None):
        v=dict(schema="ia-reallive-opus-v1",profile=PROFILE,state=s or state,reason=reason,scenes=len(scenes),eligible=eligible,unique=len(records),unsupported=unsupported,cached=cached,new=new,ready=len(done),captured=len(seen),capacity_rejected=len(too_long),rejected=len(rejected),errors=errors)
        for p in (side/"opus.json",ipc/"progress.json"):
            try:save(p,v)
            except OSError:pass
    def usable(id,t):
        raw,s=records[id]
        return bool(t and not quality("en",s,t) and slot(raw,t) and slot(raw,t)!=raw)
    def publish(id,t):
        raw,s=records[id]
        save(ipc/"results"/(id+".json"),{"id":id,"hex":slot(raw,t).hex()})
        done.add(id)
    def lookup(id):
        nonlocal cached,errors
        if id in looked:return
        looked.add(id)
        try:
            t=memory.get(id,"en",records[id][1])
            if usable(id,t):publish(id,t);cached+=1
        except Exception:errors+=1
    def capture():
        found=[]
        for p in (ipc/"requests").glob("*.json"):
            if p.stem in seen:continue
            try:v=load(p,512)
            except (OSError,ValueError):continue
            id=v.get("id")
            if id!=p.stem or id not in records or type(v.get("seq"))!=int:continue
            found.append((v["seq"],id))
        for _,id in sorted(found):
            seen.add(id)
            ahead=[id]
            # Duplicate utterances may appear in many scenes. Only a unique
            # location is evidence for prefetching adjacent records.
            if len(locations[id])==1:
                scene,pos=locations[id][0];ahead+=scenes[scene][pos+1:pos+25]
            for item in reversed(ahead):urgent.appendleft(item)
    try:
        report()
        # Restore only recorded cache keys; avoid 79,000 useless cache
        # queries before the first inference on a cold launch.
        if hasattr(memory,"db"):
            try:
                with memory.lock:keys={row[0] for row in memory.db.execute("SELECT key_sha256 FROM translations")}
                for id in ordered:
                    if not alive():return
                    if id in keys:lookup(id)
            except Exception:errors+=1
        # Service active requests before each background batch.
        while alive():
            capture()
            group=[]
            while len(group)<6:
                q=urgent if urgent else background
                if not q:break
                id=q.popleft()
                if id in done or id in rejected or id in too_long or id in group:continue
                lookup(id)
                if id not in done:group.append(id)
            if not group:
                state="running";report();time.sleep(.25);continue
            texts=[records[id][1] for id in group]
            try:
                if model is None:model=model_factory(engine)
                answers=model.translate_many("en",texts)
                if len(answers)!=len(group):fail("LOTE")
                retry=[i for i,(id,t) in enumerate(zip(group,answers)) if not usable(id,t)]
                try:extras=alternatives(model,[texts[i] for i in retry]) if retry else []
                except Exception:
                    errors+=1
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
                        except Exception:errors+=1
                    elif any(x and not quality("en",texts[i],x) for x in pool):too_long.add(id)
                    else:rejected.add(id)
                state="running";reason=""
            except Exception:
                errors+=1;reason="OPUS_REINTENTO";state="model-error"
                for id in group:
                    if id in done or id in rejected or id in too_long:continue
                    attempts[id]=attempts.get(id,0)+1
                    if attempts[id]>=3:rejected.add(id)
                    else:urgent.append(id)
                report();time.sleep(min(8,2**min(3,max(attempts.values(),default=1))))
            report()
    finally:
        report("exited")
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
    # Generic synthetic probe; no game text is bundled.
    raw=b'"Thank you for your help."';id=sha(raw)
    cat=({id:(raw,source(raw))},{9030:[id]},{id:[(9030,0)]},1,0)
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);side=root/"IA Traductora"/".local"/"RealLive";ipc=side/"probe"
        for p in (ipc/"requests",ipc/"results"):p.mkdir(parents=True)
        for warm in (False,True):
            (ipc/"stop.json").unlink(missing_ok=True);(ipc/"results"/(id+".json")).unlink(missing_ok=True)
            def factory(e):
                if warm:fail("SELFTEST_CACHE")
                return model_factory(e)
            t=threading.Thread(target=run_catalog,args=(root,engine,side,ipc,{"pid":os.getpid()},cat,factory,memory_factory,quality),daemon=True);t.start()
            try:
                end=time.monotonic()+120
                while t.is_alive() and not (ipc/"results"/(id+".json")).exists() and time.monotonic()<end:time.sleep(.1)
                v=load(ipc/"results"/(id+".json"));dst=bytes.fromhex(v["hex"])
                if len(dst)!=len(raw) or dst==raw or not dst.startswith(b'"'):fail("SELFTEST")
            finally:save(ipc/"stop.json",{"normal":True});t.join(20)
            if t.is_alive():fail("SELFTEST_STOP")
