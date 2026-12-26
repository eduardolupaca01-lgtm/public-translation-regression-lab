/* IA Traductora YOFU v1 — native React presentation, no game state edits. */
(() => {
  "use strict";
  const cfg=globalThis.__iaYofuConfig;
  delete globalThis.__iaYofuConfig;
  const dict=new Map(), targets=new Set(), names=new Set(cfg.names||[]);
  const requested=new Set(), visible=new Set(), applied=new Set(), listeners=new Set();
  const pending=new Map(), attempts=new Map();
  let stats={}, revision=0, bridge="iniciando", polling=false, busy=false, errors=0, heartbeat=0;
  let raw=null, React=null;
  const subscribe=fn=>{listeners.add(fn);return ()=>listeners.delete(fn);};
  const version=()=>revision;
  function update(data) {
    if(!data || data.session!==cfg.session) return;
    stats=data.stats||stats;
    let change=false;
    for(const [s,t] of Object.entries(data.memory||{})) {
      if(typeof s!=="string"||typeof t!=="string"||!s||!t) continue;
      if(dict.get(s)!==t){dict.set(s,t);targets.add(t);change=true;}
      pending.delete(s);
    }
    if(change){revision++;for(const fn of [...listeners]){try{fn();}catch(_){errors++;}}}
    renderHud();
  }
  function eligible(s) {
    if(typeof s!=="string"||s.length>3500||!/[\p{L}]/u.test(s)||names.has(s)||targets.has(s))return false;
    const t=s.trim();
    if(t.length<2||/^(?:https?:\/\/|app:\/\/|data:)/i.test(t)||/^[\w]+(?:[_/\\][\w.-]+)+$/.test(t)||/^[a-z]+(?:[A-Z][a-z0-9]+)+$/.test(t)||/\.(png|jpg|webp|ogg|mp3|wav|json|js|mp4|webm|svg|woff2?)$/i.test(t))return false;
    return !/^\d+[\s%]*$/.test(t);
  }
  function lookup(s) {return typeof s==="string" ? dict.get(s)??s : s;}
  function mark(s) {
    if(!eligible(s))return;
    visible.add(s); if(dict.has(s)){if(dict.get(s)!==s)applied.add(s);return;}
    if(!requested.has(s)&&requested.size>=15000)return;
    requested.add(s);
    if(!pending.has(s))pending.set(s,Date.now());
  }
  function prime(arr){for(const s of arr||[])mark(s);}
  async function before(arr,skip) {
    prime(arr);
    if(skip||!arr.some(s=>eligible(s)&&!dict.has(s)))return;
    const until=Date.now()+1100;
    flush();
    await new Promise(resolve=>{
      let done=false;let timer;
      const finish=()=>{if(done)return;done=true;clearTimeout(timer);unsubscribe();resolve();};
      const unsubscribe=subscribe(()=>{if(arr.every(s=>!eligible(s)||dict.has(s)))finish();});
      timer=setTimeout(finish,Math.max(0,until-Date.now()));
      if(arr.every(s=>!eligible(s)||dict.has(s)))finish();
    });
  }
  function useText(R,s,enabled=true) {
    const result=R.useSyncExternalStore(subscribe,()=>enabled?lookup(s):s,()=>s);
    R.useEffect(()=>{if(enabled){mark(s);if(result!==s)applied.add(s);}},[s,result,enabled]);
    return result;
  }
  function useChoices(R,choices) {
    R.useSyncExternalStore(subscribe,version,version);
    R.useEffect(()=>{prime(choices.map(c=>c.text));},[choices]);
    return choices.map(c=>{const text=lookup(c.text);if(text!==c.text)applied.add(c.text);return {...c,text};});
  }
  function installReact(R,h) {
    if(raw)return;
    React=R;raw={jsx:h.jsx,jsxs:h.jsxs};api.raw=raw;
    const tags=new Set(["div","span","p","label","button","strong","em","small","b","i","li","td","th","h1","h2","h3","h4","h5","h6","a","summary","legend","text","tspan","dt","dd","pre"]);
    function NativeText({source}){return useText(R,source,true);}
    function wrapChild(c) {
      if(typeof c==="string"&&eligible(c))return raw.jsx(NativeText,{source:c});
      if(Array.isArray(c))return c.map((x,i)=>typeof x==="string"&&eligible(x)?raw.jsx(NativeText,{source:x},"ia-text-"+i):x);
      return c;
    }
    function decorate(base,type,p,key) {
      if(p&&(tags.has(type)||type===h.Fragment)&&!p.contentEditable&&!p.dangerouslySetInnerHTML) {
        let next=p;const v=wrapChild(p.children);
        if(v!==p.children)next={...p,children:v};
        for(const a of ["title","aria-label","placeholder"]) if(typeof p[a]==="string"&&eligible(p[a])){
          // Attribute-only translations are applied on the next normal render.
          mark(p[a]);const t=lookup(p[a]);if(t!==p[a])next={...next,[a]:t};
        }
        return base(type,next,key);
      }
      return base(type,p,key);
    }
    h.jsx=(t,p,k)=>decorate(raw.jsx,t,p,k);
    h.jsxs=(t,p,k)=>decorate(raw.jsxs,t,p,k);
    renderHud();
  }
  const api={raw,installReact,useText,useChoices,prime,before};
  globalThis.__iaYofu=api;
  async function flush() {
    if(busy||!cfg.endpoint)return;
    const now=Date.now();
    const list=[...pending.keys()].filter(s=>(attempts.get(s)||0)<now-1000).slice(-48);
    if(!list.length&&now-heartbeat<5000)return;
    heartbeat=now;
    for(const s of list)attempts.set(s,now);
    busy=true;
    try{
      const r=await fetch(cfg.endpoint,{method:"POST",mode:"cors",credentials:"omit",cache:"no-store",headers:{"Content-Type":"application/json"},body:JSON.stringify({texts:list,diag:{visible:visible.size,applied:applied.size,pending:pending.size,hooks:React?3:0,errors}}),signal:AbortSignal.timeout(1600)});
      if(!r.ok)throw Error("bridge");
      update(await r.json());bridge="prioridad visible";
    }catch(_){bridge="memoria local (prioridad limitada)";}
    finally{busy=false;renderHud();}
  }
  async function poll() {
    if(polling)return;polling=true;
    try{
      const r=await fetch(cfg.memoryUrl+"?v="+Date.now(),{cache:"no-store",credentials:"same-origin",signal:AbortSignal.timeout(1800)});
      if(r.ok)update(await r.json());
    }catch(_){errors++;}
    finally{polling=false;renderHud();}
  }
  let badge=null,panel=null,open=false;
  function mount() {
    if(badge||!document.body)return;
    badge=document.createElement("div");badge.setAttribute("data-ia-yofu","badge");
    Object.assign(badge.style,{position:"fixed",right:"9px",top:"7px",zIndex:"2147483647",background:"#24182f",color:"#eadcf5",borderLeft:"3px solid #a05bd0",font:"12px Segoe UI, Arial, sans-serif",padding:"5px 8px",pointerEvents:"none",whiteSpace:"nowrap",boxShadow:"0 1px 5px #0008"});
    badge.textContent="IA Traductora | JAVASCRIPT | F10";
    panel=document.createElement("div");panel.setAttribute("data-ia-yofu","panel");
    Object.assign(panel.style,{position:"fixed",right:"9px",top:"33px",zIndex:"2147483647",background:"#24182f",color:"#eadcf5",borderLeft:"3px solid #a05bd0",font:"12px Segoe UI, Arial, sans-serif",lineHeight:"1.4",padding:"8px 10px",pointerEvents:"none",whiteSpace:"pre-wrap",maxWidth:"min(390px,90vw)",boxSizing:"border-box",boxShadow:"0 1px 6px #0008",display:"none"});
    document.body.append(badge,panel);renderHud();
  }
  function renderHud(){
    if(!panel)return;
    panel.style.display=open?"block":"none";
    panel.textContent=["YOFU V1 · React / Electron", "OPUS: "+(stats.opus||"iniciando")+" · "+bridge,
      "Recursos: "+(stats.resources||0)+" · Índice: "+(stats.indexed||0),
      "Listas: "+(stats.ready||0)+" · Pendientes: "+(stats.pending||0)+" · Rechazos: "+(stats.rejected||0),
      "Memoria: "+(stats.cached||0)+" · Nuevas: "+(stats.new||0),
      "Capturas visibles únicas: "+visible.size+" · Aplicadas: "+applied.size,
      "Visibles sin respuesta: "+pending.size+" · Hooks: "+(React?"React + diálogo + opciones":"pendiente"),
      "Errores de lectura: "+errors+" · F10 cerrar"].join("\n");
  }
  addEventListener("keydown",e=>{if(e.key==="F10"&&!e.repeat){e.preventDefault();e.stopImmediatePropagation();open=!open;mount();renderHud();}},true);
  if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",mount,{once:true});else mount();
  update(cfg.initial);
  setInterval(flush,350);setInterval(poll,1400);setInterval(renderHud,800);
  poll();
})();
