/* IA Traductora — isolated Phaser/MV NW.js presentation adapter R51.
 * No game code, data, events, saved state or input values are modified.
 */
(function(){
"use strict";
const BUILD="RPG-HYBRID-R51-20261206";
const FIXED=Object.freeze({"ニューゲーム":"Nueva partida","はじめから":"Nueva partida","つづきから":"Continuar","コンティニュー":"Continuar","ロード":"Cargar","セーブ":"Guardar","設定":"Ajustes","オプション":"Opciones","戻る":"Volver","閉じる":"Cerrar","はい":"Sí","いいえ":"No","ギャラリー":"Galería","難易度":"Dificultad","補正なし。":"Sin modificadores.","戦闘開始":"Iniciar combate","攻撃":"Atacar","防御":"Defender","逃げる":"Huir"});
const JA=/[ぁ-ゖァ-ヺ\u3400-\u9fff\uff66-\uff9d]/;
const ornaments=s=>(String(s).match(/[♡♥❤☆★♪♫♬][\ufe0e\ufe0f]?/g)||[]).join("\0");
const digits=s=>(String(s).replace(/[０-９]/g,c=>String(c.charCodeAt(0)-65296)).match(/[0-9]+/g)||[]).map(x=>x.replace(/^0+(?=\d)/,"")).sort().join(",");
const blocked="script,style,noscript,textarea,input,select,option,[contenteditable]:not([contenteditable='false']),[data-ia-hybrid],[data-ia-skip],[aria-hidden='true']";
const speaker="#msgName,.speaker-name,.character-name,.actorName,.unitName,.stName,.gcName,.name";
function safe(s){return typeof s==="string"&&s.length>=1&&s.length<=1800&&JA.test(s)&&!/[\\\x00-\x08\x0b\x0c\x0e-\x1f<>{}\[\]%]/.test(s)&&!/(?:https?:|file:|data:|(?:^|\/)[^ ]+\.(?:png|jpg|ogg|mp3|js|json|webp)\b)/i.test(s);}
function valid(src,value){return typeof value==="string"&&!!value.trim()&&!JA.test(value)&&value.length<=Math.max(120,src.length*5+80)&&!/[\\\x00-\x08\x0b\x0c\x0e-\x1f<>{}\[\]%\ufffd]/.test(value)&&digits(src)===digits(value)&&ornaments(src)===ornaments(value);}
function kana(raw){
 if(typeof raw!=="string"||raw.length>100||!raw)return null;
 const normalized=raw.normalize("NFKC");
 if(!/^[ぁ-ゖァ-ヶー・&＆ 　]+$/.test(normalized))return null;
 const map={};const a="あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをんがぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽゔ";
 const b="a i u e o ka ki ku ke ko sa shi su se so ta chi tsu te to na ni nu ne no ha hi fu he ho ma mi mu me mo ya yu yo ra ri ru re ro wa o n ga gi gu ge go za ji zu ze zo da ji zu de do ba bi bu be bo pa pi pu pe po vu".split(" ");
 Array.from(a).forEach((k,i)=>map[k]=b[i]);
 const pairs={"きゃ":"kya","きゅ":"kyu","きょ":"kyo","しゃ":"sha","しゅ":"shu","しょ":"sho","ちゃ":"cha","ちゅ":"chu","ちょ":"cho","にゃ":"nya","にゅ":"nyu","にょ":"nyo","ひゃ":"hya","ひゅ":"hyu","ひょ":"hyo","みゃ":"mya","みゅ":"myu","みょ":"myo","りゃ":"rya","りゅ":"ryu","りょ":"ryo","ぎゃ":"gya","ぎゅ":"gyu","ぎょ":"gyo","じゃ":"ja","じゅ":"ju","じょ":"jo","びゃ":"bya","びゅ":"byu","びょ":"byo","ぴゃ":"pya","ぴゅ":"pyu","ぴょ":"pyo","ふぁ":"fa","ふぃ":"fi","ふぇ":"fe","ふぉ":"fo","てぃ":"ti","でぃ":"di","うぃ":"wi","うぇ":"we","うぉ":"wo","しぇ":"she","じぇ":"je","ちぇ":"che","ゔぁ":"va","ゔぃ":"vi","ゔぇ":"ve","ゔぉ":"vo"};
 function one(s){
  s=s.replace(/[ァ-ヶ]/g,c=>String.fromCharCode(c.charCodeAt(0)-96));
  let out="",double=false;
  for(let i=0;i<s.length;i++){
   let c=s[i],v=pairs[s.slice(i,i+2)];
   if(c==="っ"){if(double)return null;double=true;continue;}
   if(c==="ー"){const m=out.match(/[aeiou]$/);if(!m||double)return null;out+=m[0];continue;}
   if(v)i++;else v=map[c];
   if(!v)return null;
   if(double){if(!/^[bcdfghjklmnpqrstvwxyz]/.test(v))return null;out+=v[0];double=false;}
   out+=v;
  }
  return out&&!double?out[0].toUpperCase()+out.slice(1):null;
 }
 const groups=normalized.split(/[&＆]/).map(g=>g.trim().split(/[・ 　]+/).map(one));
 if(groups.some(g=>g.some(v=>!v)))return null;
 return groups.map(g=>g.join(" ")).join(" y ");
}
function role(raw){
 const roles={"盗賊":["bandido","bandidos"],"山賊":["bandido","bandidos"],"泥棒":["ladrón","ladrones"],"兵士":["soldado","soldados"],"騎士":["caballero","caballeros"],"衛兵":["guardia","guardias"],"門番":["guardia","guardias"],"商人":["comerciante","comerciantes"],"冒険者":["aventurero","aventureros"],"旅人":["viajero","viajeros"],"召喚士":["invocador","invocadores"],"サモナー":["invocador","invocadores"],"メイド":["criada","criadas"]};
 const m=/^(下っ端|若い|年老いた)?(盗賊|山賊|泥棒|兵士|騎士|衛兵|門番|商人|冒険者|旅人|召喚士|サモナー|メイド)(サモナー|召喚士)?(おじさん|おばさん|たち|達)?(?:[ \u3000]*([A-ZＡ-Ｚ]))?$/.exec(raw);
 if(!m||!roles[m[2]])return null;
 const plural=m[4]==="たち"||m[4]==="達",female=m[2]==="メイド";
 let v=roles[m[2]][plural?1:0];
 if(m[3])v+=plural?" invocadores":female?" invocadora":" invocador";
 if(m[1]==="下っ端")v+=plural?(female?" rasas":" rasos"):(female?" rasa":" raso");
 if(m[1]==="若い")v+=plural?" jóvenes":" joven";
 if(m[1]==="年老いた")v+=plural?" mayores":" mayor";
 if(m[4]==="おじさん")v+=" adulto";
 if(m[4]==="おばさん")v+=" adulta";
 if(m[5])v+=" "+m[5].normalize("NFKC");
 return v[0].toUpperCase()+v.slice(1);
}
function createEngine(env){
 const root=env.root,cache=new Map(),waiting=new Map(),state=new WeakMap(),outSet=new Set(),rejected=new Map();
 let busy=false,timer=null,shown=0,failed=0,connected=false,stopped=false,scanTimer=null;
 const jobs=[],queued=new WeakSet();let observer=null;
 function status(){return {build:BUILD,connected,shown,failed,pending:waiting.size};}
 function schedule(delay=30){if(stopped||timer!==null)return;timer=env.setTimeout(()=>{timer=null;pump();},delay);}
 function alive(n){return root.contains(n)&&n.parentElement&&!n.parentElement.closest(blocked);}
 function apply(n,entry,value){
  if(!alive(n)||state.get(n)!==entry||n.nodeValue!==entry.raw)return;
  n.nodeValue=value;entry.shown=value;outSet.add(value);if(outSet.size>8192)outSet.delete(outSet.values().next().value);shown++;
 }
 function inspect(n){
  if(!alive(n))return;
  let raw=n.nodeValue,old=state.get(n);if(typeof raw!=="string")return;
  if(old&&raw===old.shown)return;
  if(outSet.has(raw)||!raw.trim()||(env.privateText&&env.privateText(raw)))return;
  const p=n.parentElement,trim=raw.trim(),lead=raw.slice(0,raw.indexOf(trim)),tail=raw.slice(raw.indexOf(trim)+trim.length);
  if(!safe(trim))return;
  const entry=old&&old.raw===raw?old:{raw,shown:null};state.set(n,entry);
  if(p.closest(speaker)){const v=role(trim)||kana(trim);if(v)apply(n,entry,lead+v+tail);return;}
  if(Object.prototype.hasOwnProperty.call(FIXED,trim)){apply(n,entry,lead+FIXED[trim]+tail);return;}
  // A text node is atomic. All its newline-separated visible strings
  // must be translated before applying; never modify HTML or callbacks.
  const parts=trim.split(/(\r\n|\n|\r)/);
  const units=parts.filter(safe);
  if(!units.length||units.some(s=>s.length>1800)||parts.some(s=>JA.test(s)&&!safe(s))||parts.length>17)return;
  const complete=entry.complete||(entry.complete=()=>{
   if(units.some(u=>!cache.has(u)))return;
   const v=parts.map(p=>cache.has(p)?cache.get(p):p).join("");
   apply(n,entry,lead+v+tail);
  });
  let wanted=false;
  units.forEach(u=>{
   if(cache.has(u))return;
   if(rejected.get(u)>env.now()||waiting.size>=256&&!waiting.has(u))return;
   let listeners=waiting.get(u);if(!listeners){listeners=[];waiting.set(u,listeners);}
   if(listeners.length<24&&!listeners.includes(complete))listeners.push(complete);wanted=true;
  });
  complete();if(wanted)schedule();
 }
 function pump(){
  if(stopped||busy||!waiting.size)return;
  if(env.ready&&!env.ready()){schedule(500);return;}
  const keys=Array.from(waiting.keys()).slice(0,3);busy=true;
  Promise.resolve(env.translate(keys)).then(results=>{
   connected=true;keys.forEach((key,i)=>{
    const listeners=waiting.get(key)||[];waiting.delete(key);
    const value=results&&results[i]&&results[i].translated;
    if(valid(key,value)){
     cache.set(key,value);if(cache.size>8192)cache.delete(cache.keys().next().value);
     listeners.forEach(fn=>fn());
    }else{failed++;rejected.set(key,env.now()+60000);if(rejected.size>4096)rejected.delete(rejected.keys().next().value);}
   });
  },()=>{
   connected=false;
   // Release failed requests and permit retry on the next observation.
   keys.forEach(key=>{waiting.delete(key);rejected.set(key,env.now()+3000);failed++;});
  }).finally(()=>{busy=false;if(waiting.size)schedule();});
 }
 function enqueue(n){if(!n||queued.has(n)||jobs.length>=512)return;queued.add(n);jobs.push(n);if(scanTimer===null)scanTimer=env.setTimeout(scan,0);}
 function scan(){
  scanTimer=null;let count=0,start=env.now();
  while(jobs.length&&count++<100&&env.now()-start<8){
   const n=jobs.shift();queued.delete(n);
   if(n.nodeType===3)inspect(n);
   else if(n.nodeType===1&&root.contains(n)&&!n.closest(blocked)){
    for(let c=n.firstChild;c;c=c.nextSibling)enqueue(c);
   }
  }
  if(jobs.length&&scanTimer===null)scanTimer=env.setTimeout(scan,10);
 }
 function start(){
  observer=new env.Observer(records=>{records.forEach(r=>{if(r.type==="characterData")enqueue(r.target);else Array.from(r.addedNodes||[]).forEach(enqueue);});});
  observer.observe(root,{subtree:true,childList:true,characterData:true});enqueue(root);
 }
 function retryVisible(){if(stopped)return;/* Retry untranslated live nodes only, bounded by the scanner. */enqueue(root);}
 function stop(){stopped=true;if(observer)observer.disconnect();waiting.clear();}
 return {start,stop,retryVisible,status,inspect};
}
if(typeof module!=="undefined"&&module.exports&&typeof window==="undefined"){module.exports={safe,valid,kana,role,createEngine};return;}
if(typeof window==="undefined"||!window.nw||typeof nw.require!=="function"||location.protocol!=="file:")return;
const fs=nw.require("fs"),path=nw.require("path"),crypto=nw.require("crypto"),cp=nw.require("child_process"),http=nw.require("http"),url=nw.require("url");
const root=path.dirname(process.execPath),side=path.join(root,"IA Traductora"),local=path.join(side,".local","Rpg"),worker=path.join(local,"engine","IATraductora.exe");
let child=null,descriptor=null,started=false;
const session=crypto.randomBytes(16).toString("hex"),bridge=path.join(local,"hybrid-"+session+".json");
function ordinary(p,limit){const st=fs.lstatSync(p);return st.isFile()&&!st.isSymbolicLink()&&st.size>0&&st.size<=limit&&fs.realpathSync(p).toLowerCase()===path.resolve(p).toLowerCase();}
function record(p,limit){if(!ordinary(p,limit))throw Error("IA_HYBRID_FILE");return JSON.parse(fs.readFileSync(p,"utf8"));}
function digest(p){return new Promise((resolve,reject)=>{const h=crypto.createHash("sha256"),s=fs.createReadStream(p);s.on("data",b=>h.update(b));s.on("end",()=>resolve(h.digest("hex")));s.on("error",reject);});}
async function launch(){
 if(started)return;started=true;
 try{
  if(fs.realpathSync(url.fileURLToPath(location.href)).toLowerCase()!==fs.realpathSync(path.join(root,"www","index.html")).toLowerCase())throw Error("IA_HYBRID_ROOT");
  const receipt=record(path.join(side,"install","hybrid","receipt.json"),4096),owner=record(path.join(side,"owner-v1.json"),4096);
  if(receipt.schema!=="ia-rpg-hybrid-v1"||receipt.build!==BUILD||receipt.worker_sha256!==owner.worker_sha256||!/^[a-f0-9]{64}$/.test(receipt.worker_sha256)||!ordinary(worker,450*1024*1024)||await digest(worker)!==receipt.worker_sha256)throw Error("IA_HYBRID_OWNER");
  child=cp.spawn(worker,["--game-root",root,"--parent-pid",String(process.pid),"--rpg-hybrid-session",session],{cwd:root,windowsHide:true,stdio:"ignore"});
  child.on("error",()=>{descriptor=null;});child.on("exit",()=>{descriptor=null;});
 }catch(_){descriptor=null;}
}
function readBridge(){try{const d=record(bridge,4096);if(d.schema==="ia-traductora-bridge-v1"&&d.session===session&&d.parent_pid===process.pid&&Number.isInteger(d.port)&&d.port>0&&d.port<65536&&/^[a-f0-9]{64}$/.test(d.token))return d;}catch(_){}return null;}
function privateText(raw){
 try{const name=typeof HERO_NAME==="function"?HERO_NAME():(typeof ST!=="undefined"&&ST&&ST.name);return typeof name==="string"&&!!name.trim()&&raw.includes(name);}
 catch(_){return false;}
}
function translate(keys){
 descriptor=descriptor||readBridge();
 if(!descriptor)return Promise.reject(Error("IA_HYBRID_WAIT"));
 return new Promise((resolve,reject)=>{
  const payload=Buffer.from(JSON.stringify({source:"ja",target:"es",texts:keys}),"utf8");
  const req=http.request({host:"127.0.0.1",port:descriptor.port,path:"/translate_batch",method:"POST",headers:{"X-IA-Token":descriptor.token,"Content-Type":"application/json","Content-Length":payload.length}},res=>{
   let size=0,parts=[];res.on("data",b=>{size+=b.length;if(size>65536){req.destroy();reject(Error("IA_HYBRID_RESPONSE"));}else parts.push(b);});res.on("end",()=>{try{if(res.statusCode!==200)throw Error("IA_HYBRID_HTTP");resolve(JSON.parse(Buffer.concat(parts).toString("utf8")).results);}catch(e){reject(e);}});
  });
  req.setTimeout(12000,()=>req.destroy(Error("IA_HYBRID_TIMEOUT")));req.on("error",reject);req.end(payload);
 });
}
const ui=document.getElementById("uiLayer");
if(!ui)return;
const badge=document.createElement("div");badge.setAttribute("data-ia-hybrid","1");
badge.style.cssText="position:absolute;right:10px;top:8px;z-index:99999;padding:4px 8px;background:#182331df;color:#fff;font:14px Arial,sans-serif;pointer-events:none;border-radius:4px";
badge.textContent="IA Traductora · F10";ui.appendChild(badge);
let detail=false;
const eng=createEngine({root:ui,Observer:MutationObserver,setTimeout:window.setTimeout.bind(window),now:Date.now,translate,privateText,ready:()=>!!(descriptor=descriptor||readBridge())});
window.addEventListener("keydown",e=>{if(e.code==="F10"&&!e.repeat&&!(e.target&&typeof e.target.closest==="function"&&e.target.closest("input,textarea,[contenteditable]"))){detail=!detail;paint();}});
function paint(){const s=eng.status();badge.textContent=detail?BUILD+" | "+(s.connected?"OPUS activo":"Conectando")+" | ES "+s.shown+" | Pend. "+s.pending+" | Fallos "+s.failed:"IA Traductora · F10";}
launch();eng.start();
const tick=setInterval(()=>{descriptor=readBridge();eng.retryVisible();paint();},1600);
window.addEventListener("beforeunload",()=>{clearInterval(tick);eng.stop();});
})();
