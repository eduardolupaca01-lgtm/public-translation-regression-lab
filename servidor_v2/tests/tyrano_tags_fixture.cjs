const assert=require("node:assert/strict"),vm=require("node:vm"),fs=require("node:fs");
const code=fs.readFileSync(0,"utf8");
(async()=>{
 const displayed=[],seen=[],tags={};
 for(const name of ["text","glink","button","ptext"]){
  tags[name]={start(pm){displayed.push({name,pm});}};
 }
 const rect=(left,top,width,height)=>({left,top,width,height,right:left+width,bottom:top+height});
 const stage={getBoundingClientRect:()=>rect(0,0,1000,600)};
 const frame={getBoundingClientRect:()=>rect(10,460,980,130)};
 let active=new Set(),width=0,vertical=false;
 const msgLayer={
  offsetWidth:400, getBoundingClientRect:()=>rect(49,470,active.has("ia-tyrano-wide")?width:400,115),
  classList:{add(v){active.add(v)},remove(v){active.delete(v)}},
  style:{setProperty(k,v){assert.equal(k,"--ia-tyrano-message-width");width=parseInt(v,10)}},
  parentElement:{querySelector(q){return q===".message_outer"?frame:null}}
 };
 const kag={stat:{current_scenario:"first.ks",is_script:false},ftag:{current_order_index:1,master_tag:tags}};
 const ctx={
  window:{TYRANO:{kag},addEventListener(){},getComputedStyle(el){return el===frame?{display:"block",backgroundImage:"url(frame.png)",backgroundColor:"rgb(2,2,2)",opacity:"1"}:{display:"block",visibility:"visible",writingMode:vertical?"vertical-rl":"horizontal-tb"}},requestAnimationFrame(cb){cb()}},document:{
   readyState:"complete",getElementById(){return null;},createElement(){return {style:{},hidden:false};},body:{appendChild(){}},head:{appendChild(){}},
   querySelector(){return stage},querySelectorAll(){return [msgLayer]}
  },setTimeout,clearTimeout,setInterval,clearInterval,AbortController,
  fetch:async(url,opts)=>{
   if(url.endsWith("/catalog"))return {json:async()=>({schema:"ia-tyrano-catalog-v1",choices:1,items:[{source:"en",text:"Choose a path"}]})};
   assert.equal(url,"/__ia/translate_batch");const b=JSON.parse(opts.body);assert.ok(b.texts.length<=6);seen.push(...b.texts);
   return {ok:true,json:async()=>({results:b.texts.map(s=>({translated:{"Choose a path":"Elige un camino","Hello there.":"Hola.","A new option":"Otra opción"}[s]||s}))})};
  }
 };
 vm.runInNewContext(code,ctx);
 await new Promise(r=>setTimeout(r,100));
 const choice={text:"Choose a path",storage:"first.ks",target:"*branch",name:"fixed",clickse:"choice.ogg"};
 tags.glink.start(choice);
 assert.equal(displayed[0].pm.text,"Elige un camino");
 assert.equal(displayed[0].pm.target,"*branch");assert.equal(displayed[0].pm.storage,"first.ks");assert.equal(choice.text,"Choose a path");
 const msg={val:"Hello there.",speed:"30"};tags.text.start(msg);
 await new Promise(r=>setTimeout(r,200));
 assert.equal(displayed[1].pm.val,"Hola.");assert.equal(msg.val,"Hello there.");assert.equal(displayed[1].pm.speed,"30");
 assert.ok(active.has("ia-tyrano-wide"));assert.ok(width>=740&&width<=761,"dialogue should occupy available width without touching logo");
 assert.equal(ctx.window.__iaTyranoSnapshot().layout,1);
 vertical=true;tags.text.start({val:"Hello there."});assert.ok(!active.has("ia-tyrano-wide"),"vertical layout preserved");
 vertical=false;displayed.pop();
 const script={val:"&f.hidden"};tags.text.start(script);assert.equal(displayed[2].pm,script);
 kag.stat.is_script=true;const raw={val:"Do not evaluate"};tags.text.start(raw);assert.equal(displayed[3].pm,raw);kag.stat.is_script=false;
 const dynamic={text:"A new option",target:"*other"};tags.glink.start(dynamic);
 await new Promise(r=>setTimeout(r,200));
 assert.equal(displayed[4].pm.text,"Otra opción");assert.equal(displayed[4].pm.target,"*other");
 assert.ok(seen.includes("Hello there."));assert.ok(!seen.includes("&f.hidden"));
 console.log("TYRANO_TAG_PASS");process.exit(0)
})().catch(e=>{console.error(e);process.exit(1)});
