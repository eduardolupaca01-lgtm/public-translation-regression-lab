"""Unity R2-R4: clean-room contracts, inventory and durable foreground queue.
No loading or modification of compiled games; native integration is opt-in.
"""
import collections, hashlib, json, re, sqlite3, time, unicodedata, uuid
from pathlib import Path

VERSION = re.compile(r"^(\d{1,4})\.(\d{1,2})\.(\d{1,4})([abfp])(\d+)(?:c\d+)?$")
TAGS = re.compile(r"<[^<>\r\n]+>|\{(?:[A-Za-z_]\w*|\d+)(?:[,:][^{}\r\n]*)?\}|%(?:\d+\$)?[sdif]|\[(?:Enter|Space|Esc|Escape|Tab|Shift|Ctrl|Alt|F(?:[1-9]|1[0-2])|[A-Z0-9])\]",re.I)
NUMBERS = re.compile(r"(?<![A-Za-z0-9])\d+(?:[.,:/]\d+)*%?")
PAIRED = set("b i u s color size font mark link voffset cspace mspace nobr style align indent line-height line-indent margin rotate sub sup width material font-weight lowercase uppercase smallcaps gradient".split())
STANDALONE = set("br sprite space page quad alpha pos".split())

def version_profile(version):
    match=VERSION.fullmatch(version)
    if not match: raise ValueError("invalid-version")
    major,minor,patch=map(int,match.groups()[:3])
    if 1<=major<=3 or major==4 and minor<6:
        group="legacy"
        surfaces=("GUIText","TextMesh") if major==1 else ("GUIText","TextMesh","IMGUI")
    elif major in (4,5):
        group="classic"
        surfaces=("GUIText","TextMesh","IMGUI","uGUI")
    elif 2017<=major<=2020:
        group="transitional"
        surfaces=("TextMesh","IMGUI","uGUI","TMP-if-present")
        if major<2019 or (major==2019 and minor<3):surfaces=("GUIText",)+surfaces
    elif 2021<=major<=2023 or major==6000:
        group="modern"
        surfaces=("TextMesh","IMGUI","uGUI","TMP-if-present","UI-Toolkit-if-present")
    elif major==7000:
        group="preview"
        surfaces=("TextMesh","IMGUI","uGUI","TMP-if-present","UI-Toolkit-if-present")
    else:
        group="unclassified";surfaces=()
    return {"version":version,"family":f"{major}.{minor}","group":group,
            "candidate_surfaces":surfaces,"prerelease":match.group(4) in ("a","b"),
            "native_certified":False}

def bundle_header(path):
    """UnityFS/UnityRaw/UnityWeb metadata only; never guesses binary payload strings."""
    def cstring(f,max_len):
        out=bytearray()
        for _ in range(max_len):
            ch=f.read(1)
            if ch==b"\0":return out.decode("ascii")
            if not ch:break
            out.extend(ch)
        raise ValueError("invalid-header")
    with Path(path).open("rb") as f:
        signature=cstring(f,16)
        if signature not in ("UnityFS","UnityRaw","UnityWeb"):raise ValueError("not-unity-bundle")
        raw=f.read(4)
        if len(raw)!=4:raise ValueError("invalid-header")
        fmt=int.from_bytes(raw,"big")
        if not 1<=fmt<=100:raise ValueError("unsupported-format")
        engine_hint=cstring(f,128); revision=cstring(f,128)
    version=next((v for v in (revision,engine_hint) if VERSION.fullmatch(v)),None)
    return {"signature":signature,"format":fmt,"engine_hint":engine_hint,"revision":revision,
            "version":version,"profile":version_profile(version) if version else None,
            "payload_read":False}

def catalog_entries(path,lang):
    """Explicit localization export schema, not arbitrary JSON or encrypted assets."""
    if lang not in ("en","ja"):raise ValueError("language")
    p=Path(path)
    if p.is_symlink() or not p.is_file() or p.stat().st_size>32*1024*1024:raise ValueError("catalog-size-or-path")
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result:raise ValueError("duplicate-json-key")
            result[k]=v
        return result
    data=json.loads(p.read_text(encoding="utf-8-sig"),object_pairs_hook=unique)
    if not isinstance(data,dict) or data.get("schema")!="unity-ia-catalog-v1" or not isinstance(data.get("entries"),list):
        raise ValueError("catalog-schema")
    seen=set()
    for row in data["entries"]:
        if not isinstance(row,dict):raise ValueError("catalog-row")
        key,context,source=row.get("key"),row.get("context"),row.get(lang)
        if not isinstance(key,str) or not key or not isinstance(context,str) or not context or not isinstance(source,str):
            raise ValueError("catalog-row")
        if (context,key) in seen:raise ValueError("duplicate-entry")
        seen.add((context,key))
        if source.strip():yield context,key,source

def controls(text):
    if not isinstance(text,str) or not text.strip() or "\0" in text:raise ValueError("invalid-text")
    stack=[]; marks=[]
    for match in TAGS.finditer(text):
        tag=match.group()
        marks.append(tag)
        if not tag.startswith("<"):continue
        name=tag[1:-1].strip()
        if re.fullmatch(r"#[0-9a-fA-F]{3,8}",name):
            stack.append("color");continue
        closing=name.startswith("/")
        name=re.split(r"[\s=/]",name.lstrip("/"),maxsplit=1)[0].lower()
        if closing:
            if not stack or stack.pop()!=name:raise ValueError("unbalanced-tag")
        elif name in STANDALONE:continue
        elif name in PAIRED:stack.append(name)
        else:raise ValueError("unknown-tag")
    plain=TAGS.sub("",text)
    if stack or any(c in plain for c in "<>{}"):raise ValueError("malformed-tag")
    return tuple(marks),collections.Counter(NUMBERS.findall(unicodedata.normalize("NFKC",plain))),tuple(re.findall(r"\r\n|\r|\n",text))

def valid(source,answer):
    try:
        return source!=answer and controls(source)==controls(answer) and any(c.isalpha() for c in TAGS.sub("",answer))
    except (ValueError,TypeError):
        return False

def chunks(text,max_chars=400):
    """Split only at whitespace or sentence boundaries, never through a word."""
    if not 16<=max_chars<=1800:raise ValueError("chunk-size")
    while len(text)>max_chars:
        prefix=text[:max_chars+1]
        # Prefer a complete sentence over a later word boundary. A period
        # inside 3.14 or a name token is not a sentence break.
        sentence=[m.end() for m in re.finditer(r"[。！？；]|[.!?;](?=\s)",prefix) if m.end()<=max_chars]
        if sentence:
            cut=sentence[-1]
            while cut<max_chars and text[cut].isspace():cut+=1
        else:
            ends=[m.end() for m in re.finditer(r"\s+",prefix) if 0<m.end()<=max_chars]
            if not ends:raise ValueError("unsplittable-long-text")
            cut=ends[-1]
        yield text[:cut];text=text[cut:]
    if text:yield text

def translate_complete(source,lang,infer,max_chars=400):
    """All-or-nothing native presentation. Original controls remain byte-identical.
    Each infer call is compatible with the worker's <=1800 character contract.
    """
    if lang not in ("en","ja"):raise ValueError("language")
    controls(source)
    parts=re.split("("+TAGS.pattern+r"|\r\n|\r|\n"+")",source,flags=re.I)
    out=[]
    for part in parts:
        if not part:continue
        if TAGS.fullmatch(part) or part in ("\r\n","\r","\n"):out.append(part);continue
        for block in chunks(part,max_chars):
            if not any(c.isalpha() for c in block):out.append(block);continue
            m=re.fullmatch(r"(\s*)(.*?)(\s*)",block,re.S)
            left,body,right=m.groups()
            if not body:out.append(block);continue
            value=infer(lang,body)
            if not isinstance(value,str) or not value.strip() or value==body or TAGS.search(value) or "\n" in value or "\r" in value:
                raise ValueError("incomplete-or-invalid-segment")
            out.append(left+value.strip()+right)
    result="".join(out)
    if not valid(source,result):raise ValueError("invalid-reconstruction")
    return result

def _owned_directory(game_root):
    root=Path(game_root).absolute()
    if root.is_symlink() or getattr(root,"is_junction",lambda:False)():raise ValueError("linked-root")
    root=root.resolve(strict=True)
    if not root.is_dir():raise ValueError("game-root")
    for name in ("IA Traductora",".local","Unity"):
        root=root/name
        if root.is_symlink() or getattr(root,"is_junction",lambda:False)():raise ValueError("linked-cache")
        root.mkdir(exist_ok=True)
        if not root.is_dir():raise ValueError("cache-path")
    return root

class Queue:
    """Persistent bounded-batch queue with priority promotion, expiring leases and full-text commits."""
    def __init__(self,game_root):
        directory=_owned_directory(game_root)
        path=directory/"unity-r2.sqlite3"
        for p in (path,Path(str(path)+"-wal"),Path(str(path)+"-shm"),Path(str(path)+"-journal")):
            if p.is_symlink() or getattr(p,"is_junction",lambda:False)() or (p.exists() and not p.is_file()):
                raise ValueError("unsafe-database")
        self.db=sqlite3.connect(path,timeout=10)
        self.db.execute("PRAGMA journal_mode=DELETE")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS queue(
            id TEXT PRIMARY KEY,context TEXT NOT NULL,lang TEXT NOT NULL,source TEXT NOT NULL,model TEXT NOT NULL,
            priority INTEGER NOT NULL,state TEXT NOT NULL DEFAULT 'pending',lease TEXT,expires REAL,
            attempts INTEGER NOT NULL DEFAULT 0,translated TEXT,error TEXT)""")
        self.db.execute("CREATE INDEX IF NOT EXISTS queue_ready ON queue(state,priority,attempts,id)")
        self.db.commit()
    def enqueue(self,context,lang,source,model="opus-r47",priority=2):
        if not isinstance(context,str) or not context or not isinstance(model,str) or not model or lang not in ("en","ja") or type(priority) is not int or not 0<=priority<=2:
            raise ValueError("invalid-job")
        controls(source)
        if len(source)>100000:raise ValueError("oversize-text")
        key=hashlib.sha256(json.dumps([context,lang,source,model,"es"],ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
        with self.db:
            self.db.execute("""INSERT INTO queue(id,context,lang,source,model,priority)
              VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET priority=min(priority,excluded.priority)""",
              (key,context,lang,source,model,priority))
        return key
    def claim(self,limit=6,lease_seconds=120,model=None):
        if type(limit) is not int or not 1<=limit<=6 or lease_seconds<=0:raise ValueError("lease-limit")
        if model is not None and (not isinstance(model,str) or not model):raise ValueError("model-filter")
        now=time.time()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.db.execute("""UPDATE queue SET state=CASE WHEN attempts>=3 THEN 'rejected' ELSE 'pending' END,
               error=CASE WHEN attempts>=3 THEN 'lease-expired' ELSE NULL END,lease=NULL,expires=NULL
               WHERE state='running' AND expires<=? AND (? IS NULL OR model=?)""",(now,model,model))
            rows=self.db.execute("""SELECT id,lang,source,priority FROM queue WHERE state='pending' AND (? IS NULL OR model=?)
               ORDER BY priority,attempts,id LIMIT ?""",(model,model,limit)).fetchall()
            result=[]
            for key,lang,source,priority in rows:
                token=uuid.uuid4().hex
                self.db.execute("UPDATE queue SET state='running',lease=?,expires=?,attempts=attempts+1 WHERE id=?",
                    (token,now+lease_seconds,key))
                result.append((key,token,lang,source,priority))
            self.db.commit();return result
        except BaseException:
            self.db.rollback();raise
    def complete(self,key,token,answer):
        with self.db:
            row=self.db.execute("SELECT source FROM queue WHERE id=? AND state='running' AND lease=? AND expires>?",
                (key,token,time.time())).fetchone()
            if row is None:return False
            if not valid(row[0],answer):return False
            cursor=self.db.execute("""UPDATE queue SET state='done',translated=?,lease=NULL,expires=NULL,error=NULL
                WHERE id=? AND state='running' AND lease=? AND expires>?""",(answer,key,token,time.time()))
            return cursor.rowcount==1
    def fail(self,key,token,reason,retry=False):
        with self.db:
            cur=self.db.execute("""UPDATE queue SET state=CASE WHEN ? AND attempts<3 THEN 'pending' ELSE 'rejected' END,
                error=?,lease=NULL,expires=NULL WHERE id=? AND state='running' AND lease=? AND expires>?""",
                (int(bool(retry)),reason,key,token,time.time()))
            return cur.rowcount==1
    def get(self,key):
        row=self.db.execute("SELECT source,translated FROM queue WHERE id=? AND state='done'",(key,)).fetchone()
        return row[1] if row and valid(*row) else None
    def counts(self):
        return dict(self.db.execute("SELECT state,count(*) FROM queue GROUP BY state"))
    def close(self):self.db.close()
