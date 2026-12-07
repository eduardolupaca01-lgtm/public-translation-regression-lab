"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path"),url=require("node:url"),vm=require("node:vm");
const {localOrigin,createStartupUI}=require("../cmd/servidor/hybrid_adapter.js");
const native={App:{manifest:{main:"www/index.html",name:"neutral-fixture"}}};
const chrome={runtime:{id:"abcdefghijk",getURL:p=>"chrome-extension://abcdefghijk/"+p}};
const loc=(href)=>new URL(href);
assert.ok(localOrigin(loc("chrome-extension://abcdefghijk/www/index.html"),native,chrome,"ignored",fs,path,url));
for(const value of ["chrome-extension://other/www/index.html","chrome-extension://abcdefghijk/www/other.html","https://example.com/www/index.html"])
 assert.equal(localOrigin(loc(value),native,chrome,"ignored",fs,path,url),false);
const existing=path.join(__dirname,"test_r51_nw_boot.js");
assert.ok(localOrigin(loc(url.pathToFileURL(existing).href),native,chrome,existing,fs,path,url));
let now=1000;const elements=[];
const doc={body:{appendChild:e=>elements.push(e)},createElement:()=>({style:{},setAttribute(){},hidden:false,textContent:""})};
const d=createStartupUI(doc,()=>now);d.paint({phase:"Iniciando"});
assert.ok(d.badge.style.cssText.includes("left:10px"));assert.ok(d.panel.textContent.includes("25 s"));
now+=5000;d.paint({phase:"Motor"});assert.ok(d.panel.textContent.includes("20 s"));
d.paint({active:true,shown:2});assert.ok(d.badge.textContent.includes("OPUS activo"));
now+=2000;d.paint({active:true,shown:2});assert.equal(d.panel.hidden,true);
d.toggle();d.paint({active:true,shown:2});assert.equal(d.panel.hidden,false);
now+=30000;d.paint({error:"IA_HYBRID_OWNER"});assert.ok(d.panel.textContent.includes("IA_HYBRID_OWNER"));
// Execute the actual browser entrypoint, not the CommonJS export, on the
// origin which R51 previously discarded. A missing NW API must be visible.
const source=fs.readFileSync(path.join(__dirname,"../cmd/servidor/hybrid_adapter.js"),"utf8");
const appended=[];
const browserDoc={body:{appendChild:e=>appended.push(e)},getElementById:id=>id==="uiLayer"?{}:null,createElement:()=>({style:{},setAttribute(){},hidden:false,textContent:""})};
const w={addEventListener(){}};w.top=w;
vm.runInNewContext(source,{window:w,document:browserDoc,location:loc("chrome-extension://abcdefghijk/www/index.html"),URL,Date});
assert.equal(appended.length,2,"actual entrypoint did not create indicator and startup panel");
assert.ok(appended[0].textContent.includes("Error de arranque"));
assert.ok(appended[1].textContent.includes("IA_HYBRID_NW_NO_DISPONIBLE"));
console.log("R51_FIX2_NW_ORIGIN_AND_VISIBLE_STARTUP_PASS");
