"""Isolated TYRANO web export. Only visible literal tag parameters are
translated; scripts, branch targets, media, saves and the input package stay
unchanged. A local WebView2 host supplies the browser version of the engine."""
import hashlib
import json
import re
from pathlib import Path
from web_runtime import (checked_root, ordinary, read_bounded, MAX_INDEX, MAX_MODULE,
                         MAX_ASSET, MAX_CATALOG, EXTENSIONS, CSP)

SCHEMA="ia-tyrano-desktop-v1"
ROOTS={"tyrano","data","assets","js","css","images","img","fonts","plugins"}
EXTRA={".ks",".html",".htm",".xml",".csv",".anm",".atlas",".fnt",".cur",".apng",".vtt",".tjs",".map",".m4v",".flac",".dat"}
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

def tyrano_path(root,relative):
    if "\\" in relative or ":" in relative or not relative:
        raise ValueError("IA_TYRANO_RUTA_INVALIDA")
    pieces=relative.split("/")
    if relative!="favicon.ico" and (len(pieces)<2 or pieces[0] not in ROOTS):
        raise ValueError("IA_TYRANO_RUTA_INVALIDA")
    if any(not p or p.startswith(".") or p.endswith(("."," ")) or
           any(ord(c)<32 or ord(c)==127 for c in p) for p in pieces):
        raise ValueError("IA_TYRANO_RUTA_INVALIDA")
    file=root
    for i,piece in enumerate(pieces):
        file=file/piece
        if not ordinary(file,"file" if i==len(pieces)-1 else "dir"):
            raise ValueError("IA_TYRANO_RUTA_INVALIDA")
    if not file.resolve(strict=True).is_relative_to(root) or file.suffix.lower() not in EXTENSIONS|EXTRA or file.stat().st_size>MAX_ASSET:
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
    read_bounded(tyrano_path(root,"tyrano/tyrano.js"),MAX_MODULE)
    scenes=root/"data"/"scenario"
    if not ordinary(scenes,"dir"):
        raise ValueError("IA_TYRANO_ESCENAS_NO_ENCONTRADAS")
    return root,index,scenes

TAG=re.compile(r'\[(?:glink|button|ptext|text)\b([^\]\r\n]*)\]',re.I)
LABEL=re.compile(r'\b(?:text|val)\s*=\s*(?:"([^"\r\n]*)"|\'([^\'\r\n]*)\')',re.I)
def language(s):
    if not 1<=len(s)<=1800 or s.lstrip().startswith(("&","%")) or any(c in s for c in "<>[]{}\\\x00") or re.search(r"(?i)(?:https?://|file:|data:|\.ks\b)",s):
        return None
    if re.search(r"[\u3040-\u30ff\u3400-\u9fff]",s):return "ja"
    if re.search(r"[A-Za-z]",s):return "en"
    return None
def catalog_tyrano(root,scenes):
    choices={};dialogues={};records=0;limited=False
    # Bounded and non-evaluating scan: only literal dialogue lines and
    # quoted visible text of allowlisted tags. Never extract JS or commands.
    count=0;total=0
    for f in sorted(scenes.rglob("*.ks")):
        count+=1
        if count>4000 or total>128*1024*1024:limited=True;break
        try:
            file=tyrano_path(root,f.relative_to(root).as_posix())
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
            if script or macro or line.startswith((";","*","#")):continue
            for tag in TAG.finditer(line):
                for m in LABEL.finditer(tag.group(1)):
                    val=m.group(1) if m.group(1) is not None else m.group(2)
                    lang=language(val);records+=1
                    if lang and len(choices)<MAX_CATALOG:choices[(lang,val)]=None
            # @glink and @button are the single-line form of the same tag.
            if re.match(r"(?i)^@(?:glink|button|ptext|text)\b",line):
                for m in LABEL.finditer(line):
                    val=m.group(1) if m.group(1) is not None else m.group(2)
                    lang=language(val);records+=1
                    if lang and len(choices)<MAX_CATALOG:choices[(lang,val)]=None
            if line.startswith(("@","[")):continue
            # Terminal wait/page tags are not part of the spoken text.
            line=re.sub(r"(?:\[(?:l|p|r)\])+$","",line,flags=re.I).strip()
            lang=language(line);records+=1
            if lang and len(dialogues)<MAX_CATALOG:dialogues[(lang,line)]=None
    items=list(dict.fromkeys(list(choices)+list(dialogues)))
    return {"schema":"ia-tyrano-catalog-v1","records":records,"choices":len(choices),
            "limited":limited or len(items)>MAX_CATALOG,
            "items":[{"source":lang,"text":text} for lang,text in items[:MAX_CATALOG]]}

# Script is shipped as a module literal for PyInstaller (no runtime file or
# game-owned JS is trusted as an adapter). Replaced only with session token.
TYRANO_ADAPTER=r"""
(function() {
"use strict";
const token=__IA_WEB_TOKEN__;
const headers={"X-IA-Token":token,"Content-Type":"application/json"};
const memo=new Map(), jobs=new Map(), rejected=new Set();
const live=[], warm=[];
let busy=false, hooks=0, dialogs=0, choices=0, fallback=0, failures=0, ready=0, catalog=0, catalogChoices=0;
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
 if(jobs.size>=20500)return Promise.resolve(null);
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
function refresh() {
 const box=document.getElementById("ia-tyrano-debug");
 if(box)box.textContent="IA Traductora | TYRANO | F10\nConexión nativa: "+(hooks?"activa ("+hooks+")":"buscando")+
  "\nCatálogo: "+catalog+" · opciones: "+catalogChoices+"\nOPUS listas: "+ready+
  "\nDiálogos: "+dialogs+" · opciones: "+choices+"\nOriginales: "+fallback+" · errores: "+failures;
}
const wrapped=new WeakMap();
const fields={text:"val",glink:"text",button:"text",ptext:"text"};
function install(kag) {
 if(!kag||!kag.ftag||!kag.ftag.master_tag)return;
 const bag=kag.ftag.master_tag;
 Object.keys(fields).forEach(tag=>{
  const obj=bag[tag],field=fields[tag];if(!obj||typeof obj.start!=="function"||wrapped.get(obj)===obj.start)return;
  const original=obj.start;
  function start(pm) {
   const that=this,args=Array.prototype.slice.call(arguments);
   const state=kag.stat||{},ftag=kag.ftag;
   const raw=pm&&pm[field];
   // Script text, ruby/rich markup, expressions and non-literal values
   // always pass through. Only the visible field is ever replaced.
   if((state.is_script===true||state.is_script==="true")||typeof raw!=="string"||/^\s*[&%]/.test(raw)||!language(raw.trim()))return original.apply(that,args);
   const source=raw.trim(),lang=language(source),k=key(lang,source);
   const isChoice=tag==="glink"||tag==="button";
   const invoke=t=>{
    if(valid(t,source)){
     // Do not mutate the engine's stored tag or destination. Keep
     // the original object and every control argument untouched.
     const copy=Object.assign({},pm);copy[field]=raw.replace(source,()=>t);args[0]=copy;
     if(isChoice)choices++;else dialogs++;
    }else fallback++;
    refresh();return original.apply(that,args);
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
 const box=document.createElement("pre");box.id="ia-tyrano-debug";box.hidden=true;
 box.style.cssText="position:fixed;top:8px;right:8px;z-index:2147483647;background:rgba(5,14,25,.92);color:white;font:12px/1.35 Arial;padding:8px;pointer-events:none;margin:0";
 document.body.appendChild(box);refresh();
 window.addEventListener("keydown",e=>{if(e.key==="F10"&&!e.repeat&&!e.ctrlKey&&!e.altKey){e.preventDefault();box.hidden=!box.hidden;refresh();}},true);
}
function begin(){
 find();ui();
 fetch("/__ia/catalog",{headers}).then(r=>r.json()).then(data=>{
  if(data.schema!=="ia-tyrano-catalog-v1"||!Array.isArray(data.items))return;
  catalog=data.items.length;catalogChoices=data.choices||0;
  data.items.forEach(row=>{if(row&&language(row.text)===row.source)get(row.source,row.text,false);});refresh();
 }).catch(()=>{failures++;refresh();});
}
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",begin,{once:true});else begin();
window.addEventListener("pagehide",()=>clearInterval(watch),{once:true});
})();
"""
