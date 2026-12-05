// Synthetic native API contract. It does not emulate or certify SRPG Studio.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const source=fs.readFileSync('srpg_ra/adapter.js','utf8');
let t=10000,raw='',calls=[],reads=0;
function cache(rows){return 'SERVIDOR_SRPG_RA01\t'+rows.length+'\n'+rows.map(r=>r.map(encodeURIComponent).join('\t')+'\n').join('');}
const original=function(...args){calls.push({self:this,args});return 17;};
const host={
 TextRenderer:{drawText:original},
 root:{getMaterialManager(){return {getText(category,name){assert.equal(category,'ServidorSRPG');assert.equal(name,'cache.txt');reads++;return raw;}};},getGraphicsManager(){return {getTextWidth(s){return s.length*8;}};}},
 Date:function(){this.getTime=()=>t;}
};
vm.createContext(host);
raw=cache([['Open the door','Abre la puerta'],['Thank you','Gracias']]);
vm.runInContext(source,host);
const font={id:9};const r=host.TextRenderer;
assert.equal(r.drawText(1,2,'Open the door',200,3,font),17);
assert.equal(calls.at(-1).args[2],'Abre la puerta');
assert.equal(r.drawText(1,2,'Thank you',200,3,font),17);
assert.equal(calls.at(-1).args[2],'Gracias');assert.equal(reads,1);
assert.equal(calls.at(-1).self,r);assert.equal(calls.at(-1).args[5],font);
r.drawText(1,2,'Open the door',10,3,font);assert.equal(calls.at(-1).args[2],'Open the door');
r.drawText(1,2,'Unseen line',-1,3,font);assert.equal(calls.at(-1).args[2],'Unseen line');
t+=1600;raw='SERVIDOR_SRPG_RA01\t2\nbad';r.drawText(1,2,'Thank you',200,3,font);assert.equal(calls.at(-1).args[2],'Gracias');
t+=1600;raw=cache([['Thank you','Muchas gracias']]);r.drawText(1,2,'Thank you',200,3,font);assert.equal(calls.at(-1).args[2],'Muchas gracias');
const wrapper=r.drawText;vm.runInContext(source,host);assert.equal(r.drawText,wrapper);
r.drawText('unknown overload');assert.equal(calls.at(-1).args[0],'unknown overload');
console.log('SRPG_NATIVE_API_CONTRACT_PASS_NOT_GAMEPLAY');
