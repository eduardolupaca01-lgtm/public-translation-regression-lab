"""WOLF-only compatibility preview for existing open localization exports.

Never loads unknown executables or packages, writes source JSON, rewrites
unverified .dat formats, or claims an export row is read by GamePro.
Prepared keys use the same local bank as the native resource writer.
Only Adapter.flush may write a structurally validated private native resource.
"""
import re
import time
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


class WolfExportAdapter(Adapter):
    def __init__(self, s, game, side, sha, exchange):
        if s.slug != "WOLF":
            raise ValueError("WOLF_EXPORT_PROFILE")
        super().__init__(s, game, side, sha, exchange)
        self.open_export = ExportPrefetch(self.home, self.worker)

    def prepare(self):
        super().prepare()
        folder=getattr(self,"wolf_basic_folder","BasicData")
        if folder!="BasicData":
            self.open_export=ExportPrefetch(self.home,self.worker,folder)

    def index(self):
        super().index()
        # Large JSON is intentionally not parsed during startup/installation.
        # The native reader retains priority; the new queue appends after it.
        if self.wolf_running and not self.s.done.is_set():
            self.open_export.load(self.bank, self.docs, self.pending,
                                  cancelled=self.s.done.is_set)
            self.s.persist(True)

    def coverage(self, force=False):
        super().coverage(force)
        if self.bank:
            self.open_export.report(self.bank, force=force)
