"""Restricted public UI labels. No names, dialogue IDs or game logic."""
import hashlib,json,re
from pathlib import Path
ARCHIVE_PIN="67ca502322f203783965e0ee1a340230b81f9b27bf43c2426d81f838b833e88b"
CATALOG_PIN="c386899a323598733e3f6ce86a9066ad76669b2ac9efaac9331dfae62952fc4f"
SCHEMA="unity-r27-public-labels-v1"
PLAN_SCHEMA="unity-r27-opus-plan-v1"
TABLES=("Buttons_en","UI Misc_en")
# Exact authored source values and independent Spanish semantic anchors.
RULES={
    "new game":r"nuev.*(juego|partida)|(juego|partida).*nuev",
    "start game":r"(inici|comenz|empez).*(juego|partida)",
    "continue":r"continu|seguir|reanudar",
    "resume":r"reanud|continu",
    "settings":r"configur|ajust|opcion",
    "options":r"opcion|configur|ajust",
    "exit":r"salir|salida",
    "quit":r"salir|abandon",
    "quit game":r"(salir|abandon).*(juego|partida)",
    "back":r"atr[aá]s|volver|regres",
    "cancel":r"cancel",
    "confirm":r"confirm",
    "apply":r"aplic",
    "close":r"cerr",
    "save game":r"guard|salv",
    "load game":r"carg",
    "main menu":r"men[uú].*principal",
    "credits":r"cr[eé]dit",
    "inventory":r"inventario",
    "controls":r"control|mando",
    "language":r"idioma|lengua",
    "yes":r"^s[ií]$",
    "play":r"jug|empez|inici",
}
def sha(raw):return hashlib.sha256(raw).hexdigest()
def encode(value):return json.dumps(value,sort_keys=True,ensure_ascii=True,separators=(",",":")).encode("utf8")
def read(path):
    path=Path(path)
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=256*1024:raise ValueError("plan-file")
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:raise ValueError("duplicate-plan-key")
            d[k]=v
        return d
    return json.loads(path.read_text(encoding="utf-8"),object_pairs_hook=unique)
def write(path,data):
    raw=encode(data)
    if len(raw)>256*1024:raise ValueError("plan-size")
    with Path(path).open("xb") as f:f.write(raw)
def eligible(row):
    s=row["source"]
    return row["table"] in TABLES and isinstance(s,str) and s.casefold() in RULES and s==s.strip()
def validate_label(row):
    fields={"table","bundle","asset","path_id","id","key","source"}
    if not isinstance(row,dict) or set(row)!=fields or not eligible(row):raise ValueError("label-identity")
    if type(row["id"])!=int or type(row["path_id"])!=int or not isinstance(row["key"],str) or not 0<len(row["key"])<=200:
        raise ValueError("label-id")
    if not all(isinstance(row[k],str) and 0<len(row[k])<=4096 for k in ("bundle","asset")):
        raise ValueError("label-path")
    return row
def validate_discovery(doc,run,commit):
    if not isinstance(doc,dict) or set(doc)!={"schema","run","commit","archive_sha256","catalog_sha256","labels"}:
        raise ValueError("discovery-fields")
    if (doc["schema"],doc["run"],doc["commit"],doc["archive_sha256"],doc["catalog_sha256"])!=(SCHEMA,run,commit,ARCHIVE_PIN,CATALOG_PIN):
        raise ValueError("discovery-provenance")
    rows=doc["labels"]
    if not isinstance(rows,list) or not 2<=len(rows)<=8:raise ValueError("label-count")
    for row in rows:validate_label(row)
    if len({(r["table"],r["id"]) for r in rows})!=len(rows):raise ValueError("duplicate-label")
    return doc
def answer(row,value):
    if not isinstance(value,str) or not 0<len(value)<=80 or value!=value.strip() or value.casefold()==row["source"].casefold() or not re.fullmatch(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ ]+",value):
        raise ValueError("translation-label-shape")
    if not re.search(RULES[row["source"].casefold()],value,re.I):raise ValueError("translation-label-meaning")
    return value
def validate_plan(plan,discovery):
    if not isinstance(plan,dict) or set(plan)!={"schema","discovery_sha256","model_sha256","rows","neural_calls","cache_reopen_calls"}:
        raise ValueError("translation-plan-fields")
    if plan["schema"]!=PLAN_SCHEMA or plan["discovery_sha256"]!=sha(encode(discovery)) or not re.fullmatch(r"[a-f0-9]{64}",plan["model_sha256"]):
        raise ValueError("translation-plan-pin")
    rows=plan["rows"]
    if not isinstance(rows,list) or [dict((k,v) for k,v in row.items() if k!="answer") for row in rows]!=discovery["labels"]:
        raise ValueError("translation-plan-rows")
    if type(plan["neural_calls"])!=int or plan["neural_calls"]<=0 or plan["cache_reopen_calls"]!=0:
        raise ValueError("translation-cache")
    for row in rows:answer(row,row["answer"])
    return plan
