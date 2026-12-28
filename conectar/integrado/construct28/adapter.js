/* CONSTRUCT V0.1 - presentation only, no overlay for dialogue. Runs in runtime worker or page. */
(function(g){
"use strict";
if(g.__iaConstructV1)return;
const cfg=__IA_CONFIG__, known=new Map(Object.entries(cfg.seed||{})), pending=new Set(), active=new Set(), seen=new WeakMap();
const counts={rendered:0,applied:0,requested:0,refreshed:0,spriteFallback:0,errors:0};
let original=false,revision=0,busy=false;
function candidate(s){
 return typeof s==="string"&&s.length<=3500&&s.trim()&&/\p{L}/u.test(s)&&!/^(?:https?:|[A-Za-z]:[\\/]|data:)/i.test(s)&&!/^[-\w]+\.[a-z0-9]{2,5}$/i.test(s)&&!/^\w+(?:_\w+)+$/.test(s);
}
function fontSafe(s,inst){
 const glyphs=inst&&inst._characterSet;
 if(typeof glyphs!=="string")return s;
 // Only alter unsupported Spanish glyphs, never remove letters silently.
 const table={"á":"a","é":"e","í":"i","ó":"o","ú":"u","Á":"A","É":"E","Í":"I","Ó":"O","Ú":"U","ñ":"n","Ñ":"N","ü":"u","Ü":"U","¿":"?","¡":"!","’":"'","‘":"'","“":'"',"”":'"',"—":"-","–":"-","…":"..."};
 return s.replace(/[áéíóúÁÉÍÓÚñÑüÜ¿¡’‘“”—–…]/g,c=>{if(glyphs.includes(c))return c;const t=table[c];return [...t].every(x=>glyphs.includes(x))?t:c;});
}
function output(inst,s,kind,queue=true){
 if(!candidate(s))return s;
 const key=s.trim(),t=known.get(key);
 if(!t&&queue&&pending.size<6000&&!pending.has(key)){pending.add(key);counts.requested++;}
 if(original||typeof t!=="string"||!t.trim())return s;
 let out=s.slice(0,s.indexOf(key))+t+s.slice(s.indexOf(key)+key.length);
 if(kind==="sprite"){const safe=fontSafe(out,inst);if(safe!==out)counts.spriteFallback++;out=safe;}
 return out;
}
function text(inst,s,kind){
 try{
  if(typeof s!=="string"||!inst)return s;
  const prev=seen.get(inst);
  if(prev&&prev.source===s&&prev.kind===kind&&prev.rev===revision)return prev.out;
  const out=output(inst,s,kind);
  counts.rendered++;if(out!==s)counts.applied++;
  if(!prev){if(active.size>=4096)for(const item of active){if(!item.ref.deref())active.delete(item);} if(active.size<4096&&typeof WeakRef==="function"){const item={ref:new WeakRef(inst)};active.add(item);}}
  seen.set(inst,{source:s,kind,out,rev:revision});
  return out;
 }catch(e){counts.errors++;return s;}
}
function length(s,r){try{if(r&&typeof r.GetLengthInGraphemes==="function")return r.GetLengthInGraphemes();}catch(e){}return [...s.replace(/\[[^\]]+\]/g,"")].length;}
function refresh(){
 revision++;
 for(const item of active){
  const x=item.ref.deref();if(!x){active.delete(item);continue;}
  try{
   const old=seen.get(x);if(!old||x._text!==old.source)continue;
   const t=output(x,old.source,old.kind,false);
   if(t===old.out){old.rev=revision;continue;}
   const renderer=old.kind==="sprite"?x._spriteFontText:x._rendererText;
   if(!renderer||typeof renderer.SetText!=="function"){active.delete(item);continue;}
   const oldLen=x._typewriterLength;
   renderer.SetText(t);
   if(x._typewriterEndTime>=0&&typeof renderer.SetDrawMaxCharacterCount==="function"){
    const newLen=length(t,renderer);let frac=0;
    if(oldLen>0&&typeof renderer.GetDrawMaxCharacterCount==="function")frac=Math.max(0,Math.min(1,renderer.GetDrawMaxCharacterCount()/oldLen));
    x._typewriterLength=newLen;renderer.SetDrawMaxCharacterCount(Math.floor(frac*newLen));
   }
   if(x._runtime&&typeof x._runtime.UpdateRender==="function")x._runtime.UpdateRender();
   seen.set(x,{source:old.source,kind:old.kind,out:t,rev:revision});counts.refreshed++;if(t!==old.source)counts.applied++;
  }catch(e){counts.errors++;}
 }
}
function ingest(j){let changed=false;for(const pair of j.results||[]){if(!Array.isArray(pair)||typeof pair[0]!=="string"||typeof pair[1]!=="string")continue;pending.delete(pair[0]);if(known.get(pair[0])!==pair[1]){known.set(pair[0],pair[1]);changed=true;}}if(typeof j.original==="boolean"&&j.original!==original){original=j.original;changed=true;}if(changed)refresh();}
async function cycle(){
 if(busy)return;busy=true;
 try{
  const rows=[...pending].slice(0,100);
  // Only localhost, random token. No game data sent outside the PC.
  const controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),2500);
  const res=await fetch(cfg.endpoint+"/exchange",{method:"POST",headers:{"Content-Type":"text/plain"},body:JSON.stringify({token:cfg.token,requests:rows,counts}),cache:"no-store",credentials:"omit",signal:controller.signal});clearTimeout(timeout);
  if(res.ok)ingest(await res.json());
 }catch(e){/* original text and cached translations remain usable */}
 finally{busy=false;}
}
g.__iaConstructV1={text,ingest,counts,refresh};
setInterval(cycle,400);cycle();
})(globalThis);
