"""YOFU v1: read-only ASAR/overlay inspection and locally derived presentation adapter."""
from pathlib import Path
import hashlib, json, os, re, struct, stat
REV="yofu-v1"
ASAR_SIZE=1713722301
HEADER_SHA="afd015fbc59836442a71f355f9e87f177a20c3c1ad36bea649000322f7bd57af"
EXE_SHA="aca85121d94e385b2d6dac8ca11dc8c811dc7757d69185957da62200a5a9df5a"
MAIN_SHA="0ecbac25c425e2bcc5e0d236c3ce1aaf9883368736ec1fcd5b8c6bd934a3e529"
HTML_SHA="c50356286a863a5921946c9e7a0d70cad9fa6bec6f02ee093b7b663aac629f24"
BUNDLE="assets/index-CRb7ILt1.js"
BUNDLES={"f5cd05b9d7d3d53daf427bcff3d9d7aafaa8140a34ebbd3bbb79c18da3ea4d21":"en","2c3ccb2e27e260882b4c0869a9d7e4068a53abe4dd4d264b110644c3aa002520":"ja"}
def check(ok,code):
    if not ok:raise ValueError(code)
def digest(b):return hashlib.sha256(b).hexdigest()
def filehash(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def safe(p,kind="file"):
    try:
        s=p.lstat()
        return not p.is_symlink() and not getattr(s,"st_file_attributes",0)&0x400 and (stat.S_ISREG(s.st_mode) if kind=="file" else stat.S_ISDIR(s.st_mode))
    except OSError:return False
def path_safe(base,rel):
    check(safe(base,"dir"),"YOFU_DIRECTORY")
    parts=rel.split("/")
    check(all(x and x not in (".","..") and "\\" not in x and ":" not in x for x in parts),"YOFU_PATH")
    p=base
    for i,x in enumerate(parts):
        p=p/x
        if p.exists() or p.is_symlink():check(safe(p,"dir" if i<len(parts)-1 else "file"),"YOFU_REPARSE_OR_PATH")
    return p
class Asar:
    def __init__(self,p,pinned=True):
        check(safe(p),"YOFU_ASAR_MISSING");self.p=p
        with p.open("rb") as f:
            a,b,c,n=struct.unpack("<4I",f.read(16))
            check(a==4 and b>=c+4 and n<=32*1024*1024 and n<=c-4,"YOFU_ASAR_HEADER")
            f.seek(0);header=f.read(8+b);check(len(header)==8+b,"YOFU_ASAR_HEADER")
        if pinned:check(p.stat().st_size==ASAR_SIZE and digest(header)==HEADER_SHA,"YOFU_ASAR_PROFILE")
        self.base=8+b;self.rows={}
        def walk(tree,pre="",depth=0):
            check(depth<40 and isinstance(tree,dict),"YOFU_ASAR_TREE")
            for k,v in tree.items():
                check(k not in (".","..") and "/" not in k and "\\" not in k and ":" not in k and isinstance(v,dict),"YOFU_ASAR_PATH")
                name=pre+k
                if "files" in v:walk(v["files"],name+"/",depth+1)
                else:
                    check(len(self.rows)<100000,"YOFU_ASAR_ENTRIES")
                    self.rows[name]=v
        walk(json.loads(header[16:16+n])["files"])
    def read(self,name):
        e=self.rows[name];n=e.get("size");off=int(e.get("offset",-1))
        check(not e.get("unpacked") and "link" not in e and isinstance(n,int) and 0<=n<=10_000_000 and off>=0 and self.base+off+n<=self.p.stat().st_size,"YOFU_ASAR_RANGE")
        with self.p.open("rb") as f:f.seek(self.base+off);b=f.read(n)
        check(len(b)==n and digest(b)==e.get("integrity",{}).get("hash"),"YOFU_ASAR_INTEGRITY")
        return b
class Game:
    def __init__(self,root):
        self.root=root;self.res=root/"resources";self.patch=self.res/"patch"
        check(safe(root,"dir") and safe(self.res,"dir"),"YOFU_ROOT")
        if not self.patch.exists():self.patch.mkdir()
        check(safe(self.patch,"dir"),"YOFU_PATCH_PATH")
        self.asar=Asar(self.res/"app.asar")
        check(digest(self.asar.read("main.cjs"))==MAIN_SHA,"YOFU_MAIN_PROFILE")
        self.html=self.asar.read("app/index.html");check(digest(self.html)==HTML_SHA,"YOFU_HTML_PROFILE")
        self.bundle=self.read(BUNDLE)
        self.language=BUNDLES.get(digest(self.bundle));check(self.language,"YOFU_BUNDLE_PROFILE")
    def read(self,rel):
        p=path_safe(self.patch,rel)
        if p.exists():check(p.stat().st_size<=10_000_000,"YOFU_PATCH_LIMIT");return p.read_bytes()
        return self.asar.read("app/"+rel)
    def files(self):
        names={k[4:] for k in self.asar.rows if k.startswith("app/data/") and k.endswith(".json")}
        names|={k[4:] for k in self.asar.rows if k.startswith("app/assets/tilemaps/") and k.endswith(".json")}
        return sorted(names)
def candidate(s):
    if not isinstance(s,str) or len(s)>3500 or not any(c.isalpha() for c in s):return False
    t=s.strip()
    if not t or re.fullmatch(r"[\w]+(?:[_/\\][\w.-]+)+",t) or re.fullmatch(r"[A-Za-z0-9_.-]+\.(?:png|jpg|webp|ogg|mp3|wav|json|js|mp4|webm|svg|woff2?)",t,re.I) or re.match(r"^(?:https?://|app://|data:|#[0-9a-fA-F]{3,8}$)",t):return False
    if re.fullmatch(r"[a-z]+(?:[A-Z][a-z0-9]+)+",t):return False
    return True
def exact(s,a,b):
    check(s.count(a)==1,"YOFU_PRESENTATION_ANCHOR");return s.replace(a,b,1)
def adapt(raw):
    s=raw.decode("utf8")
    s=exact(s,"var h=Ew(),R=Gb();","var h=Ew(),R=Gb();globalThis.__iaYofu.installReact(R,h);")
    # Translate the complete message before the native paginator and typewriter.
    marker="function j1({speaker:s,text:t,speedMs:i,revealAll:a,onAdvance:l,onTypingDone:r,onTypingStateChange:u,registerController:d,placement:f,controls:g,ghost:y}){"
    s=exact(s,marker,marker+"t=globalThis.__iaYofu.useText(R,t,true);")
    # Choices are presentation copies, not the original branch objects.
    marker="function C1({choices:s,onPick:t}){"
    s=exact(s,marker,marker+"s=globalThis.__iaYofu.useChoices(R,s);")
    marker="function _1({text:s,speedMs:t,onDone:i,revealAllSignal:a,caret:l=!1}){"
    s=exact(s,marker,"function _1({text:s,speedMs:t,onDone:i,revealAllSignal:a,caret:l=!1,iaRaw:iaYofuRaw=!1}){s=globalThis.__iaYofu.useText(R,s,!iaYofuRaw);")
    start=s.index("function _1(");end=s.index("const pc=",start)
    section=s[start:end].replace("h.jsx(","globalThis.__iaYofu.raw.jsx(").replace("h.jsxs(","globalThis.__iaYofu.raw.jsxs(")
    s=s[:start]+section+s[end:]
    s=exact(s,"text:b.pageText,speedMs:i","text:b.pageText,iaRaw:!0,speedMs:i")
    # Read/seen identity, voice timing and branch IDs stay original.
    s=exact(s,"Ce.getState().showNoWait(ee,fe,ve)","globalThis.__iaYofu.prime([fe]),Ce.getState().showNoWait(ee,fe,ve)")
    s=exact(s,"await Ce.getState().show(ee,Ne,Ee,ve)","await globalThis.__iaYofu.before([Ne],Ce.getState().skip||Ce.getState().skipHeld),await Ce.getState().show(ee,Ne,Ee,ve)")
    s=exact(s,"await Ce.getState().showChoices(ve,tf(v))","await globalThis.__iaYofu.before(ve.map(iaYofuChoice=>iaYofuChoice.text),false).then(()=>Ce.getState().showChoices(ve,tf(v)))")
    return s.encode("utf8")
def html_overlay(raw,token):
    check(re.fullmatch("[a-f0-9]{32}",token),"YOFU_TOKEN")
    s=raw.decode("utf8")
    old='./'+BUNDLE
    check(s.count(old)==1,"YOFU_HTML_ANCHOR")
    s=s.replace(old,f"./assets/ia-yofu-{token}.js",1)
    s=exact(s,"<head>","<head>\n    <script src=\"./ia-yofu-"+token+"/runtime.js\"></script>")
    return s.encode("utf8")
def inventory(game):
    out={};names=set();stats={}
    def add(s,kind,rank):
        if candidate(s):
            stats[kind]=stats.get(kind,0)+1
            out[s]=min(rank,out.get(s,99))
            if len(s)>2 and s[0] in '"“「' and s[-1] in '"”」':out[s[1:-1]]=min(rank,out.get(s[1:-1],99))
    def story(o,rank):
        if isinstance(o,list):
            for v in o:story(v,rank)
        elif isinstance(o,dict):
            if o.get("cmd") in ("text","warning"):
                add(o.get("text"),"dialogos",rank)
                if isinstance(o.get("name"),str):names.add(o["name"])
            for choice in o.get("choices",[]) if isinstance(o.get("choices"),list) else []:
                if isinstance(choice,dict):add(choice.get("text"),"opciones",rank)
            for k,v in o.items():
                if isinstance(v,(dict,list)):story(v,rank)
    def fields(o,keys,rank,kind):
        if isinstance(o,dict):
            for k,v in o.items():
                if k in keys:
                    if isinstance(v,str):add(v,kind,rank)
                    elif k=="lines" and isinstance(v,list):
                        for line in v:add(line,kind,rank)
                if isinstance(v,(dict,list)) and not k.startswith("$"):fields(v,keys,rank,kind)
        elif isinstance(o,list):
            for v in o:fields(v,keys,rank,kind)
    for f in game.files():
        # Non-language assets are not scanned as arbitrary strings.
        if not any(x in f for x in ("scenarios/","database/","shop/","maps/","tilemaps/","objectives.json","gallery.json","status.json","i18n/","title/")):continue
        if "/i18n/" in f and not f.endswith("ui.en.json"):continue
        d=json.loads(game.read(f))
        if "/scenarios/" in f:
            for label,commands in d.items():story(commands,0 if label.lower() in ("prologue","intro","start","opening") else 5)
        elif "tilemaps/" in f:
            def maps(o):
                if isinstance(o,dict):
                    if o.get("name")=="pages" and isinstance(o.get("value"),str):
                        pages=json.loads(o["value"]);story(pages,4);fields(pages,{"name"},4,"mapas")
                    for v in o.values():maps(v)
                elif isinstance(o,list):
                    for v in o:maps(v)
            maps(d)
        elif "/database/" in f:
            for k in ("items","actors","skills","enemies"):fields(d.get(k,[]),{"name","desc","skillCommand","mpName","lines"},3,"base")
        elif "/i18n/" in f:
            for v in d.values():add(v,"interfaz",1)
        elif "objectives.json" in f:fields(d,{"text"},2,"misiones")
        else:fields(d,{"name","desc","short","lines","title","hint","label","suffix","text"},0 if "/title/" in f else 3,f.split("/")[-1])
    # Statically recognize common literal presentation sites; runtime covers computed strings.
    for m in re.finditer(r'\b(?:children|title|placeholder|"aria-label")\s*:\s*("(?:[^"\\]|\\.){1,700}")',game.bundle.decode("utf8")):
        try:add(json.loads(m.group(1)),"literal-ui",1)
        except ValueError:pass
    return out,names,stats
