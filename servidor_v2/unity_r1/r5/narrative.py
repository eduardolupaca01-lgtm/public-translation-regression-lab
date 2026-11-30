"""R6 read-only inventory of authorized localization exports.
No compiled-script execution, arbitrary binary extraction, or original-file writes.
"""
import csv, dataclasses, json, re
from pathlib import Path

@dataclasses.dataclass(frozen=True)
class Entry:
    adapter:str
    context:str
    key:str
    language:str
    text:str
    existing_spanish:str=""

def _open(path):
    path=Path(path)
    if path.is_symlink() or getattr(path,"is_junction",lambda:False)() or not path.is_file():
        raise ValueError("not-regular-file")
    return path.open("r",encoding="utf-8-sig",newline="")

def _reader(stream,required):
    reader=csv.DictReader(stream,strict=True)
    fields=reader.fieldnames
    if not fields or len(fields)!=len(set(fields)) or any(not x for x in fields) or not set(required).issubset(fields):
        raise ValueError("catalog-columns")
    return reader

def _rows(reader):
    for row in reader:
        if None in row or any(value is None for value in row.values()):raise ValueError("catalog-row")
        yield row

def localization_csv(path,collection,lang,source_column,spanish_column=None):
    if not collection or lang not in ("en","ja") or not source_column or source_column in ("Key","Id","Shared Comments") or spanish_column in ("Key","Id",source_column):
        raise ValueError("profile")
    with _open(path) as stream:
        reader=_reader(stream,[source_column]+([spanish_column] if spanish_column else []))
        if not ("Key" in reader.fieldnames or "Id" in reader.fieldnames):raise ValueError("missing-id")
        seen_keys=set();seen_ids=set()
        for row in _rows(reader):
            key=row.get("Key","");id=row.get("Id","")
            if id and (not re.fullmatch(r"[0-9]+",id) or id=="0"):raise ValueError("invalid-id")
            if not key and not id:raise ValueError("missing-id")
            if key and key in seen_keys or id and id in seen_ids:raise ValueError("duplicate-entry")
            if key:seen_keys.add(key)
            if id:seen_ids.add(id)
            if row[source_column].strip():
                # Numeric ID remains stable even if the key's human name changes.
                identity="id:"+id if id else "key:"+key
                yield Entry("unity-localization",collection,identity,lang,row[source_column],row.get(spanish_column,"") if spanish_column else "")

def yarn_csv(path,story,lang):
    if not story or lang not in ("en","ja"):raise ValueError("profile")
    seen=set()
    with _open(path) as stream:
        reader=_reader(stream,["id","text"])
        for row in _rows(reader):
            id=row["id"]
            if not re.fullmatch(r"line:[A-Za-z0-9_.-]+",id) or id in seen:raise ValueError("yarn-id")
            seen.add(id)
            if row.get("language") and row["language"]!=lang:raise ValueError("language-conflict")
            if row["text"].strip():
                context=story+"/"+row.get("node","")
                yield Entry("yarn-spinner",context,id,lang,row["text"])

def authored_export(path,adapter,lang):
    """Opt-in export of already resolved Ink/Naninovel/Timeline/custom presentation text.
    Not a reader for their compiled script formats.
    """
    if adapter not in ("ink","naninovel","timeline","custom") or lang not in ("en","ja"):raise ValueError("profile")
    if Path(path).stat().st_size>32*1024*1024:raise ValueError("oversize")
    def unique(pairs):
        out={}
        for key,value in pairs:
            if key in out:raise ValueError("duplicate-json-key")
            out[key]=value
        return out
    with _open(path) as stream:data=json.load(stream,object_pairs_hook=unique)
    if not isinstance(data,dict) or data.get("schema")!="unity-presentation-export-v1" or data.get("adapter")!=adapter or data.get("language")!=lang or not isinstance(data.get("entries"),list):
        raise ValueError("export-schema")
    seen=set()
    for row in data["entries"]:
        if not isinstance(row,dict) or row.get("role") not in ("dialogue","choice","subtitle","notification","menu","quest","tooltip","world-text"):
            raise ValueError("role")
        if any(not isinstance(row.get(k),str) or not row[k].strip() for k in ("id","context","text")):raise ValueError("entry")
        key=(row["context"],row["id"])
        if key in seen:raise ValueError("duplicate-entry")
        seen.add(key)
        yield Entry(adapter,row["context"]+"/"+row["role"],row["id"],lang,row["text"])

def queue_entries(queue,entries,model="opus-r47",priority=2):
    """Submit only untranslated entries. Existing Spanish is not overwritten.
    Queue keys contain context AND stable ID to avoid cross-line collisions.
    """
    counts={"queued":0,"existing_es":0,"unsupported":0}
    for entry in entries:
        if entry.existing_spanish.strip():
            counts["existing_es"]+=1;continue
        # Smart strings/logic must be resolved by the owner before presentation.
        if re.search(r"\{[^{}\r\n]*:\s*(?:plural|choose|select|conditional|gender)\b",entry.text,re.I) or re.search(r"\[(?:select|plural|ordinal)\b",entry.text,re.I):
            counts["unsupported"]+=1;continue
        # Queue R2 handles rich text and simple interpolation. Arbitrary Yarn
        # markup is not sent to the existing model until profile-aware support.
        if entry.adapter=="yarn-spinner" and re.search(r"\[/?[a-z_][a-z0-9_-]*(?:\s+[^\]\r\n]*)?/?\]",entry.text):
            counts["unsupported"]+=1;continue
        try:
            context=json.dumps([entry.adapter,entry.context,entry.key],ensure_ascii=False,separators=(",",":"))
            queue.enqueue(context,entry.language,entry.text,model=model,priority=priority)
            counts["queued"]+=1
        except ValueError:
            counts["unsupported"]+=1
    return counts
