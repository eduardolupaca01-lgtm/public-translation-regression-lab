"use strict";
const assert=require("node:assert/strict"),{safe,valid,displayPlan,displayResult,canonicalRatio,fixedLabel,createEngine}=require("../cmd/servidor/hybrid_adapter.js");
const original="「おはよう、Mc。今日は晴れです。」";
let p=displayPlan(original,"Mc");
assert.ok(p);assert.ok(!p.source.includes("Mc"));assert.ok(p.source.includes("Daniel"));
assert.equal(displayResult(p,"Buenos días, Daniel. Hoy hace sol."),"「Buenos días, Mc. Hoy hace sol.」");
assert.equal(displayResult(p,"Buenos días. Hoy hace sol."),null);
assert.equal(displayResult(p,"Daniel, Daniel. Buenos días."),null);
p=displayPlan("「こんにちは、春子。」","春子");
assert.equal(displayResult(p,"Hola, Daniel."),"「Hola, 春子.」");
assert.equal(displayPlan("春子","春子"),null);
assert.equal(displayPlan("こんにちは、McDonald。","Mc"),null);
assert.equal(displayPlan("〔名前〕に話す。","Mc"),null);
assert.ok(safe("成功率48%（素早さで変わる）"));
assert.ok(!safe("攻撃%1"));assert.ok(!safe("\\V[1]は48%"));
assert.ok(valid("成功率48%","Probabilidad: 48%"));
assert.ok(!valid("成功率48%","Probabilidad: 49%"));
assert.ok(!valid("成功率48%","Probabilidad: 48"));
assert.ok(valid("HP回復とMP回復","Recuperación de HP y MP"));
assert.ok(!valid("HP回復とMP回復","Recuperación de HP"));
assert.equal(canonicalRatio("目標の七割"),"目標の70%");
assert.equal(canonicalRatio("七割五分"),"七割五分");
assert.equal(displayResult(displayPlan("目標の七割に達しました。"),"Alcancé el 70% del objetivo."),"Alcancé el 70% del objetivo.");
assert.equal(fixedLabel("▶ 「とくぎ」 → 「魔法」 → 「ファイア」"),"▶ 「Habilidades」 → 「Magia」 → 「Fuego」");
const wait=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const root={contains:n=>n.present!==false,nodeType:1,closest:()=>null};
 const parent={closest:()=>null};let cb,requests=[];
 const node={nodeType:3,parentElement:parent,nodeValue:original,present:true};
 class Observer{constructor(fn){cb=fn;}observe(){}disconnect(){}}
 const e=createEngine({root,Observer,setTimeout,now:Date.now,playerName:()=>"Mc",privateText:s=>s.includes("Mc"),translate:async keys=>{
  requests.push(...keys);return keys.map(k=>({translated:k.includes("Daniel")?"Buenos días, Daniel. Hoy hace sol.":"Probabilidad: 48%"}));}});
 e.start();e.inspect(node);await wait(90);
 assert.equal(node.nodeValue,"「Buenos días, Mc. Hoy hace sol.」");
 assert.ok(requests.every(k=>!k.includes("Mc")));assert.equal(e.status().nameMasked,1);
 node.present=false;
 const redraw={nodeType:3,parentElement:parent,nodeValue:original,present:true};
 cb([{type:"childList",addedNodes:[redraw]}]);
 assert.equal(redraw.nodeValue,"「Buenos días, Mc. Hoy hace sol.」");
 for(let i=0;i<5;i++){
  redraw.nodeValue=original;cb([{type:"characterData",target:redraw}]);
  assert.equal(redraw.nodeValue,"「Buenos días, Mc. Hoy hace sol.」");
 }
 assert.equal(requests.length,1);assert.ok(e.status().warmPaints>=6);
 const percent={nodeType:3,parentElement:parent,nodeValue:"成功率48%",present:true};
 e.inspect(percent);await wait(90);assert.equal(percent.nodeValue,"Probabilidad: 48%");
 const input={nodeType:3,parentElement:{closest:s=>s.includes("input")?true:null},nodeValue:original,present:true};
 e.inspect(input);assert.equal(input.nodeValue,original);e.stop();
 console.log("R51_FIX6_PRIVATE_NAME_PERCENT_RATIO_AND_PREPAINT_REPLAY_PASS");
})().catch(e=>{console.error(e);process.exitCode=1});
