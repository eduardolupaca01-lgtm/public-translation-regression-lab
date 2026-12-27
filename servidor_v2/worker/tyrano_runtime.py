"""Isolated TYRANO web export. Only visible literal tag parameters are
translated; scripts, branch targets, media, saves and the input package stay
unchanged. A local WebView2 host supplies the browser version of the engine."""
import hashlib
import os
import tempfile
import json
import re
import unicodedata
from pathlib import Path
from web_runtime import (checked_root, ordinary, read_bounded, MAX_INDEX, MAX_MODULE,
                         MAX_ASSET, MAX_CATALOG, EXTENSIONS, CSP)

SCHEMA="ia-tyrano-desktop-v1"
ASSETS_FILE="tyrano-assets-v2.json"
ROOTS={"tyrano","data","assets","js","css","images","img","fonts","plugins"}
EXTRA={".ks",".html",".htm",".xml",".csv",".anm",".atlas",".fnt",".cur",".apng",".vtt",".tjs",".map",".m4v",".flac",".dat"}
EXTRA_V2=EXTRA|{".ini",".cfg",".conf",".md",".rst",".eot",".ttc",".jpe",".jfif",".tif",".tiff",".m4a",".mpg",".mpeg",".avi",".wmv",".srt",".json5",".plist",".bin",".moc",".moc3",".mtn",".skel",".motion",".exp"}
NATIVE={".exe",".dll",".node",".com",".scr",".msi",".msp",".bat",".cmd",".ps1",".psm1",".vbs",".vbe",".wsf",".wsh",".hta",".lnk",".url",".reg",".cpl",".sys",".drv",".ocx",".jar",".class",".so",".dylib",".sh",".command",".app",".apk",".pif",".msix",".appx",".jse"}
def tyrano_known_asset(relative):
    return Path(relative).suffix.lower() in EXTENSIONS|EXTRA_V2

def safe_v2_name(relative):
    if not isinstance(relative,str) or not relative or len(relative.encode("utf8"))>1024 or any(c in relative for c in '\\:<>"|?*'):
        return False
    pieces=relative.split("/")
    if any(not p or len(p.encode("utf8"))>240 or p.startswith(".") or p.endswith(("."," ")) or
           any(unicodedata.category(c)=="Cc" for c in p) for p in pieces):
        return False
    folded=[p.lower() for p in pieces];root=folded[0];base=folded[-1]
    if root in {"ia traductora","__ia","web-copy-v1.json",ASSETS_FILE,"ia_copia_web_incompleta.txt",
                "tyrano ia.exe.config","jugar-ia.exe.config","webview2-license.txt","index.html","package.json","__macosx"}:
        return False
    if any(p in {"ia traductora","__ia"} for p in folded):
        return False
    if (len(pieces)>1 and root in {"save","saves","savedata","userdata"}) or (len(pieces)>2 and root=="data" and folded[1] in {"save","saves","savedata","userdata"}):
        return False
    if base in {".ds_store","thumbs.db","desktop.ini",".gitignore",".gitattributes",".npmignore",".editorconfig",".gitkeep",".keep",".nomedia","readme","license","copying","changelog","authors","notice"} or base.startswith("._"):
        return False
    for piece in folded:
        stem=piece.split(".",1)[0].strip().upper()
        if stem in {"CON","PRN","AUX","NUL","CONIN$","CONOUT$"} or re.fullmatch(r"(?:COM|LPT)[1-9¹²³]",stem):
            return False
    if Path(relative).suffix.lower() in NATIVE:
        return False
    return True
def load_tyrano_assets(root,receipt=None):
    if receipt is None:
        receipt=json.loads(read_bounded(root/"web-copy-v1.json",16384).decode("utf8"))
    digest=receipt.get("tyrano_assets_sha256")
    if digest is None:
        # Keep previously installed v1 copies on their original narrow
        # route allowlist rather than implicitly granting new access.
        return None
    if not isinstance(digest,str) or not re.fullmatch(r"[a-f0-9]{64}",digest):
        raise ValueError("IA_TYRANO_INVENTARIO_INVALIDO")
    raw=read_bounded(root/ASSETS_FILE,48*1024*1024)
    if hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError("IA_TYRANO_INVENTARIO_CAMBIADO")
    data=json.loads(raw.decode("utf8"))
    if not isinstance(data,dict) or data.get("schema")!="ia-tyrano-assets-v2" or not isinstance(data.get("assets"),list) or not 1<=len(data["assets"])<=40000:
        raise ValueError("IA_TYRANO_INVENTARIO_INVALIDO")
    result=set();seen=set()
    for relative in data["assets"]:
        if not safe_v2_name(relative) or relative.lower() in seen:
            raise ValueError("IA_TYRANO_INVENTARIO_INVALIDO")
        seen.add(relative.lower());result.add(relative)
    return result
# Old Tyrano uses inline initialization and evaluates scenario expressions.
# Restricted to this local-only profile in an isolated WebView with no host
# objects, remote network, external navigation, or executable resources.
TYRANO_CSP=CSP.replace("script-src 'self';","script-src 'self' 'unsafe-inline' 'unsafe-eval';")

def is_tyrano_copy(folder):
    try:
        root=checked_root(folder)
        receipt=root/"web-copy-v1.json"
        raw=read_bounded(receipt,16384)
        r=json.loads(raw.decode("utf8"))
        return isinstance(r,dict) and r.get("schema")==SCHEMA
    except (ValueError,OSError,UnicodeError):
        return False

def tyrano_path(root,relative,assets=None):
    if "\\" in relative or ":" in relative or not relative:
        raise ValueError("IA_TYRANO_RUTA_INVALIDA")
    pieces=relative.split("/")
    if assets is not None:
        if relative not in assets or not safe_v2_name(relative):
            raise ValueError("IA_TYRANO_RUTA_INVALIDA")
    elif relative!="favicon.ico" and (len(pieces)<2 or pieces[0] not in ROOTS):
        raise ValueError("IA_TYRANO_RUTA_INVALIDA")
    if any(not p or p.startswith(".") or p.endswith(("."," ")) or
           any(unicodedata.category(c)=="Cc" for c in p) for p in pieces):
        raise ValueError("IA_TYRANO_RUTA_INVALIDA")
    file=root
    for i,piece in enumerate(pieces):
        file=file/piece
        if not ordinary(file,"file" if i==len(pieces)-1 else "dir"):
            raise ValueError("IA_TYRANO_RUTA_INVALIDA")
    if not file.resolve(strict=True).is_relative_to(root) or (assets is None and file.suffix.lower() not in EXTENSIONS|EXTRA) or file.stat().st_size>MAX_ASSET:
        raise ValueError("IA_TYRANO_RUTA_INVALIDA")
    return file

def tyrano_profile(folder):
    root=checked_root(folder)
    if not is_tyrano_copy(root):
        raise ValueError("IA_TYRANO_INSTALACION_NO_VERIFICADA")
    receipt=json.loads(read_bounded(root/"web-copy-v1.json",16384).decode("utf8"))
    raw=read_bounded(root/"index.html",MAX_INDEX)
    if hashlib.sha256(raw).hexdigest()!=receipt.get("index_sha256"):
        raise ValueError("IA_TYRANO_INDEX_CAMBIADO")
    index=raw.decode("utf-8-sig")
    if not re.search(r"<head\b[^>]*>",index,re.I) or "tyrano/" not in index.lower() or re.search(r"<base\b",index,re.I):
        raise ValueError("IA_TYRANO_INDEX_NO_VERIFICADO")
    assets=load_tyrano_assets(root,receipt)
    read_bounded(tyrano_path(root,"tyrano/tyrano.js",assets),MAX_MODULE)
    scenes=root/"data"/"scenario"
    if not ordinary(scenes,"dir"):
        raise ValueError("IA_TYRANO_ESCENAS_NO_ENCONTRADAS")
    return root,index,scenes

TAG=re.compile(r'\[(?:glink|button|ptext|text)\b([^\]\r\n]*)\]',re.I)
LABEL=re.compile(r'\b(?:text|val)\s*=\s*(?:"([^"\r\n]*)"|\'([^\'\r\n]*)\')',re.I)
# The allowlist is deliberately limited to formatting / wait / link tags.
# Unknown tags, script, executable expressions and data remain untouched.
TYRANO_MAX_CATALOG=40000
GRAPHIC_TAG=re.compile(r"(?i)\[button\b[^\]\r\n]*\]|^@button\b[^\r\n]*")
GRAPHIC_FIELD=re.compile(r"""(?i)\b(?:graphic|enterimg|clickimg)\s*=\s*(?:"([^"\r\n]+)"|'([^'\r\n]+)'|([^\s\]\"']+))""")
VISIBLE_INLINE={"l","p","r","br","wait","cm","ct","font","resetfont","ruby","delay","resetdelay","link","endlink","nowait","endnowait"}
VISIBLE_TOKEN=re.compile(r"""\[([A-Za-z_][\w-]*)(?:[^\]"']|"[^"\r\n]*"|'[^'\r\n]*')*\]""")
def language(s):
    if not isinstance(s,str) or not 1<=len(s)<=1800 or s.lstrip().startswith(("&","%")) or any(c in s for c in "<>[]{}\\\x00") or re.search(r"(?i)(?:https?://|file:|data:|\.ks\b)",s):
        return None
    if re.search(r"[\u3040-\u30ff\u3400-\u9fff]",s):return "ja"
    if re.search(r"[A-Za-z]",s):return "en"
    return None
def catalog_tyrano(root,scenes,assets=None):
    choices={};dialogues={};records=0;limited=False;graphics=set()
    # Bounded and non-evaluating scan: only literal dialogue lines and
    # quoted visible text of allowlisted tags. Never extract JS or commands.
    count=0;total=0
    for f in sorted(scenes.rglob("*.ks")):
        count+=1
        if count>4000 or total>128*1024*1024:limited=True;break
        try:
            file=tyrano_path(root,f.relative_to(root).as_posix(),assets)
            raw=read_bounded(file,4*1024*1024)
            total+=len(raw)
            text=raw.decode("utf-8-sig")
        except (ValueError,OSError,UnicodeError):
            continue
        script=False;comment=False;macro=False
        for rawline in text.splitlines():
            line=rawline.strip()
            if not line:continue
            if line.startswith("/*"):comment=True
            if comment:
                if "*/" in line:comment=False
                continue
            if re.match(r"(?i)^\[iscript\b|^@iscript\b",line):script=True;continue
            if re.match(r"(?i)^\[endscript\b|^@endscript\b",line):script=False;continue
            if re.match(r"(?i)^\[macro\b|^@macro\b",line):macro=True;continue
            if re.match(r"(?i)^\[endmacro\b|^@endmacro\b",line):macro=False;continue
            if script or line.startswith((";","*","#")):continue
            for gt in GRAPHIC_TAG.finditer(line):
                for m in GRAPHIC_FIELD.finditer(gt.group(0)):
                    val=next(v for v in m.groups() if v is not None)
                    relative=val if val.startswith("data/image/") else "data/image/"+val
                    if safe_v2_name(relative) and (assets is None or relative in assets) and len(graphics)<12000:
                        graphics.add(relative)
            for tag in TAG.finditer(line):
                for m in LABEL.finditer(tag.group(1)):
                    val=m.group(1) if m.group(1) is not None else m.group(2)
                    lang=language(val);records+=1
                    if lang:
                        if len(choices)<TYRANO_MAX_CATALOG:choices[(lang,val)]=None
                        elif (lang,val) not in choices:limited=True
            # @glink and @button are the single-line form of the same tag.
            if re.match(r"(?i)^@(?:glink|button|ptext|text)\b",line):
                for m in LABEL.finditer(line):
                    val=m.group(1) if m.group(1) is not None else m.group(2)
                    lang=language(val);records+=1
                    if lang:
                        if len(choices)<TYRANO_MAX_CATALOG:choices[(lang,val)]=None
                        elif (lang,val) not in choices:limited=True
            # Macro bodies can contain literal choice labels, but their
            # free-form text/expressions are not pretranslated. Only the
            # explicit text/val fields above are read inside a macro.
            if macro or line.startswith("@"):continue
            # A parsed Tyrano text tag is the visible run between control
            # tags. Warm the runs independently when the line has inline
            # presentation commands; never send commands or expressions.
            tags=list(VISIBLE_TOKEN.finditer(line))
            if any(m.group(1).lower() not in VISIBLE_INLINE for m in tags):continue
            segments=[];last=0
            for m in tags:
                segments.append(line[last:m.start()]);last=m.end()
            segments.append(line[last:])
            for segment in segments:
                segment=segment.strip()
                lang=language(segment);records+=1
                if lang:
                    if len(dialogues)<TYRANO_MAX_CATALOG:dialogues[(lang,segment)]=None
                    elif (lang,segment) not in dialogues:limited=True
    items=list(dict.fromkeys(list(choices)+list(dialogues)))
    return {"schema":"ia-tyrano-catalog-v1","records":records,"choices":len(choices),
            "limited":limited or len(items)>TYRANO_MAX_CATALOG,"graphics":sorted(graphics),
            "items":[{"source":lang,"text":text} for lang,text in items[:TYRANO_MAX_CATALOG]]}

def cached_catalog_tyrano(root,scenes,assets=None):
    # Cache per private, verified game copy. Fingerprint all scene paths,
    # sizes and modification times; never share across games or versions.
    directory=root/"IA Traductora"/".local"/"Rpg"/"cache"
    if not directory.is_dir() or directory.is_symlink() or not directory.resolve().is_relative_to(root):
        return catalog_tyrano(root,scenes,assets)
    cache=directory/"tyrano-catalog-v5.json"
    fingerprint=hashlib.sha256(b"tyrano-catalog-v5-r1")
    try:
        for f in sorted(scenes.rglob("*.ks")):
            relative=f.relative_to(root).as_posix()
            info=f.stat()
            fingerprint.update(f"{relative}\0{info.st_size}\0{info.st_mtime_ns}\n".encode("utf8"))
        if assets is not None:
            for name in sorted(assets):fingerprint.update(name.encode("utf8")+b"\0")
        digest=fingerprint.hexdigest()
        if cache.is_file() and not cache.is_symlink() and cache.stat().st_size<96*1024*1024:
            saved=json.loads(cache.read_text("utf8"))
            value=saved["inventory"]
            items=value["items"];graphics=value["graphics"]
            if (saved["fingerprint"]==digest and value["schema"]=="ia-tyrano-catalog-v1"
                and len(items)<=TYRANO_MAX_CATALOG and len(graphics)<=12000
                and all(isinstance(r,dict) and language(r.get("text",""))==r.get("source") and r.get("source") in ("en","ja") for r in items)
                and all(safe_v2_name(n) and (assets is None or n in assets) for n in graphics)):
                return value
    except (ValueError,OSError,KeyError,TypeError,AttributeError):
        digest=None
    value=catalog_tyrano(root,scenes,assets)
    if digest is not None:
        try:
            with tempfile.NamedTemporaryFile(dir=directory,delete=False,prefix=".tyrano-catalog-",mode="w",encoding="utf8") as stream:
                name=Path(stream.name)
                json.dump({"fingerprint":digest,"inventory":value},stream,ensure_ascii=False)
            try:os.replace(name,cache)
            finally:
                if name.exists():name.unlink()
        except OSError:pass
    return value

# Script is shipped as a module literal for PyInstaller (no runtime file or
# game-owned JS is trusted as an adapter). Replaced only with session token.
TYRANO_ADAPTER=r"""
(function() {
"use strict";
const token=__IA_WEB_TOKEN__;
const headers={"X-IA-Token":token,"Content-Type":"application/json"};
const memo=new Map(), jobs=new Map(), rejected=new Set();
const live=[], warm=[];
let graphicState={candidates:0,processed:0,ready:0,skipped:0,errors:0};
let busy=false, hooks=0, dialogs=0, choices=0, fallback=0, failures=0, ready=0, catalog=0, catalogChoices=0, layout=0;
function language(s) {
 if(typeof s!=="string"||s.length<1||s.length>1800||/^\s*[&%]/.test(s)||/[<>\[\]{}\\\x00]/.test(s)||/https?:\/\/|file:|data:|\.ks\b/i.test(s))return null;
 if(/[\u3040-\u30ff\u3400-\u9fff]/.test(s))return "ja";
 return /[A-Za-z]/.test(s)?"en":null;
}
const key=(l,s)=>l+"\u0000"+s;
function valid(t,s) {
 return typeof t==="string"&&t.trim()&&t!==s&&t.length<=4000&&!/[<>\[\]{}\\\x00-\x08\x0b-\x1f]/.test(t);
}
function get(l,s,active) {
 const k=key(l,s);
 if(memo.has(k))return Promise.resolve(memo.get(k));
 if(rejected.has(k))return Promise.resolve(null);
 if(jobs.has(k)) {
  const j=jobs.get(k);if(active&&!j.active){j.active=true;live.push(j);}
  return j.promise;
 }
 if(jobs.size>=40500)return Promise.resolve(null);
 let done;const promise=new Promise(r=>done=r);
 const j={k,l,s,active,promise,done,inflight:false};
 jobs.set(k,j);(active?live:warm).push(j);schedule();return promise;
}
let timer=null;
function schedule(){if(timer===null&&!busy)timer=setTimeout(()=>{timer=null;pump();},0);}
function take(queue){while(queue.length){const j=queue.shift();if(jobs.get(j.k)===j&&!j.inflight)return j;}return null;}
async function pump() {
 if(busy)return;
 const first=take(live)||take(warm);if(!first)return;
 const batch=[first];first.inflight=true;
 // Demand is always ahead of speculative work. Group at most six.
 const queue=first.active?live:warm;
 while(batch.length<6&&queue.length) {
  const j=take(queue);if(!j)break;
  if(j.l!==first.l){queue.unshift(j);break;}
  j.inflight=true;batch.push(j);
 }
 busy=true;
 const controller=new AbortController();const deadline=setTimeout(()=>controller.abort(),45000);
 try {
  const response=await fetch("/__ia/translate_batch",{method:"POST",headers,signal:controller.signal,
    body:JSON.stringify({source:first.l,target:"es",texts:batch.map(j=>j.s)})});
  if(!response.ok)throw Error("OPUS");
  const payload=await response.json();
  if(!Array.isArray(payload.results)||payload.results.length!==batch.length)throw Error("result");
  batch.forEach((j,i)=>{
   const item=payload.results[i]||{},t=item.translated;
   if(valid(t,j.s)){memo.set(j.k,t);ready++;j.done(t);}
   else {if(item.permanent)rejected.add(j.k);j.done(null);}
  });
 }catch(_){failures++;batch.forEach(j=>j.done(null));}
 finally {clearTimeout(deadline);batch.forEach(j=>jobs.delete(j.k));busy=false;refresh();setTimeout(schedule,live.length?0:75);}
}
// Use the existing Tyrano message layer; never resize the frame art,
// choices, character/name plates, or special speech bubbles.  All geometry
// is measured in rendered coordinates and converted to native CSS pixels.
const widened=new WeakSet();
const layoutClass="ia-tyrano-wide";
function fitDialogue(kag) {
 if(!document.querySelectorAll||typeof window.getComputedStyle!=="function")return;
 const state=kag&&kag.stat||{};
 if((state.fuki&&((state.fuki.active===true||state.fuki.active==="true")||state.fuki.is_fuki===true||state.fuki.is_fuki==="true"))||state.vertical==="true"||state.vertical===true){document.querySelectorAll(".message_inner."+layoutClass).forEach(inner=>inner.classList.remove(layoutClass));return;}
 const stage=document.querySelector("#tyrano_base, .tyrano_base");
 if(!stage)return;
 const screen=stage.getBoundingClientRect();
 if(!(screen.width>100&&screen.height>100))return;
 document.querySelectorAll(".message_inner").forEach(inner=>{
  const parent=inner.parentElement,outer=parent&&parent.querySelector(".message_outer");
  if(!outer||outer===inner||!inner.classList||!inner.style)return;
  // Clear only the override that belongs to us. The original inline
  // width stays intact when the game changes layer/position.
  inner.classList.remove(layoutClass);
  const rect=inner.getBoundingClientRect(),frame=outer.getBoundingClientRect();
  const css=window.getComputedStyle(inner),art=window.getComputedStyle(outer);
  if(rect.width<=0||rect.height<=0||frame.width<=0||frame.height<=0||
     css.display==="none"||css.visibility==="hidden"||art.display==="none"||
     css.writingMode&&css.writingMode.startsWith("vertical"))return;
  // This is the bottom, left-anchored, landscape dialogue layout. Preserve
  // centered/NVL/portrait/custom message windows and speech bubbles.
  if(rect.left<screen.left-2||rect.left>screen.left+screen.width*.22||
     rect.top<screen.top+screen.height*.55||rect.top>screen.bottom||
     frame.height>screen.height*.48||rect.width>screen.width*.69)return;
  let limit=Math.min(screen.left+screen.width*.81,frame.right-frame.width*.16);
  // Some old Builder scenes embed the full frame in the background and
  // give the transparent message layer only half of the available width.
  // For that specific geometry, reserve the right 19% of the stage.
  const transparent=art.backgroundImage==="none"&&(art.backgroundColor==="transparent"||/^rgba\([^)]*,\s*0\s*\)$/.test(art.backgroundColor)||Number(art.opacity)===0);
  if(transparent&&frame.left<=screen.left+screen.width*.14&&frame.right<screen.left+screen.width*.70){
   limit=screen.left+screen.width*.81;
  }
  const available=limit-rect.left,scale=rect.width/inner.offsetWidth;
  if(!Number.isFinite(scale)||scale<=0||available<rect.width*1.12)return;
  // offsetWidth includes padding and border. Our scoped override sets
  // border-box, preserving the native text start and art extent.
  const target=Math.floor(available/scale);
  if(target<1||target>10000)return;
  inner.style.setProperty("--ia-tyrano-message-width",target+"px");
  inner.classList.add(layoutClass);
  if(!widened.has(inner)){widened.add(inner);layout++;}
 });
}
function scheduleFit(kag){
 fitDialogue(kag);
 if(typeof window.requestAnimationFrame==="function")window.requestAnimationFrame(()=>fitDialogue(kag));
}
function installLayout(kag,bag){
 const obj=bag.text;
 if(!obj||typeof obj.setMessageInnerStyle!=="function"||layoutWrap.get(obj)===obj.setMessageInnerStyle)return;
 const original=obj.setMessageInnerStyle;
 const fn=function(){const result=original.apply(this,arguments);fitDialogue(kag);return result;};
 obj.setMessageInnerStyle=fn;layoutWrap.set(obj,fn);
}
const layoutWrap=new WeakMap();
function snapshot(){return {hooks,catalog,catalog_choices:catalogChoices,ready,dialogs,choices,fallback,failures,layout};}
window.__iaTyranoSnapshot=snapshot;
function refresh() {
 const box=document.getElementById("ia-tyrano-debug");
 if(box)box.textContent="IA Traductora | TYRANO | F10\nTYRANO V5 · Texto nativo\nConexión nativa: "+(hooks?"activa ("+hooks+")":"buscando")+
  "\nCatálogo: "+catalog+" · opciones: "+catalogChoices+"\nOPUS listas: "+ready+
  "\nDiálogos: "+dialogs+" · opciones: "+choices+"\nOriginales: "+fallback+" · errores: "+failures+"\nCaja ampliada: "+layout;
}
const wrapped=new WeakMap();
const fields={text:"val",glink:"text",button:"text",ptext:"text"};
function install(kag) {
 if(!kag||!kag.ftag||!kag.ftag.master_tag)return;
 const bag=kag.ftag.master_tag;
 installLayout(kag,bag);
 Object.keys(fields).forEach(tag=>{
  const obj=bag[tag],field=fields[tag];if(!obj||typeof obj.start!=="function"||wrapped.get(obj)===obj.start)return;
  const original=obj.start;
  function start(pm) {
   const that=this,args=Array.prototype.slice.call(arguments);
   const state=kag.stat||{},ftag=kag.ftag;
   const raw=pm&&pm[field];
   const draw=()=>{if(tag==="text")fitDialogue(kag);const result=original.apply(that,args);if(tag==="text")scheduleFit(kag);return result;};
   // Script text, ruby/rich markup, expressions and non-literal values
   // always pass through. Only the visible field is ever replaced.
   if(state.is_script===true||state.is_script==="true")return original.apply(that,args);
   if(typeof raw!=="string"||/^\s*[&%]/.test(raw)||!language(raw.trim()))return draw();
   const source=raw.trim(),lang=language(source),k=key(lang,source);
   const isChoice=tag==="glink"||tag==="button";
   const invoke=t=>{
    if(valid(t,source)){
     // Do not mutate the engine's stored tag or destination. Keep
     // the original object and every control argument untouched.
     const copy=Object.assign({},pm);copy[field]=raw.replace(source,()=>t);args[0]=copy;
     if(isChoice)choices++;else dialogs++;
    }else fallback++;
    const result=draw();refresh();return result;
   };
   if(memo.has(k))return invoke(memo.get(k));
   // Bounded demand pause, followed by original text if OPUS is slow.
   // Never advance a different scenario or replay a consumed tag.
   const index=ftag.current_order_index,scenario=state.current_scenario;
   let finished=false;
   function resume(t){
    if(finished)return;finished=true;clearTimeout(timeout);
    if(kag.ftag!==ftag||ftag.current_order_index!==index||(kag.stat||{}).current_scenario!==scenario)return;
    invoke(t);
   }
   const timeout=setTimeout(()=>resume(null),isChoice?3500:2200);
   get(lang,source,true).then(resume,()=>resume(null));
  }
  obj.start=start;wrapped.set(obj,start);hooks++;
 });
}
function find(){const t=window.TYRANO||window.tyrano;if(t)install(t.kag||(t.plugin&&t.plugin.kag));}
const watch=setInterval(find,25);
function ui(){
 if(document.getElementById("ia-tyrano-debug"))return;
 const style=document.createElement("style");
 style.textContent=".message_inner.ia-tyrano-wide{box-sizing:border-box!important;width:var(--ia-tyrano-message-width)!important;max-width:var(--ia-tyrano-message-width)!important;overflow-wrap:break-word!important}.message_inner.ia-tyrano-wide > p{width:auto!important;max-width:100%!important;overflow-wrap:break-word!important}";
 if(document.head)document.head.appendChild(style);
 const box=document.createElement("pre");box.id="ia-tyrano-debug";box.hidden=true;
 box.style.cssText="position:fixed;top:8px;right:8px;z-index:2147483647;background:rgba(5,14,25,.92);color:white;font:12px/1.35 Arial;padding:8px;pointer-events:none;margin:0";
 document.body.appendChild(box);refresh();
 window.addEventListener("resize",()=>{const t=window.TYRANO||window.tyrano;if(t)scheduleFit(t.kag||(t.plugin&&t.plugin.kag));});
 window.addEventListener("keydown",e=>{if(e.key==="F10"&&!e.repeat&&!e.ctrlKey&&!e.altKey){e.preventDefault();box.hidden=!box.hidden;refresh();}},true);
}
const changedImages=new WeakMap();
async function refreshImages(){
 try{
  const response=await fetch("/__ia/tyrano-ui",{headers});
  if(!response.ok)return;
  graphicState=await response.json();
  const images=graphicState.assets||{};
  // Replace only the existing image element's resource, never create
  // another layer or alter its dimensions, events, or target.
  for(const el of document.querySelectorAll("img")){
   const source=el.getAttribute("src");if(!source)continue;
   const url=new URL(source,location.href);
   if(url.origin!==location.origin)continue;
   const relative=decodeURIComponent(url.pathname.slice(1)),digest=images[relative];
   if(!digest||changedImages.get(el)===digest||url.searchParams.has("ia_ui"))continue;
   changedImages.set(el,digest);url.searchParams.set("ia_ui",digest);el.src=url.pathname+url.search;
  }
  refresh();
 }catch(_){}
}
let imagePoll;
function begin(){
 find();ui();
 if(typeof document.querySelectorAll==="function"&&typeof location!=="undefined"){
  refreshImages();imagePoll=setInterval(refreshImages,3000);
 }
 fetch("/__ia/catalog",{headers}).then(r=>r.json()).then(data=>{
  if(data.schema!=="ia-tyrano-catalog-v1"||!Array.isArray(data.items))return;
  catalog=data.items.length;catalogChoices=data.choices||0;
  data.items.forEach(row=>{if(row&&language(row.text)===row.source)get(row.source,row.text,false);});refresh();
 }).catch(()=>{failures++;refresh();});
}
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",begin,{once:true});else begin();
window.addEventListener("pagehide",()=>{clearInterval(watch);clearInterval(imagePoll);},{once:true});
})();
"""
