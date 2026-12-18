"""Read-only QLIE/FilePack v1 English profile; private asynchronous OPUS.
No original archive, script, executable, font or save is modified.
The v2 name-byte transform is documented by GARbro (morkt, MIT).
"""
from __future__ import annotations
import hashlib, json, os, re, struct, time, unicodedata
from pathlib import Path
from collections import OrderedDict, deque

PROFILE="qlie-ansi-draw-v1"
EXE_SHA="aec925897646253f1e03d8dd90158735559afcf6bd05b5a18cb6d10b0c132a6f"
PACK_SHA="9c9d8b358833972adf055f88c905aab1e3bf73e4778cb836311de0b335277225"
MAX_PACK=32*1024*1024
VOICE=re.compile(r"^(?:none|[A-Za-z0-9]+_[A-Za-z0-9_]+\d{3}),[^,\r\n]{1,100},")
PUNCT=str.maketrans({"､":",","「":'"',"」":'"',"『":'"',"』":'"',"―":"-","─":"-","ー":"-","～":"~","　":" ","♪":" "})
BAD_START=("^","@","\\","//","*","#","$",";","[","{","|","<",">","!")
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
    os.replace(t,p)
def source_key(text):return sha(text.encode("ascii"))
def cache_key(text):return sha(("qlie-en-v1\0"+text).encode("ascii"))
def normalize(text):
    text=" ".join(text.translate(PUNCT).split())
    if text.startswith('"') and text.endswith('"') and len(text)>2:text=text[1:-1].strip()
    if not 1<=len(text)<=650 or any(ord(c)<32 or ord(c)>126 for c in text):return None
    if text.startswith(BAD_START) or re.search(r"[\[\]{}\\<>|^@]",text):return None
    if not re.search(r"[A-Za-z]{2}",text):return None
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
def script_groups(blob):
    text=blob.decode("cp932")
    group=[]
    def finish():
        if not group:return None
        s=normalize(" ".join(group));group.clear();return s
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
def catalog(raw):
    entries=filepack(raw)
    scripts=[(n,b) for n,b in entries if n.lower().endswith(".s") and n.startswith("シナリオ\\")]
    if not scripts:abort("GUIONES_AUSENTES")
    # The common route starts first, then remaining scenes in archive order.
    scripts.sort(key=lambda v: (not v[0].rsplit("\\",1)[-1].startswith("kyo_"),v[0]))
    texts=OrderedDict();order=[]
    for _,b in scripts:
        for s in script_groups(b):
            k=source_key(s)
            if k not in texts:texts[k]=s;order.append(k)
    return len(scripts),texts,order
def rendered(out):
    if not isinstance(out,str):return None
    out=out.translate(str.maketrans({"¿":"","¡":"","“":'"',"”":'"',"‘":"'","’":"'","…":"...","–":"-","—":"-"}))
    out=unicodedata.normalize("NFKD",out)
    out=" ".join("".join(c for c in out if not unicodedata.combining(c)).split())
    if not 1<=len(out)<=650 or any(ord(c)<32 or ord(c)>126 for c in out) or any(c in out for c in "[]{}\\<>|^@"):return None
    return out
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
    scenes,texts,order=catalog(raw); del raw
    pos={k:i for i,k in enumerate(order)}
    active=deque();active_set=set();done=set();attempted=set()
    memory=memory_factory(root,"QLIE")
    model=None;cached=new=rejected=captures=0
    report={"schema":"ia-qlie-opus-v1","profile":PROFILE,"state":"running","scenes":scenes,"eligible":len(order),"cached":0,"new":0,"rejected":0,"captured":0,"ready":0}
    def status(state="running"):
        report.update(state=state,cached=cached,new=new,rejected=rejected,captured=captures,ready=len(done))
        save_json(side/"opus.json",report);save_json(ipc/"progress.json",report)
    def publish(k,out):
        if k not in done:
            save_json(ipc/("out-"+k+".json"),{"schema":"ia-qlie-result-v1","id":k,"text":out});done.add(k)
    def prior(k):
        nonlocal cached
        s=texts[k];out=memory.get(cache_key(s),"en",s)
        out=rendered(out) if out and not quality("en",s,out) else None
        if out:
            publish(k,out);cached+=1;return True
        return False
    def alive():return not (ipc/"stop.json").exists() and owner_alive(owner["pid"])
    next_index=0;last_stat=0;last_req=""
    status()
    try:
        while alive():
            # Priority is exact current dialogue then 120 following catalogue
            # records. One overwritten mailbox prevents a file backlog on skip.
            try:
                req=load_json(ipc/"request.json")
                key=req.get("id","");s=req.get("text","")
                if (req.get("schema")=="ia-qlie-request-v1" and key!=last_req and
                    isinstance(s,str) and normalize(s)==s and source_key(s)==key):
                    last_req=key;captures+=1
                    texts.setdefault(key,s)
                    requested=[key]
                    if key in pos:requested+=order[pos[key]+1:pos[key]+121]
                    active.clear();active_set.clear()
                    for k in requested:
                        if k not in done and k not in attempted:active.append(k);active_set.add(k)
            except (OSError,ValueError,TypeError):pass
            batch=[]
            while len(batch)<8 and (active or next_index<len(order)):
                if active:k=active.popleft();active_set.discard(k)
                else:k=order[next_index];next_index+=1
                if k in done or k in attempted or k in batch:continue
                if prior(k):continue
                batch.append(k)
            if batch:
                try:
                    if model is None:model=model_factory(engine)
                    outputs=model.translate_many("en",[texts[k] for k in batch])
                    if len(outputs)!=len(batch):abort("OPUS_RESPUESTA")
                    for k,out in zip(batch,outputs):
                        attempted.add(k);s=texts[k]
                        if not out or quality("en",s,out) or not rendered(out):rejected+=1;continue
                        if memory.put(cache_key(s),"en",s,out):
                            publish(k,rendered(out));new+=1
                        else:rejected+=1
                except Exception:
                    # Preserve originals and retry after a short delay, not in
                    # the game's native call. Keep outstanding keys available.
                    model=None
                    for k in reversed(batch):
                        if k not in done and k not in attempted:active.appendleft(k)
                    status("model-error");time.sleep(.8)
            else:time.sleep(.08)
            if time.monotonic()-last_stat>.4:status();last_stat=time.monotonic()
    finally:
        status("exited")
        if hasattr(memory,"db"):memory.db.close()
