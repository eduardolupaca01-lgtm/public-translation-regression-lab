"""WOLF-only compatibility preview for existing open localization exports.

Never loads unknown executables or packages, writes source JSON, rewrites
unverified .dat formats, or claims an export row is read by GamePro.
Prepared keys use the same local bank as the native resource writer.
Only Adapter.flush may write a structurally validated private native resource.
"""
import re
import time
import hashlib,json,os,queue,threading
from pathlib import Path

from wolf_inventory import ordinary
from wolf_text import (translation_role, Resource, is_open_database, read_project,
                       bind_open_database)
from wolf_translatorpp import read_dump, parse
from wolf_translation_list import safe_value

REVISION = "export-v1"


def export_location(home, basic_folder="BasicData"):
    """A locale's export must be explicitly scoped to that native folder.
    Root dumps belong to the default locale, never to an alternate one.
    """
    home = Path(home)
    if not ordinary(home) or not home.is_dir():
        return None, "absent"
    if not isinstance(basic_folder, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]{0,63}", basic_folder):
        return None, "invalid_locale"
    if basic_folder.casefold() == "basicdata":
        directories = (home/"dump", home/"DataTL"/"dump")
    else:
        directories = (home/"DataTL"/basic_folder/"dump",
                       home/"Data"/basic_folder/"dump")
    found = []
    for folder in directories:
        # Reject symlink/reparse traversal through any intermediate directory.
        chain = [folder, *[p for p in folder.parents if p != home and p.is_relative_to(home)]]
        if not all(ordinary(p) and p.is_dir() for p in chain):
            continue
        if not folder.resolve().is_relative_to(home.resolve()):
            continue
        if any(ordinary(folder/name) and (folder/name).is_dir() for name in ("db", "mps", "common")):
            found.append(folder)
    if len(found) > 1:
        return None, "ambiguous"
    return (found[0], "detected") if found else (None, "absent")


# A small, synchronous fallback for open databases whose companion project
# uses an unsupported schema format. Never inspect a large export on startup.
MAX_SCHEMA_EXPORT = 8 << 20
DATABASE_NAMES = frozenset(("DataBase.dat", "CDataBase.dat", "SysDatabase.dat"))


def open_native_database(data, project, path, home, ascii_compat=False):
    """Return the normal native Resource, or bind an existing open JSON schema.

    Only the three known database resources may use this route. A valid
    .project always wins. Neither the export nor the original file is written.
    An unreadable native database is never reconstructed from exported text.
    """
    path=Path(path)
    if path.name not in DATABASE_NAMES:
        raise ValueError("DB_VERSION")
    try:
        # Do not classify a differently shaped map/event as a database.
        if len(data)<11 or data[:6]!=b'\0W\0\0OL' or data[7:10]!=b'FM\0':
            raise ValueError("DB_VERSION")
        return Resource(data,project,ascii_compat)
    except (ValueError, IndexError) as original:
        if not is_open_database(data):raise original
        if project is not None:
            # A readable project plus a failed native parse means corrupt or
            # unsupported native data; an export must not mask that failure.
            try:
                read_project(project,"utf8" if data[6]==85 else "cp932")
            except (ValueError, IndexError):
                pass
            else:
                raise original
        folder,state=export_location(home,path.parent.name)
        if state!="detected":raise original
        directory=folder/"db"
        candidate=directory/path.with_suffix(".json").name
        if not ordinary(directory) or not directory.is_dir() or not ordinary(candidate) or not candidate.is_file():
            raise original
        if not candidate.resolve().is_relative_to(folder.resolve()):raise ValueError("DB_EXPORT_RUTA")
        with candidate.open("rb") as stream:
            size=candidate.stat().st_size
            if not 0<size<=MAX_SCHEMA_EXPORT:raise ValueError("DB_EXPORT_TAMANO")
            raw=stream.read(MAX_SCHEMA_EXPORT+1)
        if len(raw)!=size:raise ValueError("DB_EXPORT_CAMBIO")
        return bind_open_database(data,parse(raw),ascii_compat)

# Optional developer-declared CSV input contract. A game must already provide
# an ordinary CSV, a verified UDB input instruction and its exact typed export.
# The editor-proven import layout does not establish execution or presentation.
# No manifest, CSV, map event, or protected database is fabricated here.
class NativeCSVContract:
    native_csv_contract=True
    def __init__(self, digest, table):
        self.digest=digest;self.table=table
    def open(self, raw):
        import hashlib
        from wolf_catalog import NativeDatabaseCSV
        if hashlib.sha256(raw).hexdigest()!=self.digest:
            raise ValueError("CSV_NATIVO_CAMBIO")
        return NativeDatabaseCSV(raw,self.table)


def native_csv_contracts(home, basic_folder, worker, private=None):
    import hashlib
    home=Path(home)
    base=home/"DataTL"
    if basic_folder!="BasicData":
        base=base/basic_folder
    manifest=base/"native-csv-v1.json"
    worker.update(native_csv_state="absent",native_csv_contracts=0,native_csv_resources=0,native_csv_cells=0,native_csv_multiline=0,
                  native_csv_runtime_verified=False)
    if not manifest.exists() and not manifest.is_symlink():
        return []
    def need(ok):
        if not ok:
            raise ValueError("CSV_NATIVO_CONTRATO")
    def read_checked(path, ceiling, root=home):
        chain=[path,*[p for p in path.parents if p!=root and p.is_relative_to(root)]]
        need(ordinary(root) and root.is_dir() and path.is_relative_to(root) and all(ordinary(p) for p in chain) and path.is_file()
             and path.resolve().is_relative_to(root.resolve()) and 0<path.stat().st_size<=ceiling)
        with path.open("rb") as stream:
            raw=stream.read(ceiling+1)
        need(0<len(raw)<=ceiling)
        return raw
    try:
        data=parse(read_checked(manifest,64<<10))
        need(isinstance(data,dict) and data.get("schema")=="ia-wolf-native-csv-v1" and isinstance(data.get("entries"),list) and 0<len(data["entries"])<=16)
        export,status=export_location(home,basic_folder)
        need(status=="detected")
        seen=set();loaders={};tables={};out=[];total=0
        for item in data["entries"]:
            need(isinstance(item,dict) and item.get("mode")=="input" and item.get("database") in ("DataBase.json","CDataBase.json","SysDatabase.json"))
            path=item.get("csv");loader=item.get("loader")
            need(isinstance(path,str) and re.fullmatch(r"Data/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.csv",path)
                 and path.casefold() not in seen and isinstance(loader,str)
                 and (loader==f"Data/{basic_folder}/CommonEvent.dat" or re.fullmatch(r"Data/MapData/[A-Za-z0-9_-]+\.mps",loader)))
            need(all(isinstance(item.get(key),str) and re.fullmatch(r"[0-9a-f]{64}",item[key]) for key in ("csv_sha256","loader_sha256")))
            seen.add(path.casefold())
            cp=home/path
            raw=read_checked(cp,8<<20);total+=len(raw);need(total<=32<<20)
            need(hashlib.sha256(raw).hexdigest()==item["csv_sha256"])
            if loader not in loaders:
                blob=read_checked(home/loader,32<<20)
                total+=len(blob);need(total<=32<<20)
                actual=hashlib.sha256(blob).hexdigest()
                doc=Resource(blob)
                if private is not None:
                    root=Path(private)
                    current=read_checked(root/loader,32<<20,root=root)
                    if current!=blob:
                        need(doc.same_structure(doc.reopen(current)))
                need(not doc.slots.csv_input_limited)
                loaders[loader]=(actual,doc.slots.csv_input_refs)
            actual,refs=loaders[loader]
            # Require editor-proven numeric UDB import, not a manifest claim
            # or an output-only CSV reference. No command is changed.
            need(actual==item["loader_sha256"] and path.casefold() in refs)
            name=item["database"]
            if name not in tables:
                raw_export=read_checked(export/"db"/name,8<<20)
                total+=len(raw_export);need(total<=32<<20)
                parsed=parse(raw_export)
                need(isinstance(parsed,dict) and isinstance(parsed.get("types"),list))
                tables[name]=parsed["types"]
            table_id=item.get("table")
            need(type(table_id)is int and 0<=table_id<len(tables[name]))
            table=tables[name][table_id]
            need(name=="DataBase.json" and isinstance(table,dict)
                 and isinstance(table.get("data"),list)
                 and refs[path.casefold()]=={(table_id,0,len(table["data"]))})
            contract=NativeCSVContract(item["csv_sha256"],table)
            # Reject the entire contract set before modifying any copy if one
            # table does not have exact source/field/row/value evidence.
            contract.open(raw)
            out.append((cp,contract))
        worker.update(native_csv_state="declared_resource_verified",native_csv_contracts=len(out))
        return out
    except (OSError,ValueError,IndexError,TypeError,RecursionError,UnicodeError):
        worker["native_csv_state"]="unverified_contract"
        return []


class ExportPrefetch:
    def __init__(self, home, worker, basic_folder="BasicData"):
        self.worker = worker
        self.folder, state = export_location(home,basic_folder)
        self.keys = set()
        self.next_report = 0
        self.worker.update(export_revision=REVISION, export_state=state,
                           export_native_verified=False)
        self.worker["export_pending_scan"] = bool(self.folder)

    def load(self, bank, docs, pending, cancelled=lambda: False):
        if not self.folder or self.worker.get("export_state") != "detected":
            return
        self.worker.update(export_state="scanning", export_pending_scan=False)
        try:
            index = read_dump(self.folder, cancelled=cancelled)
            if cancelled():
                self.worker["export_state"] = "cancelled"
                return
            # A source/role match is a hint, not a resource locator or a
            # confirmation that the current scene displays this string.
            native = {(translation_role(role, text), text)
                      for doc in docs.values() for _, _, role, text in doc.slots
                      if role != "hud"}
            entries = []
            for role, text in index.pairs():
                if not safe_value(text):
                    continue
                tr_role = translation_role(role, text)
                entries.append((tr_role, text))
            seen = set(pending)
            for item in entries:
                if cancelled():
                    self.worker["export_state"] = "cancelled"
                    return
                for key in bank.segments(*item):
                    self.keys.add(key)
                    if key not in seen and key not in bank.rejected and not bank.prior(*key):
                        pending.append(key)
                        seen.add(key)
            matched = sum(item in native for item in entries)
            self.worker.update(
                export_state="memory_preparation",
                export_files=len(index.files),
                export_display_fields=index.stats["campos_mostrables"],
                export_source_candidates=len(entries),
                export_source_matches=matched,
                export_source_without_match=len(entries)-matched,
                export_probable_unclassified=index.inspect()["prosa_sin_confirmar"],
                export_ambiguous=index.stats["pares_ambiguos"],
                export_db_unaligned=index.stats["filas_bd_desalineadas"],
                export_keys=len(self.keys),
                export_native_verified=False,
            )
            if self.keys:
                self.report(bank, force=True)
            else:
                self.worker.update(export_state="no_eligible_keys",export_memory_keys=0,export_pending_keys=0,export_rejected_keys=0)
        except (OSError, ValueError, RecursionError, UnicodeError) as exc:
            code = str(exc)
            self.worker.update(export_state="cancelled" if cancelled() else "unavailable",
                               export_error=code if re.fullmatch(r"TPLUS_[A-Z_]+", code) else type(exc).__name__)

    def report(self, bank, force=False):
        if self.worker.get("export_state") not in ("memory_preparation", "memory_ready", "memory_incomplete"):
            return
        now = time.monotonic()
        if not force and now < self.next_report:
            return
        self.next_report = now+4
        resolved = sum(bool(bank.known.get(key)) for key in self.keys)
        rejected = sum(key in bank.rejected and not bank.known.get(key) for key in self.keys)
        waiting = max(0, len(self.keys)-resolved-rejected)
        state = "memory_preparation" if waiting else "memory_incomplete" if rejected else "memory_ready"
        self.worker.update(export_state=state, export_memory_keys=resolved,
                           export_rejected_keys=rejected, export_pending_keys=waiting,
                           export_native_verified=False)


# Loaded only when the WOLF profile is selected. No behavior change in the
# common Adapter for JavaScript/RPG Bakin.
from adaptadores import Adapter


def evtext_queue(pending, slot_targets, docs, native_priority=(), focus=None, interaction_priority=(), primary_keys=None):
    """Complete scripts in order instead of distributing first lines.
    Only already indexed, still queued keys may be reordered. A manual focus
    is a known target, not a path supplied to the file writer.
    """
    from wolf_catalog import ExternalCatalog
    waiting=set(pending)
    targets={p for p,d in docs.items() if isinstance(d,ExternalCatalog) and d.kind in ('evtext','legacy_evtext','verified_evtext')}
    by_file={p:[] for p in targets}
    for key,paths in slot_targets.items():
        if key in waiting:
            for p in paths:
                if p in by_file:by_file[p].append(key)
    evkeys={k for keys in by_file.values() for k in keys}
    if not evkeys:return list(pending),by_file
    # The original opening-file heuristic is retained. For the rest prefer
    # nearly completed files, then stable path order. Missing keys keep their
    # source-slot insertion order, including all lines of the same page.
    ranked=sorted((p for p in targets if by_file[p]),key=lambda p:(
        0 if p==focus else 1 if getattr(docs[p],'opening_priority',()) else 2,
        len(by_file[p])/max(1,len(docs[p].slots)),p.as_posix().casefold()))
    legacy=any(docs[p].kind in ('legacy_evtext','verified_evtext') for p in targets)
    heads=[] if focus in targets else [k for k in native_priority if k in waiting and k not in evkeys][:24]
    if legacy and focus not in targets:
        heads.extend(k for k in list(pending)[:256] if k[0]=='choice' and k not in evkeys)
    interactive=[k for k in interaction_priority if k in waiting] if focus not in targets else []
    if any(docs[p].kind=='verified_evtext' for p in targets):
        # Keep viable primary assemblies ahead of fallback segmentations,
        # even when native pages and external scripts coexist. An explicit
        # or observed active file may lead, but does not starve native UI.
        primary=waiting if primary_keys is None else waiting.intersection(primary_keys)
        native=[k for k in pending if k not in evkeys and k in primary]
        native_priority=[k for k in native_priority if k in primary and k not in evkeys]
        interactive=[k for k in interaction_priority if k in primary and k not in evkeys]
        native_head=list(dict.fromkeys((*interactive[:192],*native_priority[:96],*(k for k in native[:128] if k[0]=='choice'))))
        native_head_set=set(native_head)
        remaining=iter(k for k in native if k not in native_head_set)
        from itertools import islice
        ordered=[k for k in by_file.get(focus,()) if k in primary]
        ordered.extend(native_head)
        for p in ranked:
            if p==focus:continue
            ordered.extend(k for k in by_file[p] if k in primary)
            ordered.extend(islice(remaining,48))
        ordered.extend(remaining)
        ordered.extend(k for k in pending if k in primary)
        # Every key is retained, including repair alternatives; none is
        # considered resolved simply because it was moved to the tail.
        ordered.extend(pending)
        return list(dict.fromkeys(ordered)),by_file
    ordered=list(dict.fromkeys((*interactive,*heads,*(k for p in ranked for k in by_file[p]),*pending)))
    return ordered,by_file

def evtext_focus(side,docs):
    """One optional filename, never an arbitrary path; invalid input is inert."""
    from wolf_catalog import ExternalCatalog
    path=Path(side)/'wolf-focus.txt'
    try:
        if not ordinary(path) or not path.is_file() or path.stat().st_size>256:return None
        name=path.read_text('utf-8-sig').strip()
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}\.txt',name,re.I):return None
        matches=[p for p,d in docs.items() if isinstance(d,ExternalCatalog) and d.kind in ('evtext','legacy_evtext','verified_evtext') and p.name.casefold()==name.casefold()]
        return matches[0] if len(matches)==1 else None
    except (OSError,UnicodeError):return None


# Reproduction focus for an exact audited loose-resource edition. This
# contains hashes and a filename only, never text, assets or game logic.
# A different executable, data identity or source script cannot match.
EVTEXT_REPRO_FOCUS={
    ('bc849d6cbd4455938baadebca848f86397533314039ece42e3c89b738ad6748f',
     '583b0f5833ad04c47dc5b0cae7d9c3d8c4e99f187cdcd49fc0e72d6d6c095558'):
    ('hev_23_01h.txt','e3e8bb3397faf5330179423eb7a75202b430960593b91b3a6d1a4b95e9e77fae')
}

def evtext_target(docs,name):
    from wolf_catalog import ExternalCatalog
    if not isinstance(name,str) or not 1<=len(name)<=180 or '/' in name or '\\' in name or Path(name).suffix.casefold()!='.txt':return None
    matches=[p for p,d in docs.items() if isinstance(d,ExternalCatalog) and d.kind in ('evtext','legacy_evtext','verified_evtext') and p.name.casefold()==name.casefold()]
    return matches[0] if len(matches)==1 else None

def evtext_read_hint(side,docs,sha,identity):
    path=Path(side)/'wolf-evtext-active-v1.json'
    try:
        if not ordinary(path) or not path.is_file() or path.stat().st_size>1024:return None
        val=json.loads(path.read_bytes())
        if val.get('schema')!='ia-wolf-evtext-active-v1' or val.get('game')!=sha or val.get('content')!=identity:return None
        target=evtext_target(docs,val.get('name'))
        if target is None or hashlib.sha256(docs[target].source).hexdigest()!=val.get('source'):return None
        return target
    except (OSError,UnicodeError,ValueError,AttributeError,TypeError):return None

def choose_evtext_focus(side,docs,sha,identity,slot_targets,pending):
    manual=evtext_focus(side,docs)
    if manual is not None:return manual,'manual'
    wanted=EVTEXT_REPRO_FOCUS.get((sha,identity))
    if wanted:
        target=evtext_target(docs,wanted[0])
        if target is not None and hashlib.sha256(docs[target].source).hexdigest()==wanted[1]:
            # Do not stick to a resource whose entire indexed queue is done.
            if any(target in slot_targets.get(k,()) for k in pending):return target,'verified_profile'
    hint=evtext_read_hint(side,docs,sha,identity)
    if hint is not None and any(hint in slot_targets.get(k,()) for k in pending):return hint,'observed_previous'
    return None,'automatic_order'

def evtext_move_to_front(pending,focus_keys,known,rejected,primary=None):
    waiting=set(pending)
    first=list(dict.fromkeys(k for k in focus_keys if k in waiting and not known.get(k) and k not in rejected))
    if primary is not None:
        preferred=[k for k in first if k in primary]
        if preferred:first=preferred
    selected=set(first)
    return first+[k for k in pending if k not in selected]

def observed_target(by_file,name,root=None):
    if not isinstance(name,str) or not 1<=len(name)<=512 or chr(92) in name:return None
    if Path(name).suffix.casefold() not in ('.txt','.mps'):return None
    if '/' in name:
        # Exact open-handle identity only; never resolve or open a supplied
        # path. Select from the already indexed private targets.
        if root is None or any(part in ('','.','..') for part in name.split('/')):return None
        matches=[p for p in by_file if p.is_relative_to(root) and p.relative_to(root).as_posix().casefold()==name.casefold()]
    else:matches=[p for p in by_file if p.name.casefold()==name.casefold()]
    return matches[0] if len(matches)==1 else None

def legacy_map_targets(profile,copy,docs):
    if profile.get('family')!='wolf_2x' or profile.get('architecture')!='x86':return set()
    return {p for p,d in docs.items() if p.parent==copy/'Data'/'MapData' and p.suffix.casefold()=='.mps'
            and isinstance(d,Resource) and d.counts.get('maps')==1 and d.slots}

def evtext_accept_observation(last,method,name):
    # An exact open handle is stronger than a resident path. Require two
    # consecutive unique residency samples; an ambiguity resets the streak.
    if not name or method not in ('open_file','resident_path','resident_basename'):return (None,0),None
    count=last[1]+1 if last[0]==name else 1
    # A standalone filename can be a database entry rather than the active
    # read. Require a longer streak and never elevate it to a handle proof.
    required=1 if method=='open_file' else 3 if method=='resident_basename' else 2
    return (name,count),name if count>=required else None


class WolfExportAdapter(Adapter):
    def __init__(self, s, game, side, sha, exchange):
        if s.slug != "WOLF":
            raise ValueError("WOLF_EXPORT_PROFILE")
        super().__init__(s, game, side, sha, exchange)
        self.open_export = ExportPrefetch(self.home, self.worker)
        self.native_startup = None
        self.native_warm_launch = False
        self.evtext_by_file={}
        self.evtext_focus_target=None
        self.evtext_report_next=0.0
        self.evtext_focus_source="automatic_order"
        self.evtext_observer=None
        self.evtext_observer_queue=queue.Queue(maxsize=1)
        self.evtext_observation_count=0
        self.wolf_active_target=None
        self.wolf_live_by_file={}
        from wolf_runtime import executable_profile
        self.wolf_exe_profile=executable_profile(self.game)
        self.worker['native_executable_profile']=dict(self.wolf_exe_profile)
        self.worker['native_presentation_state']='legacy_lab_verified_runtime_not_enabled' if self.wolf_exe_profile.get('family')=='wolf_2x' else 'not_validated'
        if self.wolf_exe_profile.get('family')=='wolf_2x':
            self.worker.update(native_legacy_lab_profile='2.2961.2022.808/x86',
                               native_legacy_lab_modes=['map_picture','local_picture','local_dialogue'],
                               native_legacy_live_bridge_enabled=False)
        self.evtext_observer_stats={}
        self.wolf_probe_cursor={}

    def prepare(self):
        try:super().prepare()
        except (OSError,ValueError,RuntimeError):
            # A failed preparation must still leave a metadata-only inventory.
            self._failure_report()
            raise
        if self.worker.get('state') in ('error','unsupported'):self._failure_report()
        folder=getattr(self,"wolf_basic_folder","BasicData")
        if folder!="BasicData":
            self.open_export=ExportPrefetch(self.home,self.worker,folder)
        if self.worker.get("state") not in ("error","unsupported") and self.procgame!=self.game:
            from wolf_native_startup import NativeStartup
            self.native_startup=NativeStartup(self,self.open_export.folder)

    def _failure_report(self):
        try:
            from wolf_diagnostics import write_fallos
            write_fallos(self)
        except (OSError,ValueError,TypeError,KeyError,AttributeError):pass

    def prepare_fast(self,deadline):
        from wolf_fast_start import restore_ready
        restore_ready(self,deadline)
        if self.wolf_basic_folder!='BasicData':
            self.open_export=ExportPrefetch(self.home,self.worker,self.wolf_basic_folder)
        # The explicitly bound native CSV experiment has its own recovery
        # rules and never uses the ordinary fast-ready receipt.
        from wolf_native_startup import NativeStartup
        self.native_startup=NativeStartup(self,self.open_export.folder)
        if self.native_startup.profile:raise ValueError('WOLF_LISTO_PERFIL')
        return True

    def prepare_all_indexed(self):
        '''Explicit pre-game pass on the same validated private copy.
        Reuse the normal parser, OPUS, per-batch commits and read-back.
        The session lock is held. No game process or observer is running.
        '''
        from wolf_archive import legacy_aliases,legacy_script_aliases
        from wolf_fast_start import save_ready
        if (self.wolf_running or not getattr(self,'fast_launch',False)
                or self.procgame!=self.copy/self.game.name or self.copy==self.home
                or getattr(self.native_startup,'profile',None)):
            raise ValueError('WOLF_PREPARACION_COPIA')
        self.wolf_offline=True
        w=self.worker
        w.update(offline_phase='indexing',offline_requested=True,offline_initial=0)
        self.s.persist(True)
        try:
            self.work(warm=True)
        finally:
            self.wolf_offline=False
        if w.get('state') in ('error','unsupported'):
            w['offline_phase']='error'
            return
        self.wolf_alias_sources=legacy_aliases(self.wolf_source,self.copy,self.side,w,basic_folder=self.wolf_basic_folder)
        self.wolf_script_alias_sources=legacy_script_aliases(self.home,self.copy,self.side,w,self.wolf_basic_folder)
        if w.get('indirect_display_contract')=='mixed-v35':
            w['mixed_prepared_v35']=not self.pending and not self.s.done.is_set()
        if self.dirty or not save_ready(self):
            raise ValueError('WOLF_PREPARACION_ESCRITURA')
        w.update(offline_remaining=len(self.pending),offline_rejected=w.get('rejected_keys',0),
                 offline_translated=self.s.opus.get('translated',0),offline_cached=self.s.opus.get('cached',0),
                 offline_rejection_causes=dict(w.get('rejection_causes',{})),
                 offline_applied=self.live['resource_replacements'],
                 offline_phase='paused' if self.pending else 'processed',
                 state='launch_ready')
        self.s.persist(True)

    def work(self,warm=False,startup=False):
        # The background bank re-indexes prepared rows as cache hits and
        # retries rejects. Keep that pass separate from pre-game counters.
        if not warm and self.worker.get('offline_phase') in ('paused','processed'):
            self.s.opus.update(ready=False,state='standby',cached=0,translated=0,rejected=0,dictionary=0)
        self.native_warm_launch=bool(warm and startup)
        policy=self.wolf_policy
        try:super().work(warm,startup)
        finally:self.wolf_policy=policy
        if self.native_warm_launch and self.native_startup and self.worker.get("state") not in ("error","unsupported") and not self.s.done.is_set():
            try:self.native_startup.install()
            except (OSError,ValueError,UnicodeError,TypeError,IndexError) as exc:
                self.worker.update(native_startup_state="blocked",native_startup_error=str(exc) if re.fullmatch(r"[A-Z_Ñ]+",str(exc)) else type(exc).__name__)
            self.s.persist(True)

    def flush(self,limit=None,after_exit=False):
        native=self.native_startup
        if native and native.active:
            if self.wolf_running and not after_exit:
                deferred=set(self.dirty)&native.active
                self.wolf_deferred.update(deferred);self.dirty.difference_update(deferred)
            elif after_exit:
                try:native.finish()
                except (OSError,ValueError,UnicodeError,TypeError) as exc:
                    self.worker.update(native_startup_state="restore_pending",native_startup_error=type(exc).__name__)
                    self.dirty.difference_update(native.active)
        super().flush(limit,after_exit)

    def start_mixed_observer(self):
        # Observe during segmentation. The observer only queues hints, and
        # the main thread resolves them against indexed targets afterwards.
        if evtext_focus(self.side,self.docs):return
        self.wolf_live_by_file={p:[] for p,d in self.docs.items() if getattr(d,'kind',None)=='verified_evtext'}
        maps=legacy_map_targets(self.wolf_exe_profile,self.copy,self.docs)
        self.wolf_live_by_file.update({p:[] for p in maps})
        self.worker['legacy_live_map_queue']=bool(maps)
        self.start_evtext_observer()

    def index(self):
        self.evtext_by_file={}
        self.evtext_focus_target=None
        self.wolf_active_target=None
        self.wolf_live_by_file={}
        self.evtext_report_next=0.0
        super().index()
        if not self.s.done.is_set():
            self.evtext_focus_target,self.evtext_focus_source=choose_evtext_focus(self.side,self.docs,self.sha,self.wolf_content_id,self.slots,self.pending)
            verified=self.worker.get('verified_mixed_page_queue')
            order,self.evtext_by_file=evtext_queue(self.pending,self.slots,self.docs,self.wolf_start_priority,self.evtext_focus_target,getattr(self,'wolf_interaction_keys',()),self.wolf_page_primary if verified else None)
            self.wolf_live_by_file=dict(self.evtext_by_file)
            legacy_maps=legacy_map_targets(self.wolf_exe_profile,self.copy,self.docs)
            self.worker['legacy_live_map_queue']=bool(legacy_maps)
            self.worker['legacy_live_map_targets']=len(legacy_maps)
            if verified or legacy_maps:
                waiting=set(self.pending)
                map_targets={p for p in self.docs if p.suffix.casefold()=='.mps' and p.parent==self.copy/'Data'/'MapData'} if verified else legacy_maps
                self.wolf_live_by_file.update({p:[] for p in map_targets})
                for key,targets in self.slots.items():
                    if key in waiting:
                        for p in targets:
                            if p in map_targets:self.wolf_live_by_file[p].append(key)
            if any(self.evtext_by_file.values()):
                if (self.worker.get('indirect_display_contract')=='mixed-v35'
                        and getattr(self,'wolf_offline',False) and self.evtext_focus_source!='manual'):
                    # A player can interrupt preparation. Prioritize immutable
                    # UI and NPC pages before streaming the rest of the game.
                    urgent=set(self.wolf_interaction_keys)
                    order.sort(key=lambda k:k not in urgent)
                self.pending.clear();self.pending.extend(order)
                # Use the existing bounded CPU batch path for large verified
                # TXT queues. No extra threads, relaxed checks or new slots.
                if (self.wolf_running or getattr(self,'wolf_offline',False) or self.worker.get('verified_evtext_reader')) and len(self.pending)>=256:
                    self.bank.bulk_profile=True
                    self.worker['evtext_batch_size']=16
                # Only the WOLF Evtext startup changes. Warm installs and
                # other WOLF catalog types retain the original policy.
                if self.native_warm_launch and self.wolf_policy=='auto':self.wolf_policy='evtext'
            self.evtext_report()
        if self.native_warm_launch and self.native_startup and not self.s.done.is_set():
            self.native_startup.prepare_plan(self.bank)
        # Large JSON is intentionally not parsed during startup/installation.
        # The native reader retains priority; the new queue appends after it.
        if self.wolf_running and not self.s.done.is_set():
            if self.native_startup:self.native_startup.prioritize(self.bank,self.pending,self.s.done.is_set)
            self.open_export.load(self.bank, self.docs, self.pending,
                                  cancelled=self.s.done.is_set)
            self.s.persist(True)
            self.start_evtext_observer()

    def start_evtext_observer(self):
        if os.name!='nt' or not self.wolf_live_by_file or self.evtext_focus_source=='manual' or self.evtext_observer is not None:return
        if not getattr(self.s,'session',{}).get('pid',0) or self.procgame==self.game:return
        targets=tuple(self.wolf_live_by_file);verified=bool(self.worker.get('verified_mixed_page_queue') or self.worker.get('legacy_live_map_queue'))
        profile=getattr(self,'wolf_exe_profile',{})
        def watch():
            from wolf_runtime import scene_observation
            last=(None,0);next_resident=0.0;cursor={};previous_pid=None
            while not self.s.done.is_set():
                try:
                    # lectura may replace session.pid after a native restart.
                    # Don't keep inspecting the terminated launcher forever.
                    pid=getattr(self.s,'session',{}).get('pid',0)
                    if pid!=previous_pid:
                        last=(None,0);cursor.clear();next_resident=0.0
                        if previous_pid is not None:self.worker['evtext_pid_changes']=self.worker.get('evtext_pid_changes',0)+1
                        previous_pid=pid
                    if not pid:
                        if self.s.done.wait(.65):break
                        continue
                    now=time.monotonic();resident=not verified or now>=next_resident
                    if resident:next_resident=now+3.0
                    method,name=scene_observation(pid,self.procgame,targets,resident=resident,cursor=cursor,profile=profile)
                    self.evtext_observer_stats[method]=self.evtext_observer_stats.get(method,0)+1
                    self.worker['evtext_sample_counts']=dict(self.evtext_observer_stats)
                    if method=='handles_only' and not name:
                        if self.s.done.wait(.65):break
                        continue
                    last,accepted=evtext_accept_observation(last,method,name)
                    if accepted is not None:
                        try:self.evtext_observer_queue.get_nowait()
                        except queue.Empty:pass
                        try:self.evtext_observer_queue.put_nowait((method,accepted))
                        except queue.Full:pass
                    elif self.evtext_observer_queue.empty():
                        try:self.evtext_observer_queue.put_nowait((method,None))
                        except queue.Full:pass
                except (OSError,ValueError,RuntimeError,AttributeError,ImportError) as exc:
                    self.worker['evtext_observer_error']=type(exc).__name__
                    if self.s.done.wait(1.0):break
                    continue
                if self.s.done.wait(.65 if verified else 3.0):break
        self.evtext_observer=threading.Thread(target=watch,daemon=True,name='wolf-evtext-observe')
        self.evtext_observer.start()
        self.worker['evtext_observer_state']='sampling'

    def poll_evtext_observer(self):
        try:method,name=self.evtext_observer_queue.get_nowait()
        except queue.Empty:return
        self.worker['evtext_observer_state']=method
        if name is None or self.evtext_focus_source=='manual':return
        target=observed_target(self.wolf_live_by_file,name,self.copy if method=='open_file' else None)
        if target is None:return
        # A weak filename must not displace a confirmed handle/path. It may
        # seed the queue only when no stronger observation has been accepted.
        if method=='resident_basename' and self.evtext_focus_source in ('open_file','resident_path'):return
        # Persist only the verified filename and resource identity. Never
        # export process memory or infer that a resident path was rendered.
        if self.evtext_focus_source=='verified_profile' and method!='open_file' and target!=self.evtext_focus_target:
            if any(not self.bank.known.get(k) and k not in self.bank.rejected for k in self.evtext_by_file.get(self.evtext_focus_target,())):return
        self.evtext_observation_count+=1
        if (target!=self.wolf_active_target or self.evtext_focus_source not in ('open_file','resident_path','resident_basename') or
                self.evtext_focus_source=='resident_basename' and method in ('open_file','resident_path') or
                self.evtext_focus_source=='resident_path' and method=='open_file'):
            self.wolf_active_target=target;self.evtext_focus_source=method
            if target in self.evtext_by_file:self.evtext_focus_target=target
            priority=self.wolf_live_by_file[target]
            order=evtext_move_to_front(self.pending,priority,self.bank.known,self.bank.rejected,
                                      self.wolf_page_primary if self.worker.get('verified_mixed_page_queue') else None)
            self.pending.clear();self.pending.extend(order)
            self.worker.update(active_resource_kind='map' if target.suffix.casefold()=='.mps' else 'script',
                               active_observation=method,active_resource_pending=sum(not self.bank.known.get(k) and k not in self.bank.rejected for k in priority))
            if target in self.evtext_by_file and method!='resident_basename' and evtext_target(self.docs,target.name)==target:
                try:
                    from adaptadores import atom
                    path=self.side/'wolf-evtext-active-v1.json'
                    if ordinary(self.side) and (not path.exists() and not path.is_symlink() or ordinary(path) and path.is_file()):
                        atom(path,json.dumps(dict(schema='ia-wolf-evtext-active-v1',game=self.sha,content=self.wolf_content_id,
                             name=target.name,source=hashlib.sha256(self.docs[target].source).hexdigest()),separators=(',',':')).encode('utf8'))
                except OSError:pass
            self.evtext_report(force=True)

    def evtext_report(self,force=False):
        if not self.evtext_by_file:
            target=self.wolf_active_target
            if target in self.wolf_live_by_file and self.bank:
                now=time.monotonic()
                if force or now>=self.evtext_report_next:
                    self.evtext_report_next=now+2
                    self.worker.update(active_resource_pending=sum(k not in self.bank.rejected and not self.bank.known.get(k) for k in self.wolf_live_by_file[target]),
                                       active_resource_applied=self.ready.get(target,(0,0))[0])
            return
        now=time.monotonic()
        if not force and now<self.evtext_report_next:return
        self.evtext_report_next=now+2
        keys={k for ks in self.evtext_by_file.values() for k in ks}
        missing={k for k in keys if not self.bank.known.get(k)}
        pending=missing-self.bank.rejected
        focus=self.evtext_focus_target
        self.worker.update(evtext_schedule='file-page-v2',evtext_files=len(self.evtext_by_file),
            evtext_applied=sum(self.ready.get(p,(0,0))[0] for p in self.evtext_by_file),
            evtext_pending_keys=len(pending),evtext_rejected_keys=len(missing&self.bank.rejected),
            evtext_pending_files=sum(bool(pending.intersection(ks)) for ks in self.evtext_by_file.values()),
            evtext_actor_adjustments=sum(getattr(self.docs[p],'actor_collision_adjusted',0) for p in self.evtext_by_file),
            evtext_structural_pages_skipped=sum(self.wolf_doc_misses.get(p,{}).get('structure_page',0) for p in self.evtext_by_file),
            evtext_focus_active=focus in self.evtext_by_file,
            evtext_focus_source=self.evtext_focus_source,evtext_observations=self.evtext_observation_count,
            evtext_focus_pending=sum(k in pending for k in self.evtext_by_file.get(focus,())),
            evtext_focus_applied=self.ready.get(focus,(0,0))[0])
        active=self.wolf_active_target
        if active in self.wolf_live_by_file:
            self.worker.update(active_resource_pending=sum(not self.bank.known.get(k) and k not in self.bank.rejected for k in self.wolf_live_by_file[active]),
                               active_resource_applied=self.ready.get(active,(0,0))[0])
    def coverage(self, force=False):
        # Only counts, never original scripts, paths or translated dialogue.
        if self.bank and (force or time.monotonic()>=getattr(self,'wolf_native_summary_next',0)):
            self.wolf_native_summary_next=time.monotonic()+2
            native=[d for d in self.docs.values() if hasattr(d,'bare_e_fields')]
            self.worker.update(wolf_control_revision='bare-e-v1',
                bare_e_visible_fields=sum(d.bare_e_fields for d in native),
                bound_menu_groups=sum(len(d.slots.menu_groups) for d in native),
                bound_menu_groups_applied=sum(getattr(d,'menu_groups_applied',0) for d in native),
                bound_menu_groups_pending=sum(getattr(d,'menu_groups_pending',len(d.slots.menu_groups)) for d in native))
        super().coverage(force)
        if self.bank:
            if self.wolf_running:self.poll_evtext_observer()
            self.evtext_report(force=force)
            self.open_export.report(self.bank, force=force)

