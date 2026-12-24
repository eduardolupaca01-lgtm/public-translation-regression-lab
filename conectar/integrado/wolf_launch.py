"""Bounded retries for Windows file sharing and the worker's session lock."""
import errno,time
from contextlib import contextmanager

def transient(exc):
    return getattr(exc,'winerror',None) in (5,32,33) or (getattr(exc,'winerror',None) is None and getattr(exc,'errno',None) in (errno.EACCES,errno.EAGAIN,errno.EDEADLK))

def retry_start(action,seconds=8,clock=time.monotonic,sleep=time.sleep,onretry=lambda n:None):
    end=clock()+seconds;n=0
    while True:
        try:return action()
        except OSError as e:
            if not transient(e) or clock()>=end:raise
            n+=1;onretry(n);sleep(min(.2*n,.8,max(0,end-clock())))


def atomic_resource_replace(path,data,seconds=.8,onretry=lambda n:None,*,replace=None,clock=time.monotonic,sleep=time.sleep):
    """Keep the old file complete while WOLF holds a transient read handle.
    Stage bytes exactly once in the same directory; never truncate or edit
    the live resource in place. The caller validates its private destination.
    """
    import os,tempfile
    from pathlib import Path
    path=Path(path);replace=replace or os.replace
    with tempfile.NamedTemporaryFile(dir=path.parent,prefix='.ia-wolf-write-',suffix='.tmp',delete=False) as stream:
        tmp=Path(stream.name);stream.write(data)
    try:retry_start(lambda:replace(tmp,path),seconds=seconds,clock=clock,sleep=sleep,onretry=onretry)
    finally:tmp.unlink(missing_ok=True)

@contextmanager
def session_lock(path,locking=None,seconds=12,onretry=lambda n:None):
    if locking is None:
        import msvcrt
        locking=lambda f,release:msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK if release else msvcrt.LK_NBLCK,1)
    deadline=time.monotonic()+seconds
    with retry_start(lambda:path.open('a+b'),seconds=seconds,onretry=onretry) as f:
        def acquire():
            f.seek(0);locking(f,False)
        retry_start(acquire,seconds=max(0,deadline-time.monotonic()),onretry=onretry)
        try:yield
        finally:
            f.seek(0)
            try:locking(f,True)
            except OSError:pass

class SessionActive(Exception):
    """The lock belongs to a verified live launch of this same game."""

def automatic_queue_pass(side,worker):
    # Loaded and validated ready receipt only. A legacy reader needs its
    # scripts before play because it can retain loaded pages/aliases.
    # Ordinary nonlegacy titles keep their original startup policy unless
    # newly discovered typed interaction keys still need preparation.
    if worker.get('indirect_display_contract')=='mixed-v35':
        # A loaded database cannot be safely swapped under the player.
        # Finish pending pages before play. Paused passes reuse the vault.
        if not worker.get('pending',0) or worker.get('mixed_prepared_v35'):return False
    elif worker.get('verified_evtext_reader'):return False
    elif worker.get('legacy_evtext_state')!='validated_reader' and not worker.get('interaction_pending_keys',0):return False
    if not (worker.get('pending',0) or worker.get('interaction_scan_revision')!=31 or worker.get('interaction_pending_keys',0)):return False
    from wolf_memory import ordinary
    cfg=side/'wolf-preparation.txt'
    try:
        if ordinary(cfg) and cfg.is_file() and cfg.stat().st_size<64 and cfg.read_bytes().strip().lower()==b'fast':return False
    except OSError:pass
    return True

def requested_queue_pass(side,key_state):
    # One explicit Shift launch, or an opt-in text setting for accessibility.
    # Ordinary boot and earlier policy values never select a long pass.
    from wolf_memory import ordinary
    try:
        if key_state() & 0x8000:return True
    except (OSError,AttributeError):pass
    p=side/'wolf-preparation.txt'
    try:
        return bool(ordinary(p) and p.is_file() and p.stat().st_size<64 and
                    p.read_bytes().strip().lower()==b'complete')
    except OSError:return False

def startup_mode(config,pending,variable_dialogues,opening_pending=0,static_pending=0):
    """Default: apply cached resources, then translate asynchronously."""
    if config in ('evtext','event-page'):return config
    if config=='30s':return 'opening'
    if config=='full':return 'opening' # legacy setting never blocks play
    if config=='auto' and pending and ((pending<=250 and static_pending>0) or (pending>=200 and static_pending>=max(120,pending*.6))):return 'static'
    if config=='auto' and opening_pending:return 'opening'
    return 'cached'

def preparation_budget(mode,startup,warm=False,wolf=True):
    # Inference budget, not a guaranteed total startup time: game copy,
    # resource indexing, model load and the current batch are not interruptible.
    if not wolf:return 30.0 if startup else 3.0
    if startup and mode=='cached':return 0.0
    if startup and mode in ('evtext','event-page'):return 15.0
    if warm and not startup and mode=='verified-entry':return 45.0
    if startup or warm:return 15.0
    return 3.0

def background_wait_seconds(worker):
    # The verified mixed reader has tens of thousands of pending fields.
    # If window detection misses an existing game, do not idle for 45s.
    if worker.get('indirect_display_contract')=='mixed-v35':return 1.0
    return 8.0 if worker.get('verified_evtext_reader') else 45.0

def background_needed(worker):
    # An empty translation queue does not mean the layout retry queue is
    # empty. Never start background work for unsupported/error states.
    if worker.get('state') in ('unsupported','error'):return False
    return bool(worker.get('prelaunch_pending',0)>0 or worker.get('fit_retry_pending',0)>0 or worker.get('export_pending_scan',False))

def is_owned_launch(record,game_sha,worker_exe,game_name,lookup,include_finalizing=False):
    """Exclude stale/mismatched PID, warm preparation, or unrelated worker."""
    from pathlib import Path
    try:
        if (record.get('game_sha')!=game_sha[:12] or record.get('mode')!='play'
            or record.get('state') not in (('starting','preparing','running','finalizing') if include_finalizing else ('starting','preparing','running'))):return False
        proc=lookup(int(record['worker_pid']))
        if not proc.is_running() or abs(proc.create_time()-float(record['worker_started']))>1.5:return False
        if Path(proc.exe()).resolve()!=Path(worker_exe).resolve():return False
        cmd=proc.cmdline()
        return game_name in cmd and game_sha in cmd and 'WOLF RPG' in cmd
    except Exception:return False


# WOLF Pro's native language selection (SysS74 / NextBoot_BasicFolder).
# Only a game-selected, existing loose folder can be used. Never synthesize
# a BasicData directory from a text export or modify the game's language.
DEFAULT_BASIC = "BasicData"
NATIVE_CORE = ("CommonEvent.dat", "DataBase.dat", "CDataBase.dat", "SysDatabase.dat")


def native_basic_folder(home,empty_default=DEFAULT_BASIC):
    import re
    from pathlib import Path
    from wolf_memory import ordinary
    home = Path(home)
    if not ordinary(home) or not home.is_dir():
        raise ValueError("WOLF_BASIC_CONFIG")
    path = home / "Game.ini"
    if not path.exists() and not path.is_symlink():
        return empty_default
    if not ordinary(path) or not path.is_file() or path.stat().st_size > 256 << 10:
        raise ValueError("WOLF_BASIC_CONFIG")
    raw = path.read_bytes()
    if len(raw) > 256 << 10:
        raise ValueError("WOLF_BASIC_CONFIG")
    try:
        text = raw.decode("utf-16") if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else raw.removeprefix(b"\xef\xbb\xbf").decode("latin1")
    except UnicodeError as exc:
        raise ValueError("WOLF_BASIC_CONFIG") from exc
    if "\0" in text:
        raise ValueError("WOLF_BASIC_CONFIG")
    section = ""
    values = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].casefold()
        elif section == "default" and "=" in line:
            key, value = line.split("=", 1)
            if key.strip().casefold() == "nextboot_basicfolder":
                values.append(value.strip())
    if len(values) > 1:
        raise ValueError("WOLF_BASIC_CONFIG_AMBIGUA")
    value = values[0] if values else ""
    if not value:return empty_default
    if value.casefold() == DEFAULT_BASIC.casefold():
        return DEFAULT_BASIC
    # Narrow single-component Windows-safe names, no paths or aliases.
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,63}", value):
        raise ValueError("WOLF_BASIC_NOMBRE")
    if re.fullmatch(r"(?i)(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])", value):
        raise ValueError("WOLF_BASIC_NOMBRE")
    return value


def verify_native_basic(home, folder, private=None):
    """Validate a complete existing loose locale; never create native data
    from a dump. A missing/unreadable project is acceptable only when an
    open native DB exactly matches the export scoped to that same locale.
    Reopen existing private DBs using the original proven schema, not by
    requiring their translated display values to match the original dump.
    Game.dat and TileSetData.dat are presence/integrity checks only.
    """
    from pathlib import Path
    from wolf_memory import ordinary
    from wolf_text import Resource
    from wolf_export_runtime import open_native_database
    root = Path(home)
    def locate(base):
        data = base / "Data"
        basic = data / folder
        if not all(ordinary(x) and x.is_dir() for x in (base, data, basic)):
            raise ValueError("WOLF_BASIC_FALTA")
        if any((data / (folder + ext)).exists() or (data / (folder + ext)).is_symlink()
               for ext in (".wolf", ".data")):
            raise ValueError("WOLF_BASIC_PAQUETE_AMBIGUO")
        return basic
    def bounded(path, limit, optional=False):
        try:
            path.lstat()
        except FileNotFoundError:
            if optional:
                return None
            raise ValueError("WOLF_BASIC_INCOMPLETA")
        if not ordinary(path) or not path.is_file() or not (0 if optional else 1) <= path.stat().st_size <= limit:
            raise ValueError("WOLF_BASIC_ESQUEMA" if optional else "WOLF_BASIC_INCOMPLETA")
        raw=path.read_bytes()
        if not (0 if optional else 1)<=len(raw)<=limit:
            raise ValueError("WOLF_BASIC_INCOMPLETA")
        return raw
    basic=locate(root)
    existing=locate(Path(private)) if private is not None else None
    for name in (*NATIVE_CORE, "Game.dat", "TileSetData.dat"):
        path=basic/name
        raw=bounded(path,32<<20)
        current=bounded(existing/name,32<<20) if existing else None
        if name not in NATIVE_CORE:
            if current is not None and current!=raw:
                raise ValueError("WOLF_BASIC_COPIA_DISTINTA")
            continue
        if name=="CommonEvent.dat":
            if raw[:6]!=b"\0W\0\0OL" or raw[7:10]!=b"FC\0":
                raise ValueError("WOLF_BASIC_ESTRUCTURA")
            doc=Resource(raw)
        else:
            project=bounded(path.with_suffix(".project"),16<<20,optional=True)
            if current is not None and bounded((existing/name).with_suffix(".project"),16<<20,optional=True)!=project:
                raise ValueError("WOLF_BASIC_COPIA_DISTINTA")
            # Exact source/row/column/value proof is performed before accepting
            # the fallback. An unknown native header remains unsupported.
            doc=open_native_database(raw,project,path,root)
        if current is not None and current!=raw:
            if not doc.same_structure(doc.reopen(current)):
                raise ValueError("WOLF_BASIC_COPIA_DISTINTA")
    return basic


ENGLISH_PAIR=('BasicData_EN','R18_BasicData_EN')

def paired_english_folders(home):
    """Recognize a complete split pair, not an arbitrary guessed locale."""
    from pathlib import Path
    from wolf_archive import packed_english_locale
    home=Path(home)
    return ENGLISH_PAIR if all(packed_english_locale(home,f) for f in ENGLISH_PAIR) else ()

def retained_native_folder(home,launch_root,side,sha):
    """An explicit next boot always wins. When the one-shot value is
    consumed, resume only a previously proven game-selected split locale
    tied to the original resource fingerprint. Never choose the edition."""
    import json
    from pathlib import Path
    from wolf_memory import ordinary,content_identity
    explicit=native_basic_folder(launch_root,None)
    if explicit is not None:return explicit,'game_config'
    pair=paired_english_folders(home)
    receipt=Path(side)/'wolf-selected-locale-v1.json'
    if pair and ordinary(receipt) and receipt.is_file() and receipt.stat().st_size<=4096:
        try:
            saved=json.loads(receipt.read_text('utf8'));folder=saved.get('folder')
            if folder in pair and saved.get('game')==sha and saved.get('content')==content_identity(home,sha,folder):
                return folder,'retained_selection'
            if folder==DEFAULT_BASIC and saved.get('game')==sha:return DEFAULT_BASIC,'retained_default'
        except (OSError,ValueError,TypeError):pass
    # Versions before this receipt extracted a split pack only on an
    # explicit native selection. Adopt a single exact legacy export;
    # never choose between two ambiguous previously selected editions.
    if pair and not receipt.exists():
        known=[]
        from wolf_archive import archives,sha as file_sha
        for folder in pair:
            export=Path(side)/('wolf-export-v1-'+folder);rec=export/'receipt.json'
            try:
                if not all(ordinary(p) for p in (export,rec)) or not rec.is_file() or rec.stat().st_size>4<<20:continue
                identity=json.loads(rec.read_text('utf8')).get('identity')
                expected={'version':1,'game':sha,'archives':{p.relative_to(home).as_posix():file_sha(p) for p in archives(home,folder)}}
                if identity==expected:known.append(folder)
            except (OSError,ValueError,TypeError):pass
        if len(known)==1:return known[0],'legacy_selected_export'
    return DEFAULT_BASIC,'default'

def check_private_locale(root,folder):
    from pathlib import Path
    from wolf_memory import ordinary
    data=Path(root)/'Data';basic=data/folder
    if not all(ordinary(p) and p.is_dir() for p in (data,basic)):
        raise ValueError("WOLF_BASIC_FALTA")
    if any((data/(folder+ext)).exists() or (data/(folder+ext)).is_symlink() for ext in ('.wolf','.data')):
        raise ValueError("WOLF_BASIC_PAQUETE_AMBIGUO")
    for name in (*NATIVE_CORE,'Game.dat','TileSetData.dat'):
        p=basic/name
        if not ordinary(p) or not p.is_file() or not p.stat().st_size:
            raise ValueError("WOLF_BASIC_INCOMPLETA")

def remember_native_folder(home,root,side,sha,folder,prepared):
    """Selection hint only; never marks rendering verified or changes game configuration."""
    import json,tempfile
    from pathlib import Path
    from wolf_memory import ordinary,content_identity
    if folder not in prepared or folder not in (DEFAULT_BASIC,*paired_english_folders(home)):return False
    if not paired_english_folders(home):return False
    check_private_locale(root,folder)
    path=Path(side)/'wolf-selected-locale-v1.json'
    if path.is_symlink() or path.exists() and not ordinary(path):raise ValueError('WOLF_BASIC_CONFIG')
    data={'game':sha,'folder':folder,'content':content_identity(home,sha,folder)}
    with tempfile.NamedTemporaryFile(dir=side,delete=False) as f:
        tmp=Path(f.name);f.write(json.dumps(data,sort_keys=True).encode())
    try:tmp.replace(path)
    finally:tmp.unlink(missing_ok=True)
    return True

def native_launch_args(root,folder,retained=False,prepared=()):
    """Pin the prepared route. Explicit config beats a retained choice."""
    explicit=native_basic_folder(root,None)
    if folder==DEFAULT_BASIC:
        if explicit not in (None,DEFAULT_BASIC):raise ValueError("WOLF_BASIC_CAMBIO")
        return []
    if explicit!=folder and not (explicit is None and retained and folder in prepared):
        raise ValueError("WOLF_BASIC_CAMBIO")
    check_private_locale(root,folder)
    args=['-basic',folder]
    # Never select an edition-prefixed folder as a fallback for the normal
    # edition. The known normal English pack is only a fallback in this direction.
    if folder==ENGLISH_PAIR[1] and ENGLISH_PAIR[0] in prepared:
        check_private_locale(root,ENGLISH_PAIR[0])
        args+=['-basic2',ENGLISH_PAIR[0]]
    return args


def native_argv_folders(argv):
    """Read only the documented folder switches, never expose other args.
    A requested route is not confirmation of actual resource consumption."""
    import re
    if not argv:return {}
    result={}
    for i,arg in enumerate(argv[1:],1):
        key=arg.casefold()
        if key not in ('-basic','-basic2'):continue
        if key in result or i+1>=len(argv):return {}
        value=argv[i+1]
        if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_-]{0,63}',value) or re.fullmatch(r'(?i)(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])',value):
            return {}
        result[key]=value
    return result


def route_observation(argv,prepared,worker):
    if argv is None:
        worker.update(native_route_state='argv_unavailable',native_route_requested=None,native_route_fallback=None)
        return
    values=native_argv_folders(argv)
    primary=values.get('-basic');fallback=values.get('-basic2')
    available={str(f).casefold() for f in worker.get('native_prepared_locales',())}|{prepared.casefold()}
    if primary:state='prepared_requested' if primary.casefold() in available else 'other_locale_requested'
    elif fallback:state='fallback_requested_unverified'
    else:state='no_explicit_route'
    worker.update(native_route_requested=primary,native_route_fallback=fallback,native_route_state=state,
                  native_route_verified=False)
    if state=='other_locale_requested':worker['presentation_verified']=False


def locale_observation(root,active,worker):
    """NextBoot is consumed at startup, not an actual current-locale read.
    Empty/missing must not imply a native switch back to BasicData."""
    try:next_folder=native_basic_folder(root,None)
    except (OSError,ValueError):
        worker['native_locale_read']='retry'
        return False
    changed=next_folder is not None and next_folder.casefold()!=active.casefold()
    worker.update(native_basic_folder=active,native_locale_next_boot=next_folder,
                  native_locale_changed=changed,native_locale_read='ok',
                  native_locale_restart_required=(changed and next_folder not in worker.get('native_prepared_locales',())) or worker.get('native_route_state')=='other_locale_requested')
    if changed:worker['presentation_verified']=False
    return changed

def event_page_queue(primary,groups,opening,repair,labels,ordered,ui=()):
    """Prioritize complete primary assemblies, then alternatives. Each
    group's first pages advance before a very large event monopolizes OPUS.
    Input and output are translation keys, not resource bytes."""
    from collections import deque
    primary=set(primary)
    result={}
    def add(keys):
        for key in keys:
            if key in primary:result.setdefault(key,None)
    add(opening)
    add(list(ui)[:192])
    add(list(repair)[:128])
    add(list(labels)[:128])
    queues=deque(deque(dict.fromkeys(keys)) for keys in groups if keys)
    while queues:
        q=queues.popleft()
        for _ in range(min(12,len(q))):
            add((q.popleft(),))
        if q:queues.append(q)
    add(ordered)
    result.update((key,None) for key in ordered if key not in result)
    return list(result)

def active_page_queue(primary,active,active_groups,all_groups,opening,secondary,repair,labels,ordered,ui=()):
    # Retain the existing round-robin within each active page. A secondary
    # locale must not consume half the first translation batches.
    active=set(active);primary=set(primary)
    a=event_page_queue(active,active_groups,opening,repair,labels,
                       {k:None for k in ordered if k in active},ui)
    remaining=primary-active
    b=event_page_queue(remaining,all_groups,secondary,repair,labels,
                       {k:None for k in ordered if k in remaining})
    return list(dict.fromkeys((*a,*b,*ordered)))


def retired_dialogue_alternative(key,primary,uses,verified,docs):
    """Retire only a fallback used exclusively by dialogue slots already
    written and structurally verified. Never retire a primary, choice or
    unverified use. A missing/failed write stays eligible."""
    if key in primary or key[0]!='dialogue':return False
    targets=uses.get(key,())
    return bool(targets) and all(role=='dialogue' and path in verified and
        offset in getattr(docs.get(path),'applied_offsets',()) for path,offset,role in targets)

def prioritize_failed_assemblies(pending,failed,repairs,known,rejected,limit=24):
    waiting=set(pending);first={}
    for key in failed:
        for alt in repairs.get(key,()):
            if alt in waiting and not known.get(alt) and alt not in rejected:
                first.setdefault(alt,None)
                if len(first)>=limit:break
        if len(first)>=limit:break
    if not first:return None
    return list(first)+[k for k in pending if k not in first]

def retained_slot_coverage(doc,current):
    # Inspect only indexed display positions; all non-display bytes must
    # match before any retained coverage may be used.
    try:
        previous=doc.reopen(current)
        if not doc.same_structure(previous):return None
        from wolf_text import ESCAPE
        pairs=list(zip(doc.slots,previous.slots))
        if any(ESCAPE.findall(src)!=ESCAPE.findall(dst) for (_,_,_,src),(_,_,_,dst) in pairs):return None
        return {a for (a,_,_,src),(_,_,_,dst) in pairs if src!=dst}
    except (ValueError,OSError,UnicodeError,IndexError):return None

def merge_mixed_coverage(doc,current,proposal,previous):
    """Retain verified prior fields without rolling back new, unrelated pages.
    Only use uncompressed, layout-independent resources and verified scripts.
    Both inputs and the result must preserve original controls and structure.
    """
    from wolf_text import Resource
    from wolf_catalog import ExternalCatalog
    script=isinstance(doc,ExternalCatalog) and doc.kind=='verified_evtext'
    if not script and (not isinstance(doc,Resource) or doc.compressed or doc.slots.layout or doc.slots.menu_groups):return None
    added=doc.applied_offsets-previous
    if not added:return None
    try:
        if retained_slot_coverage(doc,current)!=previous or retained_slot_coverage(doc,proposal)!=doc.applied_offsets:return None
        old,new=doc.reopen(current),doc.reopen(proposal)
        missing=previous-doc.applied_offsets
        if script:
            # Retain an entire old page if a partially rebuilt page lost a
            # line. Do not splice together alternative dialogue layouts.
            keep={a for group in doc.groups() if any(p in missing for p,*_ in group) for a,*_ in group}
        else:keep=missing
        chunks=[];pos=0
        for (a,*_),prior,updated in zip(doc.slots,old.slots,new.slots):
            if a not in keep:continue
            i,j=updated[:2];p,q=prior[:2]
            chunks.extend((new.body[pos:i],old.body[p:q]));pos=j
        chunks.append(new.body[pos:])
        raw=(doc.bom+''.join(chunks).encode(doc.codec,errors=doc.codec_errors)) if script else doc.prefix+b''.join(chunks)
        actual=retained_slot_coverage(doc,raw)
        if not actual or not previous<actual:return None
        return raw,actual
    except (ValueError,IndexError,UnicodeError,OSError):return None
