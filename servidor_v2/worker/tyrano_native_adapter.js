/* Native Tyrano adapter V6. ES5 for NW.js 0.12 / Chromium 41.
   No fetch, external page, save APIs, event target changes or text overlay. */
(function(){
"use strict";
if(window.__iaNativeTyrano)return;
var memo=Object.create(null),pending=Object.create(null),requests=[],waiting=Object.create(null),images=Object.create(null);
var hooks=0,applied=0,fallback=0,info={},drawTimer=null,lastGame=null;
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
function lateReplace(kag,tag,source,translated,scenario,index){
 if(!valid(translated,source))return;
 try{
  var stat=kag.stat||{},ftag=kag.ftag;
  if(!ftag||stat.current_scenario!==scenario)return;
  // Only replace an exact visible text node. Never flatten markup or
  // existing choice event handlers, animation spans, or speaker names.
  // For dialogue require the same command (or immediately following wait).
  if(tag==="text"&&(ftag.current_order_index<index||ftag.current_order_index>index+1))return;
  var selector=tag==="text"?".message_inner":tag==="glink"?".glink_button":tag==="button"?".button":".layer_free";
  var roots=document.querySelectorAll(selector);
  for(var i=0;i<roots.length;i++){
   var root=roots[i];
   if(!root.getClientRects().length)continue;
   var walker=document.createTreeWalker(root,4,null,false),node;
   while((node=walker.nextNode())){
    if(node.nodeValue.trim()===source){node.nodeValue=node.nodeValue.replace(source,translated);applied++;}
   }
  }
 }catch(e){}
}
function install(kag){
 if(!kag||!kag.ftag||!kag.ftag.master_tag)return;
 lastGame=kag;
 var fields={text:"val",glink:"text",button:"text",ptext:"text"};
 for(var tag in fields)(function(tag,field){
  var obj=kag.ftag.master_tag[tag];if(!obj||typeof obj.start!=="function"||obj.start.__iaTyranoNative)return;
  var original=obj.start;
  function wrapped(pm){
   var self=this,args=Array.prototype.slice.call(arguments),stat=kag.stat||{},ftag=kag.ftag;
   if(!pm||stat.is_script===true||stat.is_script==="true")return original.apply(self,args);
   var raw=pm[field];if(typeof raw!=="string")return original.apply(self,args);
   var s=raw.trim(),l=lang(s);if(!l)return original.apply(self,args);
   var k=key(l,s),index=ftag.current_order_index,scenario=stat.current_scenario;
   function draw(t){
    if(valid(t,s)){
     var copy={};for(var x in pm)if(Object.prototype.hasOwnProperty.call(pm,x))copy[x]=pm[x];
     copy[field]=raw.replace(s,function(){return t;});args[0]=copy;applied++;
    }else fallback++;
    if(tag==="text")nativeFit(kag);
    // Exactly one native invocation. No replay, scenario jumps or invented UI.
    return original.apply(self,args);
   }
   if(Object.prototype.hasOwnProperty.call(memo,k))return draw(memo[k]);
   var finished=false, timer=null;
   function resume(t){
    if(finished){lateReplace(kag,tag,s,t,scenario,index);return;}
    finished=true;if(timer!==null)clearTimeout(timer);
    if(kag.ftag!==ftag||ftag.current_order_index!==index||(kag.stat||{}).current_scenario!==scenario)return;
    draw(t);
   }
   // A short bounded demand window, not an artificial pause at launch.
   // On a miss, let the original game continue. Late replacement is only
   // possible on an exact visible native text node.
   timer=setTimeout(function(){resume(null);},tag==="glink"||tag==="button"?850:600);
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
 }catch(e){}
}
function scheduleImages(){if(drawTimer===null)drawTimer=setTimeout(refreshImages,30);}
function receiveImages(map){for(var k in map)if(Object.prototype.hasOwnProperty.call(map,k)&&/^data:image\/(png|webp);base64,/.test(map[k]))images[k]=map[k];scheduleImages();}
function debug(){
 if(!document.body)return;
 var box=document.getElementById("ia-native-tyrano-f10");if(box)return;
 box=document.createElement("pre");box.id="ia-native-tyrano-f10";box.style.cssText="position:fixed;top:6px;right:6px;z-index:2147483647;background:rgba(30,20,47,.92);color:#e8dcf5;border-left:3px solid #9b65d0;font:12px Arial;padding:8px;margin:0;pointer-events:none;display:none;";
 document.body.appendChild(box);
 window.addEventListener("keydown",function(e){if(e.keyCode===121&&!e.repeat){e.preventDefault();box.style.display=box.style.display==="none"?"block":"none";update(info);}},true);
 if(window.MutationObserver){
  var observer=new MutationObserver(function(records){
   for(var i=0;i<records.length;i++)if(records[i].type==="childList"||records[i].attributeName==="src"){scheduleImages();break;}
  });
  observer.observe(document.body,{subtree:true,childList:true,attributes:true,attributeFilter:["src"]});
 }
}
function update(v){
 info=v||{};
 var box=document.getElementById("ia-native-tyrano-f10");
 if(box)box.textContent="IA Traductora | TYRANO | F10\nV6 · EXE ORIGINAL · "+(info.profile||"nativo")+"\nConexión: "+(hooks?"activa":"esperando etiquetas")+" · Hooks "+hooks+"\nCatálogo "+(info.catalog||0)+" · Opciones "+(info.choices||0)+"\nOPUS "+(info.ready||0)+" · Aplicados "+applied+" · Originales "+fallback+"\nGráficos "+(info.ui||0)+"/"+(info.ui_candidates||0)+"\nSin copias del juego · sin cuadros externos";
}
window.__iaNativeTyrano={
 drain:function(){find();debug();return {requests:requests.splice(0,40),hooks:hooks,applied:applied};},
 receive:receive,images:receiveImages,status:update
};
find();
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",debug,false);else debug();
setInterval(function(){find();debug();},300);
})();
