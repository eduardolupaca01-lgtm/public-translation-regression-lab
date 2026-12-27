/* Native Tyrano adapter V8. ES5 for NW.js 0.12 / Chromium 41.
   No fetch, external page, save APIs, event target changes or text overlay. */
(function(){
"use strict";
if(window.__iaNativeTyrano)return;
var memo=Object.create(null),pending=Object.create(null),requests=[],waiting=Object.create(null),images=Object.create(null);
var hooks=0,applied=0,fallback=0,refreshed=0,info={},drawTimer=null,lastGame=null,expanded=false,dialogSerial=0,voiceMode=false,nameDepth=0,voiceApplied=0,voiceRefreshed=0;
function lang(s){
 if(typeof s!=="string"||s.length<1||s.length>1800||/^\s*[&%]/.test(s)||/[<>\[\]{}\\\x00]/.test(s)||/https?:\/\/|file:|data:|\.ks\b/i.test(s))return null;
 if(/[\u3040-\u30ff\u3400-\u9fff]/.test(s))return "ja";
 return /[A-Za-z]/.test(s)?"en":null;
}
function key(l,s){return l+"\u0000"+s;}
function valid(t,s){return typeof t==="string"&&t.trim()&&t!==s&&t.length<=4000&&!/[<>\[\]{}\\\x00-\x08\x0b-\x1f]/.test(t);}
function request(l,s,cb){
 var k=key(l,s);
 if(Object.prototype.hasOwnProperty.call(memo,k)){if(cb)cb(memo[k]);return;}
 if(cb)(waiting[k]||(waiting[k]=[])).push(cb);
 if(!pending[k]){pending[k]=true;requests.push([l,s]);}
}
function receive(rows){
 for(var i=0;i<rows.length;i++){
  var r=rows[i],k=key(r[0],r[1]),t=valid(r[2],r[1])?r[2]:null;
  memo[k]=t;delete pending[k];
  var arr=waiting[k];delete waiting[k];
  if(arr)for(var j=0;j<arr.length;j++)try{arr[j](t);}catch(e){}
 }
}
function nativeFit(kag){
 // Do not modify the original window, game stage, character frame or menus.
 // Only the message paragraph may wrap within its existing dialog layer.
 try{
  var nodes=document.querySelectorAll(".message_inner p");
  for(var z=0;z<nodes.length;z++){
   var el=nodes[z];
   el.style.overflowWrap="break-word";el.style.wordWrap="break-word";el.style.maxWidth="100%";
  }
 }catch(e){}
}
function voiceText(s){return voiceMode&&/^[^「」『』\r\n]{0,48}(?:「[^「」『』\r\n]+」|『[^「」『』\r\n]+』)$/.test(s);}
function refreshGlyphRun(root,source,translated){
 // The verified voice profile renders one leaf span per character in
 // the last native group. After the typewriter finishes, replace ONLY
 // that exact group while preserving its container, visual style and
 // all audio/choice elements. No HTML, no overlay and no second render.
 if(!voiceText(source))return false;
 var group=root.lastElementChild;
 if(!group||group.tagName!=="SPAN"||group.textContent.trim()!==source||!group.children.length)return false;
 var children=group.children,original=[],i;
 for(i=0;i<children.length;i++){
  var el=children[i];
  if(el.tagName!=="SPAN"||el.children.length||el.id||el.className||el.textContent.length!==1||!el.style.opacity)return false;
  original.push(el);
 }
 if(original.length!==group.textContent.length)return false;
 var raw=group.textContent,left=raw.length-raw.replace(/^\s+/,"").length,right=raw.replace(/\s+$/,"").length;
 var replacement=raw.slice(0,left)+translated+raw.slice(right);
 // The source group is already complete. Reuse its glyph spans first;
 // clone only the native leaf style for additional characters.
 for(i=0;i<replacement.length;i++){
  var glyph=original[i];
  if(!glyph){glyph=original[original.length-1].cloneNode(false);group.appendChild(glyph);}
  glyph.textContent=replacement.charAt(i);
  glyph.style.opacity="1";glyph.style.visibility="visible";glyph.style.animation="";
 }
 for(i=replacement.length;i<original.length;i++)original[i].textContent="";
 return true;
}
function lateReplace(kag,tag,source,translated,scenario,index,serial){
 if(!valid(translated,source))return;
 var deadline=Date.now()+20000;
 function attempt(){
  try{
   var stat=kag.stat||{},ftag=kag.ftag;
   if(!ftag||stat.current_scenario!==scenario)return;
   if(tag==="text"){
    if(serial!==dialogSerial||ftag.current_order_index<index)return;
    // Tyrano's typewriter rewrites current_span on every tick. Wait for the
    // actual native animation to finish; do not replay a command or reset it.
    if(stat.is_adding_text===true||stat.is_adding_text==="true"){
     if(Date.now()<deadline)setTimeout(attempt,100);
     return;
    }
   }
   var selector=tag==="text"?".message_inner .current_span":tag==="glink"?".glink_button":tag==="button"?".button":".layer_free";
   var roots=document.querySelectorAll(selector);
   for(var i=roots.length-1;i>=0;i--){
    var root=roots[i];if(!root.getClientRects().length)continue;
    if(tag==="text"&&voiceText(source)&&refreshGlyphRun(root,source,translated)){
     voiceRefreshed++;refreshed++;voiceApplied++;applied++;nativeFit(kag);update(info);return;
    }
    // Never overwrite a newer message, names, graphic buttons, or markup.
    // Native spans may include prior fragments. Replace only this exact
    // suffix in the last visible span, keeping every original element.
    var walker=document.createTreeWalker(root,4,null,false),node,nodes=[],all="";
    while((node=walker.nextNode())){nodes.push(node);all+=node.nodeValue;}
    var trimmed=all.replace(/\s+$/,""),at=trimmed.length-source.length;
    if(at<0||trimmed.slice(at)!==source||(!tag.match(/^text$/)&&trimmed.trim()!==source))continue;
    var cum=0,first=-1,last=-1,offset=0,endOffset=0;
    for(var n=0;n<nodes.length;n++){
     var len=nodes[n].nodeValue.length;
     if(first<0&&at<cum+len){first=n;offset=at-cum;}
     if(at+source.length<=cum+len){last=n;endOffset=at+source.length-cum;break;}
     cum+=len;
    }
    if(first<0||last<first)continue;
    // Only one native style run. If rich markup spans multiple independently
    // styled children, don't flatten it or change any of its handlers.
    var parent=nodes[first].parentNode;
    for(n=first;n<=last;n++)if(nodes[n].parentNode!==parent){parent=null;break;}
    if(!parent)continue;
    if(first===last)nodes[first].nodeValue=nodes[first].nodeValue.slice(0,offset)+translated+nodes[first].nodeValue.slice(endOffset);
    else{
     nodes[first].nodeValue=nodes[first].nodeValue.slice(0,offset)+translated;
     for(n=first+1;n<last;n++)nodes[n].nodeValue="";
     nodes[last].nodeValue=nodes[last].nodeValue.slice(endOffset);
    }
    refreshed++;applied++;if(tag==="text"&&voiceText(source)){voiceRefreshed++;voiceApplied++;}nativeFit(kag);update(info);return;
   }
   if(tag==="text"&&serial===dialogSerial&&Date.now()<deadline&&stat.current_message_str===source)setTimeout(attempt,120);
  }catch(e){}
 }
 attempt();
}
function install(kag){
 if(!kag||!kag.ftag||!kag.ftag.master_tag)return;
 lastGame=kag;
 // This export emits player-name expressions as independent native text
 // tags. Preserve the player's exact value (including custom names);
 // only the supported, literal sf.name expression is exempted.
 if(voiceMode){
  var emb=kag.ftag.master_tag.emb;
  if(emb&&typeof emb.start==="function"&&!emb.start.__iaVoiceName){
   var baseEmb=emb.start;
   var wrapEmb=function(pm){
    if(!pm||typeof pm.exp!=="string"||pm.exp.trim()!=="sf.name")return baseEmb.apply(this,arguments);
    nameDepth++;try{return baseEmb.apply(this,arguments);}finally{nameDepth--;}
   };
   wrapEmb.__iaVoiceName=true;emb.start=wrapEmb;hooks++;
  }
 }
 var fields={text:"val",glink:"text",button:"text",ptext:"text"};
 for(var tag in fields)(function(tag,field){
  var obj=kag.ftag.master_tag[tag];if(!obj||typeof obj.start!=="function"||obj.start.__iaTyranoNative)return;
  var original=obj.start;
  function wrapped(pm){
   var self=this,args=Array.prototype.slice.call(arguments),stat=kag.stat||{},ftag=kag.ftag;
   if(!pm||stat.is_script===true||stat.is_script==="true")return original.apply(self,args);
   var serial=tag==="text"?++dialogSerial:dialogSerial;
   if(tag==="text"&&voiceMode&&nameDepth)return original.apply(self,args);
   var raw=pm[field];if(typeof raw!=="string")return original.apply(self,args);
   var s=raw.trim(),l=lang(s);if(!l)return original.apply(self,args);
   var k=key(l,s),index=ftag.current_order_index,scenario=stat.current_scenario;
   function draw(t){
    if(valid(t,s)){
     var copy={};for(var x in pm)if(Object.prototype.hasOwnProperty.call(pm,x))copy[x]=pm[x];
     copy[field]=raw.replace(s,function(){return t;});args[0]=copy;applied++;if(tag==="text"&&voiceText(s))voiceApplied++;
    }else fallback++;
    if(tag==="text")nativeFit(kag);
    // Exactly one native invocation. No replay, scenario jumps or invented UI.
    return original.apply(self,args);
   }
   if(Object.prototype.hasOwnProperty.call(memo,k))return draw(memo[k]);
   var finished=false, timer=null;
   function resume(t){
    if(finished){lateReplace(kag,tag,s,t,scenario,index,serial);return;}
    finished=true;if(timer!==null)clearTimeout(timer);
    if(kag.ftag!==ftag||ftag.current_order_index!==index||(kag.stat||{}).current_scenario!==scenario)return;
    draw(t);
   }
   // A short bounded demand window, not an artificial pause at launch.
   // On a miss, let the original game continue. Late replacement is only
   // possible on an exact visible native text node.
   timer=setTimeout(function(){resume(null);},tag==="glink"||tag==="button"?850:voiceText(s)?220:600);
   request(l,s,resume);
  }
  wrapped.__iaTyranoNative=true;obj.start=wrapped;hooks++;
 })(tag,fields[tag]);
}
function find(){
 try{var engine=window.TYRANO||window.tyrano;if(engine)install(engine.kag||(engine.plugin&&engine.plugin.kag));}catch(e){}
}
function pathOf(src){
 if(!src||/^data:|^blob:/i.test(src))return null;
 try{
  var a=document.createElement("a");a.href=src;
  var p=decodeURIComponent(a.pathname).replace(/\\/g,"/");
  var matches=["/data/image/","/tyrano/images/system/","/data/others/plugin/"];
  for(var i=0;i<matches.length;i++){var at=p.lastIndexOf(matches[i]);if(at>=0)return p.slice(at+1);}
  var r=src.replace(/^\.\//,"");return images[r]?r:null;
 }catch(e){return null;}
}
function refreshImages(){
 drawTimer=null;
 try{
  var list=document.querySelectorAll("img");
  for(var i=0;i<list.length;i++){
   var el=list[i],src=el.getAttribute("src"),p=pathOf(src);
   if(p&&images[p]&&src!==images[p]){
    // Same element, dimensions, click/hover handlers. The translated
    // asset replaces only its resource URL; no new box or overlay.
    el.setAttribute("src",images[p]);
   }
  }
  var bg=document.querySelectorAll('[style*="background"]');
  for(i=0;i<bg.length;i++){
   var v=bg[i].style.backgroundImage,m=/^url\(["']?(.*?)["']?\)$/.exec(v||"");
   if(!m)continue;
   p=pathOf(m[1]);if(p&&images[p]&&m[1]!==images[p])bg[i].style.backgroundImage='url("'+images[p]+'")';
  }
 }catch(e){}
}
function scheduleImages(){if(drawTimer===null)drawTimer=setTimeout(refreshImages,30);}
function receiveImages(map){for(var k in map)if(Object.prototype.hasOwnProperty.call(map,k)&&/^data:image\/(png|webp);base64,/.test(map[k]))images[k]=map[k];scheduleImages();}
function debug(){
 if(!document.body)return;
 var box=document.getElementById("ia-native-tyrano-f10");if(box)return;
 box=document.createElement("pre");box.id="ia-native-tyrano-f10";box.style.cssText="position:fixed;top:6px;right:6px;z-index:2147483647;background:rgba(30,20,47,.92);color:#e8dcf5;border-left:3px solid #9b65d0;font:12px Arial;padding:8px;margin:0;pointer-events:none;display:block;white-space:pre-wrap;max-width:90vw;";
 document.body.appendChild(box);update(info);
 window.addEventListener("keydown",function(e){if(e.keyCode===121&&!e.repeat){e.preventDefault();expanded=!expanded;update(info);}},true);
 if(window.MutationObserver){
  var observer=new MutationObserver(function(records){
   for(var i=0;i<records.length;i++)if(records[i].type==="childList"||records[i].attributeName==="src"||records[i].attributeName==="style"){scheduleImages();break;}
  });
  observer.observe(document.body,{subtree:true,childList:true,attributes:true,attributeFilter:["src","style"]});
 }
}
function update(v){
 info=v||{};
 var box=document.getElementById("ia-native-tyrano-f10");
 if(box){
  box.style.padding=expanded?"8px":"4px 8px";
  box.textContent="IA Traductora | TYRANO | F10"+(expanded?
   "\nV8 · EXE ORIGINAL · "+(info.profile||"nativo")+"\nConexión: "+(hooks?"activa":"esperando etiquetas")+" · Hooks "+hooks+
   "\nCatálogo "+(info.catalog||0)+" · Opciones "+(info.choices||0)+
   "\nOPUS "+(info.ready||0)+" · Aplicados "+applied+" · Refrescos "+refreshed+
   "\nOriginales "+fallback+" · Prioridad "+(info.live||0)+
   "\nGráficos "+(info.ui||0)+"/"+(info.ui_candidates||0)+" · Revisados "+(info.ui_processed||0)+
   "\nOCR "+(info.ui_ocr||"preparando")+" · Errores "+(info.ui_error||0)+
   (voiceMode?"\nVoz nativa "+(info.voice_catalog||0)+" · Aplicados "+voiceApplied+" · Refrescos "+voiceRefreshed:"")+
   "\nOmitidos por seguridad "+(info.ui_skipped||0)+(info.prepare_error?"\nPreparación: "+info.prepare_error:"")+
   "\nSin copias del juego · sin cuadros externos":"");
 }
}
window.__iaNativeTyrano={
 drain:function(){find();debug();return {requests:requests.splice(0,40),hooks:hooks,applied:applied,refreshed:refreshed,voice_applied:voiceApplied,voice_refreshed:voiceRefreshed};},
 configure:function(enabled){voiceMode=enabled===true;find();update(info);},
 receive:receive,images:receiveImages,status:update
};
find();
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",debug,false);else debug();
setInterval(function(){find();debug();},300);
})();
