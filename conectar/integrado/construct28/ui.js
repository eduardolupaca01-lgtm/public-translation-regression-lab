(function(){"use strict";
const cfg=__IA_CONFIG__;let expanded=false,original=false,last={},el;
function paint(){if(!el){el=document.createElement("div");el.style.cssText="position:fixed;right:8px;top:8px;z-index:2147483647;pointer-events:none;color:#eee;background:#211a31e8;border-left:3px solid #a66bdd;padding:4px 8px;font:12px Arial;white-space:pre;";document.body.appendChild(el);}
 const s=last;el.textContent="IA Traductora | CONSTRUCT | F10"+(expanded?"\nCONSTRUCT V0.1 · "+(s.opus||"preparando")+"\nCatálogo "+(s.catalog||0)+" · listos "+(s.ready||0)+" · pendientes "+(s.pending||0)+"\nNativo: "+(s.native?"conectado":"esperando")+" · aplicados "+(s.applied||0)+" · refrescos "+(s.refreshed||0)+"\nSpriteFont "+(s.spriteFallback||0)+" · errores "+(s.errors||0)+"\nShift: original · sin cuadros externos":"");}
async function state(){try{const r=await fetch(cfg.endpoint+"/ui",{method:"POST",headers:{"Content-Type":"text/plain"},body:JSON.stringify({token:cfg.token,original}),cache:"no-store",credentials:"omit"});if(r.ok)last=await r.json();}catch(e){}paint();}
function start(){paint();setInterval(state,1000);state();addEventListener("keydown",e=>{if(e.code==="F10"){expanded=!expanded;paint();state();}if(e.key==="Shift"){original=true;state();}},true);addEventListener("keyup",e=>{if(e.key==="Shift"){original=false;state();}},true);addEventListener("blur",()=>{original=false;state();});}
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",start,{once:true});else start();
})();
