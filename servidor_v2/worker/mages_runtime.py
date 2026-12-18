"""MAGES SC3, verified English profile. Read-only archives; local OPUS.
The game uses indexed two-byte glyphs, not Shift-JIS or UTF-8. Numeric
Latin glyph ranges correspond to the public sghd SC3 charset specification.
No game text, fonts or archives are bundled.
"""
from __future__ import annotations
from pathlib import Path
from collections import deque
import hashlib,json,os,re,struct,time,unicodedata

PROFILE="mages-sc3-native-v1"
EXE_SHA="a1a685068d017b34b08a15c4ea702e5507ce0c2c39be95652cb3aadb9b18c4cd"
COZ_SHA="574d8fad95f586ae79f7bb2a010cf4b7528f442b3fa401cbfb58a5c18b7a0788"
BASE_SHA="c80d5e67ad8d4c899c7b39b29d67f6d8f251a9618b6af73105982559baf195a5"
PACK_SHA="1cc9ecf37b5dd0d6607d396336ab58370a15f57b58b7574a5e78149ee6db1ec1"
LATIN="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
G={**dict(enumerate(LATIN,1)),**dict(enumerate(LATIN,128)),0:" ",63:" ",
   64:"/",65:":",66:"-",67:";",68:"!",69:"?",70:"'",71:".",72:"@",73:"#",74:"%",75:"~",76:"*",77:"&",78:"'",79:"(",80:")",82:"^",83:">",84:"+",85:"<",88:"=",89:'"',90:"$",91:"'",92:",",93:"[",94:"\\",95:"]",96:"_",97:"{",98:"|",99:"}",
   127:"...",190:",",191:".",192:",",193:".",194:":",195:";",196:"?",197:"!",200:"'",201:"'",202:'"',203:'"',204:"(",205:")",208:"[",209:"]",210:"{",211:"}",216:'"',217:'"',218:'"',219:'"',222:"<",223:">",227:"...",228:"~",229:"-",2857:"é",2858:"ü"}
ENC={c:i for i,c in G.items() if len(c)==1 and ord(c)<128}
ENC.update({" ":63,"'":201,'"':203,".":193,",":192,"?":196,"!":197})
ENC.update({c:i for i,c in enumerate(LATIN,128)})
CONTROL={0,1,2,3,5,8,9,10,11,14,15,24,25,26,30,31}
def sha(b):return hashlib.sha256(b).hexdigest()
def abort(code):raise ValueError("IA_MAGES_"+code)
def good_file(p,limit):
    if p.is_symlink() or not p.is_file() or getattr(p.lstat(),"st_file_attributes",0)&0x400 or not 0<p.stat().st_size<=limit:abort("ARCHIVO_INVALIDO")
    return p.read_bytes()
def load(p,limit=65536):return json.loads(good_file(p,limit))
def save(p,v):
    t=p.with_suffix(".tmp")
    if t.is_symlink():abort("IPC_INVALIDO")
    t.write_text(json.dumps(v,ensure_ascii=True,separators=(",",":")),encoding="utf8")
    for attempt in range(6):
        try:os.replace(t,p);return
        except PermissionError:
            if attempt==5:raise
            time.sleep(.02*(attempt+1))
def owner_alive(pid):
    if pid==os.getpid():return True
    if os.name=="nt":
        import ctypes
        k=ctypes.windll.kernel32
        k.OpenProcess.restype=ctypes.c_void_p
        h=k.OpenProcess(0x100000,False,pid)
        if not h:return False
        try:return k.WaitForSingleObject(ctypes.c_void_p(h),0)==258
        finally:k.CloseHandle(ctypes.c_void_p(h))
    try:os.kill(pid,0);return True
    except OSError:return False
def tokens(b):
    p=0;out=[]
    while p<len(b) and p<16384:
        start=p;c=b[p];p+=1
        if c==255:return out,p
        if c>=128:
            if p>=len(b) or (c-128)*256+b[p]>=2895:abort("GLIFO_INVALIDO")
            p+=1;k=128
        elif c in CONTROL:k=c
        elif c in (12,17,18,19):p+=2;k=c
        elif c in (4,21):
            k=c
            while p<len(b) and b[p]:
                q=b[p];p+=(2+((q>>5)&3)) if q&128 else 2
            p+=1
        else:abort("CONTROL_INVALIDO")
        if p>len(b):abort("CADENA_TRUNCADA")
        out.append((k,b[start:p]))
    abort("TERMINADOR_AUSENTE")
def glyph(index):return (0x8000+index).to_bytes(2,"big")
def encode(text):
    # This edition's native atlas has no complete Spanish accented alphabet.
    # Keep both available accents, transliterate unsupported ones; never
    # invent glyphs nor change the game's font.
    text=text.translate(str.maketrans({"¿":"","¡":"","“":'"',"”":'"',"‘":"'","’":"'","—":"-","–":"-","…":"...","«":'"',"»":'"'}))
    out=bytearray()
    for c in text:
        if c in "éü":idx=2857 if c=="é" else 2858
        elif c in ENC:idx=ENC[c]
        else:
            norm="".join(x for x in unicodedata.normalize("NFKD",c) if not unicodedata.combining(x))
            if not norm or any(x not in ENC for x in norm):return None
            for x in norm:out.extend(glyph(ENC[x]))
            continue
        out.extend(glyph(idx))
    return bytes(out)
def skeleton(ts):
    out=bytearray();speaker=False;run=False
    for k,b in ts:
        if k==128 and not speaker:
            if not run:out.append(128);run=True
            continue
        run=False;out.extend(b)
        if k==1:speaker=True
        if k==2:speaker=False
    return bytes(out)
def valid(src,dst):
    if not dst or len(dst)>min(16384,len(src)*4+64):return False
    try:
        a,n=tokens(src);b,m=tokens(dst)
        return n==len(src) and m==len(dst) and skeleton(a)==skeleton(b)
    except ValueError:return False
def plan(raw):
    """Keep speaker, non-Latin glyphs, outer punctuation, and every control.
    Each record is published atomically; never mix translated/English runs."""
    ts,n=tokens(raw);assert n==len(raw)
    parts=[];run=[];speaker=False
    def flush():
        if not run:return
        raw=b"".join(b for _,b in run)
        text="".join(c for c,_ in run)
        m=re.search(r"[A-Za-zéü]",text)
        if not m or not re.search(r"[A-Za-z]{2}|\b[AI]\b",text):
            parts.append((raw,None,b"",b""))
        else:
            left=0;right=len(run)
            while left<right and run[left][0] in (" ","'",'"',"(","[","{"):left+=1
            while right>left and run[right-1][0] in (" ","'",'"',")","]","}"):right-=1
            body="".join(c for c,_ in run[left:right])
            # Quotes in the middle of a phrase are ordinary display glyphs,
            # not commands. Single quotes avoid a false native quote rejection.
            body=body.replace('"',"'")
            if body.strip() and len(body)<=1200:
                parts.append((raw,body,b"".join(b for _,b in run[:left]),b"".join(b for _,b in run[right:])))
            else:parts.append((raw,None,b"",b""))
        run.clear()
    for k,b in ts:
        c=G.get(int.from_bytes(b,"big")-0x8000) if k==128 else None
        if c is not None and not speaker:run.append((c,b));continue
        flush();parts.append((b,None,b"",b""))
        if k==1:speaker=True
        if k==2:speaker=False
    flush();parts.append((b"\xff",None,b"",b""))
    return parts
def repack(raw,parts,translations):
    out=bytearray()
    for b,t,left,right in parts:
        if t is None:out+=b;continue
        target=translations.get(t)
        if not target:return None
        enc=encode(target)
        if not enc:return None
        out+=left+enc+right
    r=bytes(out)
    return r if valid(raw,r) else None
def catalogue(b):
    if len(b)<64 or b[:4]!=b"MPK\0":abort("MPK_INVALIDO")
    version,count=struct.unpack_from("<II",b,4)
    if version!=0x20000 or not 0<count<=1024 or 64+count*256>len(b):abort("MPK_INDICE")
    records={};order=[];ranges=[];scenes=0
    for i in range(count):
        p=64+256*i;flags,fid,off,n,size=struct.unpack_from("<IIQQQ",b,p)
        if flags or fid!=i or size!=n or off%2048 or off<64+256*count or n<12 or off+n>len(b):abort("MPK_ENTRADA")
        ranges.append((off,off+n))
        name=b[p+32:p+256].rstrip(b"\0").decode("ascii")
        if not name.endswith(".SCX"):abort("MPK_ENTRADA")
        scene=name.startswith("SG")
        if not scene and name not in ("_MAIL.SCX","_ATCH.SCX","_TIPS.SCX"):continue
        s=b[off:off+n]
        if s[:4]!=b"SC3\0":abort("SC3_INVALIDO")
        a,z=struct.unpack_from("<II",s,4)
        if not 12<=a<=z<=len(s) or (z-a)%4:abort("SC3_INDICE")
        ptr=[struct.unpack_from("<I",s,j)[0] for j in range(a,z,4)]
        if any(not z<=j<len(s) for j in ptr):abort("SC3_INDICE")
        sortedptr=sorted(set(ptr+[len(s)]));end=dict(zip(sortedptr,sortedptr[1:]))
        for idx,p in enumerate(ptr):
            ts,used=tokens(s[p:end[p]])
            if scene and not any(k==3 for k,_ in ts):continue
            raw=s[p:p+used];parts=plan(raw)
            if not any(t is not None for _,t,_,_ in parts):continue
            records[(fid,idx)]=(sha(raw),raw,parts)
            order.append((fid,idx))
        scenes+=1
    if any(a[1]>b[0] for a,b in zip(sorted(ranges),sorted(ranges)[1:])):abort("MPK_SOLAPADO")
    # The title/prologue first, then the other story scenes and auxiliary text.
    order.sort(key=lambda r:(r[0]<12,r[0],r[1]))
    return records,order,scenes
def run(root,engine,session,model_factory,memory_factory,quality):
    root=root.resolve();side=root/"IA Traductora"/".local"/"MAGES";ipc=side/session
    if not re.fullmatch(r"live-[0-9a-f]{32}",session or ""):abort("SESION_INVALIDA")
    for p in (side.parent.parent,side.parent,side,ipc,ipc/"requests",ipc/"results"):
        if not p.is_dir() or p.is_symlink() or getattr(p.lstat(),"st_file_attributes",0)&0x400:abort("SESION_INVALIDA")
    owner=load(ipc/"owner.json")
    if owner.get("schema")!="ia-mages-owner-v1" or type(owner.get("pid"))!=int or not owner_alive(owner["pid"]):abort("SESION_INVALIDA")
    rc=load(root/".ia-mages-install-v1")
    if rc.get("schema")!="ia-mages-install-v1" or rc.get("profile")!=PROFILE or rc.get("game_exe")!="Game.exe":abort("EDICION_NO_VERIFICADA")
    for rel,digest,limit in (("Game.exe",EXE_SHA,64<<20),("GATE/dinput8.dll",COZ_SHA,32<<20),("USRDIR/script.mpk",BASE_SHA,32<<20)):
        if sha(good_file(root/rel,limit))!=digest:abort("EDICION_NO_VERIFICADA")
    b=good_file(root/"languagebarrier"/"enscript.mpk",32<<20)
    if sha(b)!=PACK_SHA:abort("MPK_CAMBIADO")
    records,order,scenes=catalogue(b)
    return run_catalog(root,engine,side,ipc,owner,records,order,scenes,model_factory,memory_factory,quality)
# File IDs 12..189 are the story scripts of the hash-pinned edition.
# The three auxiliary script IDs are mail, attachments and TIPS.
STORY_START=12
REVISION="story-priority-v5"
def is_story(r):return r[0]>=STORY_START

class StoryQueue:
    """Separate live story, short scene lookahead and auxiliary preloads."""
    def __init__(self,records,order):
        self.records=records
        self.story=deque(r for r in order if is_story(r))
        self.aux=deque(r for r in order if not is_story(r))
        self.live={};self.near={};self.aux_live=deque()
        self.requested=set();self.lookahead=set();self.active=None
        self.retry_story=deque();self.retry_aux=deque()
    def capture(self,r):
        if r in self.requested:return
        self.requested.add(r)
        fid,idx=r
        if not is_story(r):
            self.aux_live.append(r);return
        self.active=fid
        self.live.setdefault(fid,deque()).append(r)
        # Never enqueue dozens of TIPS for each preload. Story prefetch
        # follows the current scene only, with a bounded window per hint.
        q=self.near.setdefault(fid,deque())
        for i in range(1,25):
            next_r=(fid,idx+i)
            if next_r in self.records and next_r not in self.lookahead:
                self.lookahead.add(next_r);q.append(next_r)
    def defer(self,r):
        (self.retry_story if is_story(r) else self.retry_aux).append(r)
    def pop(self,aux_turn,skip):
        def take(q):
            while q:
                r=q.popleft()
                if not skip(r):return r
            return None
        # Aux live gets at most one batch after five story batches. No
        # uncaptured auxiliary background is allowed to jump the story.
        if aux_turn:
            r=take(self.aux_live) or take(self.retry_aux)
            if r is not None:return r
        if self.active is not None:
            r=take(self.live[self.active]) or take(self.near[self.active])
            if r is not None:return r
        for fid,q in self.live.items():
            if fid!=self.active:
                r=take(q)
                if r is not None:return r
        r=take(self.retry_story) or take(self.story)
        if r is not None:return r
        return take(self.aux_live) or take(self.retry_aux) or take(self.aux)

def run_catalog(root,engine,side,ipc,owner,records,order,scenes,model_factory,memory_factory,quality):
    memory=memory_factory(root,"MAGES")
    completed=set();rejected=set();seen=set();trans={};looked_up=set();model=None
    scheduler=StoryQueue(records,order)
    story_ids={records[r][0] for r in order if is_story(r)}
    cached=new=errors=restored=inference_errors=cache_errors=ipc_errors=0
    story_requests=aux_requests=story_batches=0
    phase="restoring";reason="";retry=0;streak=0
    term_errors={};publish_errors={};held=None
    def alive():return not (ipc/"stop.json").exists() and owner_alive(owner["pid"])
    def report(state=None):
        story_ready=len(completed&story_ids)
        v={"schema":"ia-mages-opus-v1","profile":PROFILE,"revision":REVISION,"state":state or phase,"reason":reason,"scenes":scenes,"eligible":len(records),"cached":cached,"new":new,"rejected":len(rejected),"ready":len(completed),"errors":errors,"captured":len(seen),"restored":restored,"story_ready":story_ready,"aux_ready":len(completed)-story_ready,"story_requests":story_requests,"aux_requests":aux_requests,"captured_ready":len(completed&seen),"inference_errors":inference_errors,"cache_errors":cache_errors,"ipc_errors":ipc_errors}
        for p in (side/"opus.json",ipc/"progress.json"):
            try:save(p,v)
            except OSError:pass
    def requests():
        nonlocal story_requests,aux_requests
        found=[]
        for p in (ipc/"requests").glob("*.json"):
            if p.stem in seen:continue
            try:v=load(p,512)
            except (OSError,ValueError):continue
            r=(v.get("file"),v.get("index"))
            if any(type(x)!=int for x in r) or r not in records or v.get("id")!=records[r][0] or p.stem!=v["id"]:continue
            seq=v.get("seq",0)
            if type(seq)!=int or seq<0:seq=0
            found.append((seq,p.stem,r))
        for _,id,r in sorted(found):
            if id in seen:continue
            seen.add(id);scheduler.capture(r)
            if is_story(r):story_requests+=1
            else:aux_requests+=1
    def mkey(t):return sha(("mages-sc3-en-v1\0"+t).encode("utf8"))
    def accepted(t,o):
        return bool(o and len(o)<=1600 and not quality("en",t,o) and encode(o))
    def terms(r):return list(dict.fromkeys(t for _,t,_,_ in records[r][2] if t))
    def lookup(t):
        nonlocal cached,cache_errors,errors
        if t in trans or t in looked_up:return
        looked_up.add(t)
        try:
            old=memory.get(mkey(t),"en",t)
            if accepted(t,old):trans[t]=old;cached+=1
        except Exception:
            errors+=1;cache_errors+=1
    def publish(r,restore=False):
        nonlocal restored,errors,ipc_errors
        id,raw,parts=records[r]
        if id in completed:return True
        dst=repack(raw,parts,trans)
        if dst is None:return False
        try:save(ipc/"results"/(id+".json"),{"id":id,"hex":dst.hex()})
        except OSError:
            errors+=1;ipc_errors+=1
            publish_errors[id]=publish_errors.get(id,0)+1
            if publish_errors[id]<3:scheduler.defer(r)
            else:rejected.add(id)
            return False
        completed.add(id)
        if restore:restored+=1
        return True
    def fail(exc,default):
        nonlocal phase,reason,retry,streak
        streak+=1;phase="model-error";code=str(exc)
        reason=code if re.fullmatch(r"IA_[A-Z0-9_]{1,64}",code) else default
        retry=time.monotonic()+min(16,2**min(streak,4))
    def infer(batch):
        # A failing item must not repeatedly poison the other five. Split
        # only on a batch exception and keep every accepted result.
        nonlocal errors,inference_errors,cache_errors,new
        try:
            answers=model.translate_many("en",batch)
            if len(answers)!=len(batch):abort("LOTE_INVALIDO")
        except Exception as exc:
            errors+=1;inference_errors+=1
            if len(batch)>1:
                mid=len(batch)//2
                a,ea=infer(batch[:mid]);b,eb=infer(batch[mid:])
                return a or b,eb or ea or exc
            t=batch[0];term_errors[t]=term_errors.get(t,0)+1
            return False,exc
        for t,o in zip(batch,answers):
            if not accepted(t,o):
                # NeuralOPUS has already performed its quality retry.
                term_errors[t]=3;continue
            trans[t]=o;new+=1
            try:memory.put(mkey(t),"en",t,o)
            except Exception:
                # An on-disk failure must not discard an in-memory result.
                errors+=1;cache_errors+=1
        return True,None
    def unavailable(r):return records[r][0] in completed or records[r][0] in rejected
    try:
        report()
        # All reusable records become visible to the native getter BEFORE
        # loading the model or generating anything new. Story first.
        for i,r in enumerate(order):
            if i%128==0 and not alive():return
            if unavailable(r):continue
            ts=terms(r)
            for t in ts:lookup(t)
            if all(t in trans for t in ts):publish(r,restore=True)
        phase="running";report()
        while alive():
            requests()
            if time.monotonic()<retry:report();time.sleep(.25);continue
            group=[];needed=[];selected=set()
            aux_turn=story_batches>=5
            def skip(r):
                return unavailable(r) or records[r][0] in selected
            while len(group)<6:
                if held is not None:
                    r=held;held=None
                    if skip(r):continue
                    # A deferred auxiliary cannot leak into a story batch.
                    if not is_story(r) and not aux_turn:
                        scheduler.defer(r);continue
                else:r=scheduler.pop(aux_turn,skip)
                if r is None:break
                # Keep story/aux batches separate so the quota is explicit.
                if group and is_story(r)!=is_story(group[0]):
                    held=r;break
                ts=terms(r)
                if any(t not in trans and term_errors.get(t,0)>=3 for t in ts):
                    rejected.add(records[r][0]);continue
                fresh=[t for t in ts if t not in trans and t not in needed]
                if group and len(needed)+len(fresh)>6:
                    held=r;break
                group.append(r);selected.add(records[r][0]);needed.extend(fresh)
            if not group:
                report();time.sleep(.25);continue
            if is_story(group[0]):story_batches+=1
            else:story_batches=0
            if needed and model is None:
                try:model=model_factory(engine)
                except Exception as exc:
                    errors+=1;inference_errors+=1
                    for r in group:scheduler.defer(r)
                    fail(exc,"OPUS_CARGA");report();continue
            worked=False;last_error=None
            for offset in range(0,len(needed),6):
                if not alive():break
                ok,exc=infer(needed[offset:offset+6])
                worked=worked or ok
                if exc is not None:last_error=exc
            for r in group:
                ts=terms(r)
                if any(t not in trans and term_errors.get(t,0)>=3 for t in ts):
                    rejected.add(records[r][0]);continue
                if not all(t in trans for t in ts):
                    scheduler.defer(r);continue
                if not publish(r) and records[r][0] not in publish_errors:
                    rejected.add(records[r][0])
            if last_error is not None and not worked:
                # Only total inference failures slow the worker, never a
                # single bad input or a disk/IPC error.
                fail(last_error,"OPUS_INFERENCIA")
            else:
                phase="running";reason="";streak=0;retry=0
            report()
    finally:
        report("exited")
        if hasattr(memory,"close"):memory.close()
        elif hasattr(memory,"db"):memory.db.close()
def selftest(engine,model_factory,memory_factory,quality):
    """Real OPUS, same native byte encoder and persistent cache."""
    import tempfile,threading
    phrases=["Thank you for your help.","Good morning, my friend.","The train leaves in the evening.","Please close the door."]
    with tempfile.TemporaryDirectory(prefix="ia-mages probe ") as tmp:
        root=Path(tmp);side=root/"IA Traductora"/".local"/"MAGES";ipc=side/"probe"
        for p in (ipc/"requests",ipc/"results"):p.mkdir(parents=True)
        raw=[b"\x01"+encode("Alex")+b"\x02"+encode(t)+b"\x03\xff" for t in phrases]
        records={(12,i):(sha(r),r,plan(r)) for i,r in enumerate(raw)}
        def session(expect_cache):
            errors=[]
            def work():
                try:run_catalog(root,engine,side,ipc,{"pid":os.getpid()},records,list(records),1,model_factory,memory_factory,quality)
                except Exception as e:errors.append(e)
            (ipc/"stop.json").unlink(missing_ok=True)
            for f in (ipc/"results").glob("*.json"):f.unlink()
            (ipc/"progress.json").unlink(missing_ok=True)
            thread=threading.Thread(target=work,daemon=True);thread.start()
            try:
                end=time.monotonic()+120
                while time.monotonic()<end and thread.is_alive() and not errors:
                    if len(list((ipc/"results").glob("*.json")))==len(phrases):break
                    time.sleep(.1)
                if errors or len(list((ipc/"results").glob("*.json")))!=len(phrases):abort("SELFTEST_OPUS")
                for id,r,_ in records.values():
                    dst=bytes.fromhex(load(ipc/"results"/(id+".json"))["hex"])
                    if dst==r or not valid(r,dst):abort("SELFTEST_SC3")
            finally:
                save(ipc/"stop.json",{"normal":True});thread.join(20)
            if thread.is_alive() or errors:abort("SELFTEST_WORKER")
            p=load(ipc/"progress.json")
            if expect_cache and p["cached"]<len(phrases):abort("SELFTEST_CACHE")
        session(False);session(True)
