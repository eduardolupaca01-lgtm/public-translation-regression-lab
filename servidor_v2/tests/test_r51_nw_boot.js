"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path"),url=require("node:url"),vm=require("node:vm");
const {localOrigin,createStartupUI,installTitleGate,initialStoryTexts}=require("../cmd/servidor/hybrid_adapter.js");
const native={App:{manifest:{main:"www/index.html",name:"neutral-fixture"}}};
const chrome={runtime:{id:"abcdefghijk",getURL:p=>"chrome-extension://abcdefghijk/"+p}};
const loc=(href)=>new URL(href);
assert.ok(localOrigin(loc("chrome-extension://abcdefghijk/www/index.html"),native,chrome,"ignored",fs,path,url));
for(const value of ["chrome-extension://other/www/index.html","chrome-extension://abcdefghijk/www/other.html","https://example.com/www/index.html"])
 assert.equal(localOrigin(loc(value),native,chrome,"ignored",fs,path,url),false);
const existing=path.join(__dirname,"test_r51_nw_boot.js");
assert.ok(localOrigin(loc(url.pathToFileURL(existing).href),native,chrome,existing,fs,path,url));
// The real NW diagnostic returned a file URL in the native manifest.
// Check it against the actual installed entry point, not a string alias.
const absoluteNative={App:{manifest:{main:url.pathToFileURL(existing).href,name:"neutral-fixture"}}};
assert.ok(localOrigin(loc("chrome-extension://abcdefghijk/www/index.html"),absoluteNative,chrome,existing,fs,path,url));
assert.ok(localOrigin(loc(url.pathToFileURL(existing).href),absoluteNative,chrome,existing,fs,path,url));
assert.equal(localOrigin(loc("chrome-extension://other/www/index.html"),absoluteNative,chrome,existing,fs,path,url),false);
assert.equal(localOrigin(loc("https://example.com/www/index.html"),absoluteNative,chrome,existing,fs,path,url),false);
assert.equal(localOrigin(loc("chrome-extension://abcdefghijk/www/other.html"),absoluteNative,chrome,existing,fs,path,url),false);
assert.equal(localOrigin(loc("chrome-extension://abcdefghijk/www/index.html"),absoluteNative,chrome,path.join(__dirname,"test_r51_hybrid.js"),fs,path,url),false);
assert.equal(localOrigin(loc("chrome-extension://abcdefghijk/www/index.html"),{App:{manifest:{main:"https://example.com/www/index.html"}}},chrome,existing,fs,path,url),false);
let now=1000;const elements=[];
const doc={body:{appendChild:e=>elements.push(e)},createElement:()=>({style:{},setAttribute(){},hidden:false,textContent:""})};
const d=createStartupUI(doc,()=>now);
d.paint({phase:"Iniciando"});
assert.ok(d.badge.style.cssText.includes("left:10px"));
assert.equal(d.panel.hidden,true,"no countdown at game boot");
assert.equal(d.panel.textContent,"");
let go=false,overlay=false,ready=false,failed=false,changed=0,prepare=0;
const node={classList:{contains:k=>k==="go"&&go}},calls=[];
const title={visible:true,el:()=>node,act(...args){calls.push([this,...args]);}};
const g=installTitleGate(title,{now:()=>now,prepare(){prepare++;},progress:()=>({ready:1,total:3,failed:0}),ready:()=>ready,failed:()=>failed,overlayOpen:()=>overlay,changed(){changed++;}});
title.act("new");assert.equal(calls.length,1,"animation skip remains native");assert.equal(g.view(),null);
go=true;
title.act("config");assert.equal(calls.length,2);assert.equal(g.view(),null);
title.act("new","arg");assert.equal(calls.length,2);assert.equal(prepare,1);
d.paint({gate:g.view(),phase:"Motor"});assert.ok(d.panel.textContent.includes("25 s"));assert.equal(d.panel.hidden,false);
now+=5000;g.tick();assert.equal(calls.length,2);d.paint({gate:g.view()});assert.ok(d.panel.textContent.includes("20 s"));
title.act("new");assert.equal(calls.length,3);assert.deepEqual(calls[2],[title,"new","arg"]);assert.equal(g.view(),null);
g.tick();assert.equal(calls.length,3,"skip cannot replay callback");
title.act("new");now+=24999;g.tick();assert.equal(calls.length,3);
now++;g.tick();assert.equal(calls.length,4);assert.equal(g.view(),null);
title.act("new");ready=true;g.tick();assert.equal(calls.length,5,"release early on initial texts ready");
title.act("new");assert.equal(calls.length,6,"warm initial text does not add unnecessary delay");
ready=false;title.act("new");title.act("continue");assert.equal(calls.length,7);assert.equal(calls[6][1],"continue");now+=26000;g.tick();assert.equal(calls.length,7);
title.act("new");title.visible=false;g.tick();assert.equal(g.view(),null);assert.equal(calls.length,7,"no stale launch");
title.visible=true;title.act("new");overlay=true;g.tick();assert.equal(calls.length,7);overlay=false;
title.act("new");failed=true;g.tick();assert.equal(calls.length,8,"failed worker must not trap player");
d.paint({active:true});assert.equal(d.panel.hidden,true);
d.toggle();d.paint({error:"IA_HYBRID_OWNER"});assert.ok(d.panel.textContent.includes("IA_HYBRID_OWNER"));d.toggle();
g.dispose();
assert.deepEqual(initialStoryTexts({"data/story_intro.json":{nodes:[
 {op:"say",text:"こんにちは。",who:"名前"},
 {op:"bg",text:"内部設定"},
 {op:"say",text:"明日は晴れます。"},
 {op:"choice",options:[]},
 {op:"say",text:"後の文章です。"}]}},"intro"),["こんにちは。","明日は晴れます。"]);
// Execute the actual browser entrypoint, not the CommonJS export, on the
// origin which R51 previously discarded. A missing NW API must be visible.
const source=fs.readFileSync(path.join(__dirname,"../cmd/servidor/hybrid_adapter.js"),"utf8");
const appended=[];
const browserDoc={body:{appendChild:e=>appended.push(e)},getElementById:id=>id==="uiLayer"?{}:null,createElement:()=>({style:{},setAttribute(){},hidden:false,textContent:""})};
const w={addEventListener(){}};w.top=w;
vm.runInNewContext(source,{window:w,document:browserDoc,location:loc("chrome-extension://abcdefghijk/www/index.html"),URL,Date});
assert.equal(appended.length,2,"actual entrypoint did not create indicator and startup panel");
assert.ok(appended[0].textContent.includes("Error de arranque"));
assert.equal(appended[1].hidden,true,"error is shown in badge; F10 exposes detail, not an unsolicited preparation panel");
console.log("R51_FIX4_NW_FILE_MANIFEST_EXTENSION_ORIGIN_TITLE_GATE_PASS");
