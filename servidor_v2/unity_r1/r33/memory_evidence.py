"""Exact public QA corpus and game-local SQLite evidence; never export raw text."""
import contextlib,hashlib,json,sqlite3
from pathlib import Path
SOURCES={
 ("dialogue","en"):"<color=#f00>Thank you for your help.</color>",
 ("notification","ja"):"<b>おはようございます。</b> [Enter]",
 ("counter","en"):"<color=red>Coins:</color> {count}",
}
CONTEXT="r33-owned-intro"

def read(path):
    path=Path(path).resolve(strict=True)
    if not path.is_file() or path.stat().st_size>16*1024*1024:raise ValueError("R33_CACHE_FILE")
    with contextlib.closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchone()!=("ok",):raise ValueError("R33_CACHE_INTEGRITY")
        rows=db.execute("SELECT id,context,lang,source,model,priority,state,attempts,translated,error FROM queue ORDER BY id").fetchall()
    if len(rows)!=3:raise ValueError("R33_CACHE_COUNT")
    seen=set();models=set()
    for ident,context,lang,source,model,priority,state,attempts,translated,error in rows:
        key=json.loads(context)
        if not isinstance(key,list) or len(key)!=2 or key[0]!=CONTEXT:raise ValueError("R33_CACHE_CONTEXT")
        identity=(key[1],lang)
        if identity in seen or SOURCES.get(identity)!=source:raise ValueError("R33_RUNTIME_VALUE_LEAK")
        if (priority,state,attempts,error)!=(0,"done",1,None) or not isinstance(translated,str) or not translated.strip() or translated==source:
            raise ValueError("R33_CACHE_STATE")
        seen.add(identity);models.add(model)
    if seen!=set(SOURCES) or len(models)!=1:raise ValueError("R33_CACHE_SCOPE")
    return {"entries":len(rows),"snapshot_sha256":hashlib.sha256(json.dumps(rows,ensure_ascii=False,separators=(",",":")).encode("utf8")).hexdigest()}

def reopened(first,second):
    if first!=second or first.get("entries")!=3:raise ValueError("R33_CACHE_REOPEN_DRIFT")
    return {"entries":3,"unchanged_sha256":first["snapshot_sha256"],"same_completed_queue_records":True}
