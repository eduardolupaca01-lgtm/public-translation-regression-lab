/* IA Traductora — isolated Phaser/MV NW.js presentation adapter R51.
 * No game code, data, events, saved state or input values are modified.
 */
(function(){
"use strict";
const BUILD="RPG-HYBRID-R51-FIX6-20261207";
const FIXED=Object.freeze({"とくぎ":"Habilidades","戦技":"Técnicas","魔法":"Magia","ファイア":"Fuego","持ち物":"Inventario","どうぐ":"Objetos","たたかう":"Luchar","にげる":"Huir","回復":"Recuperación","所持金":"Dinero","装備":"Equipo","状態異常":"Estados alterados","成功率":"Probabilidad de éxito","ニューゲーム":"Nueva partida","はじめから":"Nueva partida","つづきから":"Continuar","コンティニュー":"Continuar","ロード":"Cargar","セーブ":"Guardar","設定":"Ajustes","オプション":"Opciones","戻る":"Volver","閉じる":"Cerrar","はい":"Sí","いいえ":"No","ギャラリー":"Galería","難易度":"Dificultad","補正なし。":"Sin modificadores.","戦闘開始":"Iniciar combate","攻撃":"Atacar","防御":"Defender","逃げる":"Huir"});
const JA=/[ぁ-ゖァ-ヺ\u3400-\u9fff\uff66-\uff9d]/;
const ornaments=s=>(String(s).match(/[♡♥❤☆★♪♫♬][\ufe0e\ufe0f]?/g)||[]).join("\0");
const digits=s=>(String(s).replace(/[０-９]/g,c=>String(c.charCodeAt(0)-65296)).match(/[0-9]+/g)||[]).map(x=>x.replace(/^0+(?=\d)/,"")).sort().join(",");
const blocked="script,style,noscript,textarea,input,select,option,[contenteditable]:not([contenteditable='false']),[data-ia-hybrid],[data-ia-skip],[aria-hidden='true']";
const speaker="#msgName,.speaker-name,.character-name,.actorName,.unitName,.stName,.gcName,.name > .n,#btWho .nm b,#btEnemyName,#btCoach b,#btTags b";
const normDigits=s=>String(s).replace(/[０-９]/g,c=>String(c.charCodeAt(0)-65296)).replace(/％/g,"%").replace(/−/g,"-");
function percentValues(s){
 const text=normDigits(s),hits=Array.from(text.matchAll(/([+-]?\d+(?:[.,]\d+)?)\s*%/g));
 if(hits.length!==(text.match(/%/g)||[]).length)return null;
 return hits.map(m=>m[1].replace(",",".")).sort().join(",");
}
function statTokens(s){return (String(s).match(/\b(?:HP|MP|TP)\b/g)||[]).sort().join(",");}
function safe(s){return typeof s==="string"&&s.length>=1&&s.length<=1800&&JA.test(s)&&!/[\\\x00-\x08\x0b\x0c\x0e-\x1f<>{}\[\]]/.test(s)&&percentValues(s)!==null&&!/(?:https?:|file:|data:|(?:^|\/)[^ ]+\.(?:png|jpg|ogg|mp3|js|json|webp)\b)/i.test(s);}
function valid(src,value){return typeof value==="string"&&!!value.trim()&&!JA.test(value)&&value.length<=Math.max(120,src.length*5+80)&&!/[\\\x00-\x08\x0b\x0c\x0e-\x1f<>{}\[\]\ufffd]/.test(value)&&digits(src)===digits(value)&&ornaments(src)===ornaments(value)&&percentValues(src)!==null&&percentValues(src)===percentValues(value)&&statTokens(src)===statTokens(value);}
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
// Translate complete Japanese prose inside balanced display punctuation.
const DISPLAY_PAIRS=Object.freeze({"「":"」","『":"』","（":"）","【":"】","《":"》","〈":"〉"});
const SERIAL_DIGITS="〇一二三四五六七八九";
function canonicalSerial(raw){
 return raw.replace(/(^|[^〇零一二三四五六七八九十百千万0-9０-９])([〇零一二三四五六七八九]{2,8})(?=番|号)/g,
  (all,lead,value)=>/[〇零]/.test(value)?lead+Array.from(value,c=>c==="零"?"0":String(SERIAL_DIGITS.indexOf(c))).join(""):all);
}
function outerPair(text){
 const end=DISPLAY_PAIRS[text[0]];
 if(!end||text[text.length-1]!==end)return false;
 const stack=[];
 for(let i=0;i<text.length;i++){
  const c=text[i];
  if(Object.prototype.hasOwnProperty.call(DISPLAY_PAIRS,c))stack.push(DISPLAY_PAIRS[c]);
  else if(Object.values(DISPLAY_PAIRS).includes(c)){
   if(stack.pop()!==c)return false;
   if(!stack.length&&i!==text.length-1)return false;
  }
 }
 return !stack.length;
}
// Normalize only simple tenths, not compound fractions or ordinary verbs.
function canonicalRatio(raw){
 return raw.replace(/(^|[^〇零一二三四五六七八九十百千万0-9０-９])([一二三四五六七八九十])割(?![分厘毛半一二三四五六七八九十0-9０-９りるれらっく合])/g,
  (_,lead,num)=>lead+String(("一二三四五六七八九十".indexOf(num)+1)*10)+"%");
}
function canonicalDisplay(raw){return normDigits(canonicalRatio(canonicalSerial(raw)));}
function escapeRegExp(s){return s.replace(/[.*+?^\x24{}()|[\]\\]/g,"\\function displayPlan(raw){
 if(!safe(raw)||/[〔〕]/.test(raw))return null;
 let body=raw,prefix="",suffix="";
 for(let i=0;i<3&&outerPair(body);i++){
  const inner=body.slice(1,-1),trim=inner.trim();
  if(!safe(trim))break;
  const start=inner.indexOf(trim);
  prefix+=body[0]+inner.slice(0,start);
  suffix=inner.slice(start+trim.length)+body[body.length-1]+suffix;
  body=trim;
 }
 return {raw,source:canonicalSerial(body),prefix,suffix,canonical:canonicalSerial(raw)};
}
function displayResult(plan,value){
 if(!plan||!valid(plan.source,value))return null;
 const translated=plan.prefix+value.trim()+plan.suffix;
 return valid(plan.canonical,translated)?translated:null;
}
");}
function nameMask(raw,name){
 if(typeof name!=="string"||!name||!raw.includes(name))return {text:raw,alias:"",name:"",count:0};
 // Protect the exact player input, never send it to the neural worker.
 if(name.length>64||name.length<2||/[\r\n\\<>{}\[\]〔〕%％\x00-\x1f]/.test(name)||raw.trim()===name)return null;
 const alias=["Daniel","Gabriel","Lucas","Mateo"].find(x=>!raw.toLowerCase().includes(x.toLowerCase())&&x.toLowerCase()!==name.toLowerCase());
 if(!alias)return null;
 let count=0;
 const latin=/^[\p{L}\p{N} .'-]+$/u.test(name)&&!JA.test(name);
 const matcher=latin?new RegExp("(?<![A-Za-zÀ-ÿ0-9])"+escapeRegExp(name)+"(?![A-Za-zÀ-ÿ0-9])","g"):new RegExp(escapeRegExp(name),"g");
 const text=raw.replace(matcher,()=>{count++;return alias;});
 if(!count||count>8||text.includes(name))return null;
 return {text,alias,name,count};
}
function displayPlan(raw,name){
 if(!safe(raw)||/[〔〕]/.test(raw))return null;
 const masked=nameMask(raw,name);
 if(!masked||!JA.test(masked.text))return null;
 let body=masked.text,prefix="",suffix="";
 for(let i=0;i<3&&outerPair(body);i++){
  const inner=body.slice(1,-1),trim=inner.trim();
  if(!safe(trim))break;
  const start=inner.indexOf(trim);
  prefix+=body[0]+inner.slice(0,start);
  suffix=inner.slice(start+trim.length)+body[body.length-1]+suffix;
  body=trim;
 }
 return {raw,source:canonicalDisplay(body),prefix,suffix,canonical:canonicalDisplay(masked.text),mask:masked};
}
function displayResult(plan,value){
 if(!plan||!valid(plan.source,value))return null;
 let translated=plan.prefix+value.trim()+plan.suffix;
 if(!valid(plan.canonical,translated))return null;
 if(plan.mask&&plan.mask.count){
  const re=new RegExp("(?<![A-Za-zÀ-ÿ0-9])"+escapeRegExp(plan.mask.alias)+"(?![A-Za-zÀ-ÿ0-9])","gi");
  const found=translated.match(re)||[];
  if(found.length!==plan.mask.count)return null;
  translated=translated.replace(re,()=>plan.mask.name);
 }
 return translated;
}
function fixedLabel(raw){
 if(Object.prototype.hasOwnProperty.call(FIXED,raw))return FIXED[raw];
 const path=/^(\s*(?:▶\s*)?)(「[^「」\r\n]+」(?:\s*→\s*「[^「」\r\n]+」)+)(\s*)$/.exec(raw);
 if(!path)return null;
 let known=true;
 const text=path[2].replace(/「([^「」]+)」/g,(whole,label)=>{
  if(!Object.prototype.hasOwnProperty.call(FIXED,label)){known=false;return whole;}
  return "「"+FIXED[label]+"」";
 });
 return known?path[1]+text+path[3]:null;
}
function displayParts(raw){
 if(/^\s*(?:▶\s*)?「[^「」\r\n]+」(?:\s*→\s*「[^「」\r\n]+」)+\s*$/.test(raw))
  return raw.split(/(\s*→\s*|^\s*▶\s*)/);
 return raw.split(/(\r\n|\n|\r)/);
}
// Descriptive roles, not a dictionary that guesses kanji personal names.
const ROLE_NOUNS=Object.freeze({
 "看守":["guardia","guardias"],"女職員":["empleada","empleadas"],"職員":["empleado","empleados"],
 "女兵":["soldado","soldados"],"兵":["soldado","soldados"],"男":["hombre","hombres"],"女":["mujer","mujeres"],
 "魔女":["bruja","brujas"],"客":["cliente","clientes"],"行商人":["mercader","mercaderes"],
 "私兵":["soldado privado","soldados privados"],"近衛兵":["guardia real","guardias reales"],
 "村人":["aldeano","aldeanos"],"店員":["dependiente","dependientes"],"神官":["sacerdote","sacerdotes"],
 "衛兵":["guardia","guardias"],"兵士":["soldado","soldados"],"商人":["comerciante","comerciantes"]
});
const ROLE_LOCATIONS=Object.freeze({"町":"de la ciudad","村":"del pueblo","門":"de la puerta","王国":"del reino",
 "砦":"del fuerte","関所":"del puesto de control","聖堂":"de la catedral","宿場":"de la posada",
 "反乱軍":"del ejército rebelde","近衛":"de la guardia real","離宮":"del palacio"});
function descriptiveRole(raw){
 const m=/^(若い|年老いた|年かさの|別の)?(?:(町|村|門|王国|砦|関所|聖堂|宿場|反乱軍|近衛|離宮)の)?(看守|女職員|職員|女兵|兵士|兵|男|女|魔女|客|行商人|私兵|近衛兵|村人|店員|神官|衛兵|商人)(たち|達)?$/.exec(raw);
 if(!m)return null;
 const plural=!!m[4],female=/^(女|魔女)/.test(m[3]);
 let value=ROLE_NOUNS[m[3]][plural?1:0];
 if(m[1]==="若い")value+=plural?" jóvenes":" joven";
 else if(m[1]==="年老いた"||m[1]==="年かさの")value+=plural?" mayores":" mayor";
 else if(m[1]==="別の")value=(plural?(female?"Otras ":"Otros "):(female?"Otra ":"Otro "))+value;
 if(m[2])value+=" "+ROLE_LOCATIONS[m[2]];
 return value[0].toUpperCase()+value.slice(1);
}
function installNativeMessage(ui,doc,engine,upcoming){
 if(!ui||typeof ui.msg!=="function"||ui.msg._iaR51Native)return null;
 const original=ui.msg;
 function projected(who,text){
  const value=original.apply(this,arguments);
  if(text!=null){
   try{
    // The native call owns portraits, colors, cursor and original state.
    // Project only still-attached text nodes, never replay UI.msg.
    for(const id of ["msgName","msgText"]){
     const el=doc.getElementById(id);
     if(el)for(const node of Array.from(el.childNodes||[])){
      if(node.nodeType===3)engine.inspect(node);
     }
    }
    if(upcoming)engine.warm(upcoming());
   }catch(_){}
  }
  return value;
 }
 projected._iaR51Native=true;ui.msg=projected;
 return {dispose(){if(ui.msg===projected)ui.msg=original;}};
}
function upcomingStoryTexts(story){
 if(!story||!story.active||!story.data||!Array.isArray(story.data.nodes)||!Number.isInteger(story.idx))return [];
 const out=[];
 for(let i=Math.max(0,story.idx+1);i<Math.min(story.data.nodes.length,story.idx+35)&&out.length<8;i++){
  const row=story.data.nodes[i];
  if(row&&(row.op==="choice"||row.op==="goto"||row.op==="branch"||row.op==="end"))break;
  if(row&&row.op==="say"&&typeof row.text==="string"&&safe(row.text)&&!/[〔〕]/.test(row.text.replace(/〔名前〕/g,"")))out.push(row.text);
 }
 return out;
}

function role(raw){
 const descriptive=descriptiveRole(raw);if(descriptive)return descriptive;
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
 let dialogues=0,names=0,workerRejected=0,invalid=0,transport=0,warmPaints=0,nameMasked=0,protectedSkipped=0;const reasons=Object.create(null);
 const jobs=[],queued=new WeakSet(),initialKeys=new Set(),initialRejected=new Set();let observer=null;
 function status(){return {build:BUILD,connected,shown,failed,pending:waiting.size,dialogues,names,workerRejected,invalid,transport,warmPaints,nameMasked,protectedSkipped,reasons:{...reasons}};}
 function player(){try{return env.playerName?env.playerName():null;}catch(_){return null;}}
 function planOf(raw){
  const name=player(),plan=displayPlan(raw,name);
  if(!plan)return null;
  if(env.privateText&&env.privateText(raw)&&!plan.mask.count)return null;
  return plan;
 }
 function initialProgress(){
  let ready=0,failed=0;
  initialKeys.forEach(k=>{if(cache.has(k))ready++;else if(initialRejected.has(k))failed++;});
  return {total:initialKeys.size,ready,failed,complete:ready+failed===initialKeys.size};
 }
 function prime(texts){queueWarm(texts,true);}
 function warm(texts){queueWarm(texts,false);}
 function queueWarm(texts,initial){
  if(stopped||!Array.isArray(texts))return;let count=0;
  for(let raw of texts){
   if((initial&&initialKeys.size>=24)||count>=24)break;
   if(typeof raw!=="string")continue;
   if(raw.includes("〔名前〕")){const name=player();if(typeof name!=="string"||!name)continue;raw=raw.replace(/〔名前〕/g,()=>name);}
   if(!safe(raw))continue;
   for(const part of displayParts(raw)){
    if((initial&&initialKeys.size>=24)||count>=24)break;
    const key=part.trim(),plan=planOf(key);
    if(!plan)continue;
    count++;if(initial&&!initialKeys.has(key))initialKeys.add(key);
    const fixed=fixedLabel(key);
    if(fixed!==null){cache.set(key,fixed);continue;}
    if(!cache.has(key)&&!initialRejected.has(key)&&!waiting.has(key)&&waiting.size<256&&!(rejected.get(key)>env.now()))waiting.set(key,{plan,listeners:[]});
   }
  }
  if(waiting.size)schedule();
 }
 function schedule(delay=30){if(stopped||timer!==null)return;timer=env.setTimeout(()=>{timer=null;pump();},delay);}
 function alive(n){return !stopped&&root.contains(n)&&n.parentElement&&!n.parentElement.closest(blocked);}
 function apply(n,entry,value,warmOnly){
  if(!alive(n)||state.get(n)!==entry||n.nodeValue!==entry.raw||value===entry.raw)return;
  n.nodeValue=value;entry.shown=value;outSet.add(value);if(outSet.size>8192)outSet.delete(outSet.values().next().value);shown++;
  if(warmOnly)warmPaints++;
  if(n.parentElement.closest("#msgText")||n.parentElement.closest("#btLog,#btCoach p"))dialogues++;else if(n.parentElement.closest(speaker))names++;
 }
 function inspect(n,warmOnly=false){
  if(!alive(n))return;
  const raw=n.nodeValue,old=state.get(n);if(typeof raw!=="string")return;
  if(old&&raw===old.shown)return;
  if(outSet.has(raw)||!raw.trim())return;
  const p=n.parentElement,trim=raw.trim(),lead=raw.slice(0,raw.indexOf(trim)),tail=raw.slice(raw.indexOf(trim)+trim.length);
  if(!safe(trim))return;
  const entry=old&&old.raw===raw?old:{raw,shown:null};state.set(n,entry);
  const name=player();
  if(name&&trim===name)return;
  if(env.privateText&&env.privateText(raw)&&!planOf(trim)){if(!warmOnly)protectedSkipped++;return;}
  if(p.closest(speaker)){const v=role(trim)||kana(trim);if(v)apply(n,entry,lead+v+tail,warmOnly);return;}
  const fixed=fixedLabel(trim);
  if(fixed!==null){apply(n,entry,lead+fixed+tail,warmOnly);return;}
  const parts=displayParts(trim),units=parts.filter(v=>JA.test(v));
  if(!units.length||parts.length>25)return;
  const plans=units.map(v=>planOf(v));
  if(plans.some(v=>!v)){if(!warmOnly)protectedSkipped++;return;}
  const complete=entry.complete||(entry.complete=()=>{
   if(units.some(u=>!cache.has(u)))return;
   const v=parts.map(p=>cache.has(p)?cache.get(p):p).join("");
   apply(n,entry,lead+v+tail,false);
  });
  if(units.every(u=>cache.has(u))){
   apply(n,entry,lead+parts.map(p=>cache.has(p)?cache.get(p):p).join("")+tail,warmOnly);return;
  }
  if(warmOnly)return;
  let wanted=false;
  units.forEach((u,i)=>{
   if(cache.has(u))return;
   const fixed=fixedLabel(u);if(fixed!==null){cache.set(u,fixed);return;}
   if(rejected.get(u)>env.now()||waiting.size>=256&&!waiting.has(u))return;
   let task=waiting.get(u);
   if(!task){task={plan:plans[i],listeners:[]};waiting.set(u,task);if(task.plan.mask.count)nameMasked++;}
   if(task.listeners.length<24&&!task.listeners.includes(complete))task.listeners.push(complete);wanted=true;
  });
  complete();if(wanted)schedule();
 }
 function pump(){
  if(stopped||busy||!waiting.size)return;
  if(env.ready&&!env.ready()){schedule(500);return;}
  const keys=Array.from(waiting.keys()).sort((a,b)=>Number(waiting.get(b).listeners.length>0)-Number(waiting.get(a).listeners.length>0)).slice(0,3);busy=true;
  const tasks=keys.map(k=>waiting.get(k)),plans=tasks.map(t=>t.plan);
  Promise.resolve().then(()=>env.translate(plans.map(p=>p.source))).then(results=>{
   if(stopped)return;
   connected=true;keys.forEach((key,i)=>{
    const task=tasks[i];if(waiting.get(key)!==task)return;
    waiting.delete(key);
    const row=results&&results[i],value=displayResult(plans[i],row&&row.translated);
    if(value!==null){
     cache.set(key,value);if(cache.size>8192)cache.delete(cache.keys().next().value);
     initialRejected.delete(key);
     task.listeners.forEach(fn=>{try{fn();}catch(_){}});
    }else{failed++;if(row&&typeof row.error==="string"&&/^IA_[A-Z0-9_]{1,90}$/.test(row.error)){workerRejected++;reasons[row.error]=(reasons[row.error]||0)+1;}else invalid++;
     if(initialKeys.has(key))initialRejected.add(key);rejected.set(key,env.now()+60000);if(rejected.size>4096)rejected.delete(rejected.keys().next().value);}
   });
  },()=>{
   connected=false;
   keys.forEach((key,i)=>{if(waiting.get(key)===tasks[i]){waiting.delete(key);rejected.set(key,env.now()+3000);failed++;transport++;}});
  }).finally(()=>{busy=false;if(waiting.size)schedule();});
 }
 function enqueue(n){if(!n||queued.has(n)||jobs.length>=512||stopped)return;queued.add(n);jobs.push(n);if(scanTimer===null)scanTimer=env.setTimeout(scan,0);}
 function scan(){
  scanTimer=null;let count=0,start=env.now();
  while(!stopped&&jobs.length&&count++<100&&env.now()-start<8){
   const n=jobs.shift();queued.delete(n);
   if(n.nodeType===3)inspect(n);
   else if(n.nodeType===1&&root.contains(n)&&!n.closest(blocked)){
    for(let c=n.firstChild;c;c=c.nextSibling)enqueue(c);
   }
  }
  if(!stopped&&jobs.length&&scanTimer===null)scanTimer=env.setTimeout(scan,10);
 }
 // Cache-only projection at the observer microtask, before the next
 // browser paint. Never wait on neural work inside a render callback.
 function warmTree(nodes){
  const stack=Array.from(nodes||[]).reverse();let count=0,start=env.now();
  while(stack.length&&count++<384&&env.now()-start<7){
   const n=stack.pop();if(!n||!root.contains(n))continue;
   if(n.nodeType===3){inspect(n,true);if((!state.get(n)||state.get(n).shown!==n.nodeValue)&&JA.test(n.nodeValue||""))enqueue(n);}
   else if(n.nodeType===1&&!n.closest(blocked)){
    for(let c=n.lastChild;c;c=c.previousSibling)stack.push(c);
   }
  }
  stack.forEach(enqueue);
 }
 function start(){
  observer=new env.Observer(records=>{
   const changed=[];
   records.forEach(r=>{if(r.type==="characterData")changed.push(r.target);else Array.from(r.addedNodes||[]).forEach(n=>changed.push(n));});
   warmTree(changed);
  });
  observer.observe(root,{subtree:true,childList:true,characterData:true});enqueue(root);
 }
 function retryVisible(){if(stopped)return;enqueue(root);}
 function stop(){stopped=true;if(observer)observer.disconnect();waiting.clear();jobs.length=0;}
 return {start,stop,retryVisible,status,inspect,prime,warm,initialProgress,warmTree};
}
// The default NW.js application origin is chrome-extension://, not file://.
// Admit only the installed local NW app, never an http(s) or foreign origin.
function sameLocalIndex(href,expectedIndex,fs,url){
 try{
  const here=fs.realpathSync(url.fileURLToPath(href)),expected=fs.realpathSync(expectedIndex);
  return process.platform==="win32"?here.toLowerCase()===expected.toLowerCase():here===expected;
 }catch(_){return false;}
}
function localOrigin(loc,native,chromeAPI,expectedIndex,fs,path,url){
 if(!loc||!native||!native.App||!native.App.manifest)return false;
 const main=String(native.App.manifest.main||"").replace(/^\.\//,"");
 // NW 0.114.0's native manifest may expose the exact disk main as a
 // file URL even while its renderer uses the own extension origin.
 // Verified by the genuine-runtime diagnostic in run 47748553870.
 // Do not accept arbitrary files, remote URLs or a foreign extension.
 if(main!=="www/index.html"&&!(main.startsWith("file:")&&sameLocalIndex(main,expectedIndex,fs,url)))return false;
 try{
  if(loc.protocol==="file:")return sameLocalIndex(loc.href,expectedIndex,fs,url);
  if(loc.protocol!=="chrome-extension:"||!chromeAPI||!chromeAPI.runtime||typeof chromeAPI.runtime.getURL!=="function")return false;
  const current=new URL(loc.href),expected=new URL(chromeAPI.runtime.getURL("www/index.html"));
  return current.protocol==="chrome-extension:"&&expected.protocol==="chrome-extension:"&&
    current.host===expected.host&&current.pathname==="/www/index.html"&&current.pathname===expected.pathname&&
    !current.username&&!current.password&&(!chromeAPI.runtime.id||current.hostname===chromeAPI.runtime.id);
 }catch(_){return false;}
}
// The hybrid title exposes a native action dispatcher, shared by its
// mouse and keyboard menu. Do not gate the boot scene or the name form.
function initialStoryTexts(data,id){
 if(!data||typeof id!=="string"||!/^[a-zA-Z0-9_-]{1,64}$/.test(id))return [];
 const doc=data["data/story_"+id+".json"];
 if(!doc||!Array.isArray(doc.nodes))return [];
 const out=[];
 for(let i=0;i<Math.min(doc.nodes.length,160)&&out.length<24;i++){
  const row=doc.nodes[i];
  if(row&&row.op==="say"&&typeof row.text==="string"&&safe(row.text)&&!/[〔〕]/.test(row.text.replace(/〔名前〕/g,"")))out.push(row.text);
  // Never scan scripts, gallery entries, save values, jump labels, assets
  // or later story branches for this initial preparation.
  if(row&&(row.op==="choice"||row.op==="goto"||row.op==="branch"||row.op==="end"))break;
 }
 return out;
}
function installTitleGate(title,env){
 if(!title||typeof title.act!=="function"||typeof title.el!=="function"||title.act._iaHybridGate)return null;
 const original=title.act;
 let pending=null;
 function sameTitle(g){
  try{return title.visible===true&&title.el()===g.node&&g.node.classList.contains("go")&&!env.overlayOpen();}
  catch(_){return false;}
 }
 function view(){
  if(!pending)return null;
  const progress=env.progress();
  return {remaining:Math.max(0,Math.ceil((pending.deadline-env.now())/1000)),
          ready:progress.ready||0,total:progress.total||0,failed:progress.failed||0};
 }
 function clear(){pending=null;env.changed();}
 function finish(){
  const g=pending;if(!g)return;
  pending=null;env.changed();
  if(!sameTitle(g))return;
  return original.apply(g.owner,g.args);
 }
 function tick(){
  if(!pending)return;
  if(!sameTitle(pending)){clear();return;}
  if(env.ready()||env.failed()||env.now()>=pending.deadline)return finish();
 }
 function wrapped(action){
  if(this!==title)return original.apply(this,arguments);
  if(action!=="new"){if(pending)clear();return original.apply(this,arguments);}
  // The first input may just dismiss the title entrance animation. Keep
  // that native behavior; only a valid New Game selection starts a gate.
  let node;
  try{node=title.el();if(!node||!sameTitle({node}))return original.apply(this,arguments);}
  catch(_){return original.apply(this,arguments);}
  if(pending)return finish(); // the original RPG protocol: select again to skip
  try{env.prepare();}catch(_){}
  if(env.ready()||env.failed())return original.apply(this,arguments);
  pending={owner:this,args:Array.prototype.slice.call(arguments),node,deadline:env.now()+25000};
  env.changed();
 }
 wrapped._iaHybridGate=true;title.act=wrapped;
 return {tick,view,finish,clear,dispose(){pending=null;if(title.act===wrapped)title.act=original;}};
}

function createStartupUI(doc,now){
 const badge=doc.createElement("div"),panel=doc.createElement("div");
 badge.id="ia-hybrid-badge";panel.id="ia-hybrid-startup";
 for(const el of [badge,panel]){el.setAttribute("data-ia-hybrid","1");el.setAttribute("role","status");}
 // Outside the transformed and clipped game stage; never intercept input.
 badge.style.cssText="position:fixed;left:10px;top:8px;z-index:2147483647;padding:5px 9px;background:#182331f2;color:#fff;font:14px Arial,sans-serif;pointer-events:none;border:1px solid #6c8eaa;border-radius:4px;max-width:92vw;box-sizing:border-box";
 panel.style.cssText="position:fixed;left:10px;top:42px;z-index:2147483647;padding:12px 16px;background:#182331f5;color:#fff;font:15px/1.5 Arial,sans-serif;pointer-events:none;border:1px solid #6c8eaa;border-radius:6px;max-width:92vw;box-sizing:border-box;white-space:pre-line";
 doc.body.appendChild(badge);doc.body.appendChild(panel);
 let detail=false;
 function paint(status){
  const active=!!status.active,problem=status.error||"",gate=status.gate;
  const summary=problem?"Error de arranque":active?"OPUS activo":"Conectando";
  badge.setAttribute("data-ia-stage",status.phase||"");
  badge.setAttribute("data-ia-error",problem);
  badge.textContent="IA Traductora · F10";
  // The 25-second panel belongs only to the deferred New Game action.
  // F10 may open a distinct manual diagnostic; no countdown at boot.
  panel.hidden=!(gate||detail);
  if(gate){
   panel.textContent="IA Traductora · Preparando textos iniciales\n"+gate.remaining+" s · "+gate.ready+"/"+gate.total+" textos listos\nPulsa Nueva partida otra vez para continuar";
  }else if(detail){
   panel.textContent=problem?"IA Traductora\n"+problem+"\nF10: cerrar diagnóstico":"IA Traductora · "+summary+"\nTextos aplicados: "+(status.shown||0)+" · Pendientes: "+(status.pending||0);
  }else panel.textContent="";
  if(detail)panel.textContent+="\n"+BUILD+" · "+summary+"\nDiálogos: "+(status.dialogues||0)+" · Nombres: "+(status.names||0)+"\nMotor: "+(status.phase||"")+"\nRechazos: "+(status.workerRejected||0)+" · Formato: "+(status.invalid||0)+" · Conexión: "+(status.transport||0)+"\nRedibujos en caché: "+(status.warmPaints||0)+" · Nombres protegidos: "+(status.nameMasked||0)+" · Excluidos: "+(status.protectedSkipped||0)+"\n"+Object.entries(status.reasons||{}).slice(0,5).map(([k,v])=>k+": "+v).join("\n");
 }
 return {badge,panel,paint,toggle(){detail=!detail;}};
}
if(typeof module!=="undefined"&&module.exports&&typeof window==="undefined"){module.exports={safe,valid,kana,role,createEngine,localOrigin,createStartupUI,installTitleGate,initialStoryTexts,displayPlan,displayResult,canonicalSerial,canonicalRatio,nameMask,fixedLabel,installNativeMessage,upcomingStoryTexts};return;}
if(typeof window==="undefined"||typeof document==="undefined"||
   (location.protocol!=="file:"&&location.protocol!=="chrome-extension:"))return;
if(window.top!==window||window.__iaHybridR51Fix6Boot)return;
window.__iaHybridR51Fix6Boot=true;
function boot(){
 const ui=document.getElementById("uiLayer");
 if(!ui||!document.body)return;
 const display=createStartupUI(document,Date.now);
 let phase="Cargando adaptador",failure="",active=false,eng=null,titleGate=null,nativeMessage=null,local=null,diag=null,fs=null,path=null;
 let child=null,descriptor=null,started=false,stopped=false,checking=false,lastStatus=0,lastScan=0;
 function status(){const s=eng?eng.status():{};return {...s,active,error:failure,phase,gate:titleGate?titleGate.view():null};}
 function paint(){display.paint(status());}
 function trace(code){
  phase=code;
  // Sanitized diagnostics only: no game text, credentials, paths or stack.
  if(fs&&path&&local){
   try{
    const dest=path.join(local,"hybrid-startup.json"),tmp=path.join(local,".ia-hybrid-startup-"+String(nativeProcess.pid)+".tmp");
    if(fs.existsSync(dest)&&(!fs.lstatSync(dest).isFile()||fs.lstatSync(dest).isSymbolicLink()))return;
    fs.writeFileSync(tmp,JSON.stringify({schema:"ia-hybrid-startup-v2",build:BUILD,stage:code,protocol:location.protocol})+"\n",{encoding:"utf8",flag:"wx"});
    try{fs.renameSync(tmp,dest);}finally{if(fs.existsSync(tmp))fs.unlinkSync(tmp);}
   }catch(_){}
  }
 }
 function fail(code){failure=code;active=false;trace(code);paint();}
 paint();
 window.addEventListener("keydown",e=>{
  if(e.code==="F10"&&!e.repeat&&!(e.target&&typeof e.target.closest==="function"&&e.target.closest("input,textarea,[contenteditable]"))){display.toggle();paint();}
  if(e.code==="Escape"&&titleGate&&titleGate.view()&&!e.repeat){e.preventDefault();e.stopImmediatePropagation();titleGate.finish();}
 });
 const native=typeof nw!=="undefined"?nw:window.nw;
 if(!native||typeof native.require!=="function"){fail("IA_HYBRID_NW_NO_DISPONIBLE");return;}
 const nativeProcess=typeof process!=="undefined"?process:native.process;
 let root,side,worker,crypto,cp,http,url,NodeBuffer,session,bridge;
 try{
  fs=native.require("fs");path=native.require("path");crypto=native.require("crypto");cp=native.require("child_process");http=native.require("http");url=native.require("url");NodeBuffer=native.require("buffer").Buffer;
  if(!nativeProcess||!nativeProcess.versions||!nativeProcess.versions.nw)throw Error("IA_HYBRID_NW_NO_DISPONIBLE");
  root=fs.realpathSync(path.dirname(nativeProcess.execPath));
  side=path.join(root,"IA Traductora");local=path.join(side,".local","Rpg");
  if(!localOrigin(location,native,typeof chrome!=="undefined"?chrome:null,path.join(root,"www","index.html"),fs,path,url))throw Error("IA_HYBRID_ORIGEN_NO_VERIFICADO");
  // The manifest read from disk must identify the same local application.
  const meta=JSON.parse(fs.readFileSync(path.join(root,"package.json"),"utf8"));
  if(String(meta.main||"").replace(/^\.\//,"")!=="www/index.html"||meta.name!==native.App.manifest.name)throw Error("IA_HYBRID_MANIFEST_NO_VERIFICADO");
  for(const p of [side,path.join(side,".local"),local]){
   const st=fs.lstatSync(p);
   if(!st.isDirectory()||st.isSymbolicLink()||fs.realpathSync(p).toLowerCase()!==path.resolve(p).toLowerCase())throw Error("IA_HYBRID_RUTA_NO_VERIFICADA");
  }
  worker=path.join(local,"engine","IATraductora.exe");
  session=crypto.randomBytes(16).toString("hex");bridge=path.join(local,"hybrid-"+session+".json");diag=path.join(local,"hybrid-"+session+".startup.json");
  trace("IA_HYBRID_ORIGEN_LISTO");
 }catch(e){
  // Do not write a diagnostic until the local app and sidecar are verified.
  local=null;
  fail(typeof e.message==="string"&&/^IA_HYBRID_[A-Z0-9_]+$/.test(e.message)?e.message:"IA_HYBRID_INICIALIZACION_FALLIDA");return;
 }
 function ordinary(p,limit){const st=fs.lstatSync(p);return st.isFile()&&!st.isSymbolicLink()&&st.size>0&&st.size<=limit&&fs.realpathSync(p).toLowerCase()===path.resolve(p).toLowerCase();}
 function record(p,limit){if(!ordinary(p,limit))throw Error("IA_HYBRID_FILE");return JSON.parse(fs.readFileSync(p,"utf8"));}
 function digest(p){return new Promise((resolve,reject)=>{const h=crypto.createHash("sha256"),s=fs.createReadStream(p);s.on("data",b=>h.update(b));s.on("end",()=>resolve(h.digest("hex")));s.on("error",reject);});}
 function workerCode(){try{const d=record(diag,4096);if(typeof d.code==="string"&&/^IA_[A-Z0-9_]{1,90}$/.test(d.code))return d.code;}catch(_){}return "";}
 async function launch(){
  if(started)return;started=true;
  try{
   if(fs.existsSync(path.join(side,"install","hybrid","adapter-update-v2.json")))throw Error("IA_HYBRID_ACTUALIZACION_PENDIENTE");
   const receipt=record(path.join(side,"install","hybrid","receipt.json"),4096),owner=record(path.join(side,"owner-v1.json"),4096);
   if(receipt.schema!=="ia-rpg-hybrid-v1"||receipt.build!==BUILD||owner.schema!=="ia-traductora-owner-v1"||receipt.worker_sha256!==owner.worker_sha256||!/^[a-f0-9]{64}$/.test(receipt.worker_sha256)||!ordinary(worker,450*1024*1024)||await digest(worker)!==receipt.worker_sha256)throw Error("IA_HYBRID_OWNER");
   trace("IA_HYBRID_MOTOR_VERIFICADO");
   if(stopped)return;
   child=cp.spawn(worker,["--game-root",root,"--parent-pid",String(nativeProcess.pid),"--rpg-hybrid-session",session,"--diagnostic-file",diag],{cwd:root,windowsHide:true,stdio:"ignore"});
   trace("IA_HYBRID_MOTOR_INICIADO");
   child.on("error",()=>{descriptor=null;fail("IA_HYBRID_NO_SE_PUDO_INICIAR_MOTOR");});
   child.on("exit",()=>{descriptor=null;if(!stopped)fail(workerCode()||"IA_HYBRID_MOTOR_FINALIZADO");});
  }catch(e){fail(typeof e.message==="string"&&/^IA_HYBRID_[A-Z0-9_]+$/.test(e.message)?e.message:"IA_HYBRID_VERIFICACION_FALLIDA");}
 }
 function readBridge(){try{const d=record(bridge,4096);if(d.schema==="ia-traductora-bridge-v1"&&d.session===session&&d.parent_pid===nativeProcess.pid&&Number.isInteger(d.port)&&d.port>0&&d.port<65536&&/^[a-f0-9]{64}$/.test(d.token))return d;}catch(_){}return null;}
 function playerName(){try{return typeof HERO_NAME==="function"?HERO_NAME():(typeof ST!=="undefined"&&ST&&ST.name);}catch(_){return null;}}
 function privateText(raw){const name=playerName();return typeof name==="string"&&!!name.trim()&&raw.includes(name); }
 function request(endpoint,body,timeout){
  descriptor=descriptor||readBridge();
  if(!descriptor)return Promise.reject(Error("IA_HYBRID_WAIT"));
  const d=descriptor;
  return new Promise((resolve,reject)=>{
   const payload=body===undefined?null:NodeBuffer.from(JSON.stringify(body),"utf8");
   const headers={"X-IA-Token":d.token};if(payload){headers["Content-Type"]="application/json";headers["Content-Length"]=payload.length;}
   const req=http.request({host:"127.0.0.1",port:d.port,path:endpoint,method:payload?"POST":"GET",headers},res=>{
    let size=0,parts=[];res.on("data",b=>{size+=b.length;if(size>65536){req.destroy();reject(Error("IA_HYBRID_RESPONSE"));}else parts.push(b);});
    res.on("end",()=>{try{if(res.statusCode!==200)throw Error("IA_HYBRID_HTTP");resolve(JSON.parse(NodeBuffer.concat(parts).toString("utf8")));}catch(e){reject(e);}});
   });
   req.setTimeout(timeout,()=>req.destroy(Error("IA_HYBRID_TIMEOUT")));req.on("error",reject);req.end(payload||undefined);
  });
 }
 function translate(keys){return request("/translate_batch",{source:"ja",target:"es",texts:keys},30000).then(v=>v.results);}
 eng=createEngine({root:ui,Observer:MutationObserver,setTimeout:window.setTimeout.bind(window),now:Date.now,translate,privateText,playerName,ready:()=>!failure&&!!(descriptor=descriptor||readBridge())});
 function prepareInitial(){
  const id=typeof START_STORY==="string"?START_STORY:null;
  eng.prime(initialStoryTexts(window.GAME_DATA,id));
 }
 function installGate(){
  if(titleGate||!window.TITLE)return;
  titleGate=installTitleGate(window.TITLE,{
   now:Date.now,prepare:prepareInitial,progress:()=>eng.initialProgress(),
   ready:()=>{const p=eng.initialProgress();return active&&p.complete;},
   failed:()=>!!failure,
   overlayOpen:()=>!!(window.OVL&&window.OVL.openId),changed:paint
  });
 }
 function heartbeat(){
  if(stopped)return;
  if(!nativeMessage&&window.UI)nativeMessage=installNativeMessage(window.UI,document,eng,()=>upcomingStoryTexts(window.STORY));
  installGate();if(titleGate)titleGate.tick();
  descriptor=readBridge();
  if(descriptor&&!checking&&Date.now()-lastStatus>=1500&&!failure){
   checking=true;lastStatus=Date.now();
   request("/status",undefined,2500).then(s=>{
    if(s.schema!=="ia-traductora-bridge-v1"||s.active!==true)throw Error("IA_HYBRID_STATUS");
    if(!active)trace("IA_HYBRID_OPUS_ACTIVO");active=true;
   }).catch(()=>{active=false;}).finally(()=>{checking=false;paint();});
  }else if(!descriptor)active=false;
  if(Date.now()-lastScan>=1500){lastScan=Date.now();eng.retryVisible();}
  paint();
 }
 launch();eng.start();prepareInitial();installGate();heartbeat();
 const tick=setInterval(heartbeat,250);
 window.addEventListener("beforeunload",()=>{stopped=true;clearInterval(tick);if(titleGate)titleGate.dispose();if(nativeMessage)nativeMessage.dispose();eng.stop();});
}
if(document.body&&document.getElementById("uiLayer"))boot();
else document.addEventListener("DOMContentLoaded",boot,{once:true});
})();
