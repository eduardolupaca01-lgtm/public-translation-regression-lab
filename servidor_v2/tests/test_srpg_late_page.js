// Synthetic normal native message-page contract. No game code/data copied.
const assert=require('assert'),vm=require('vm'),fs=require('fs');
let t=100000,rev=0,files={},shown=[],moves=0,created=0;
const base='IA Traductora\\SRPG\\live\\',nonce='a'.repeat(32);
const src=fs.readFileSync('srpg_ra/live_adapter.js','utf8');
const fso={FileExists:p=>p in files,GetFile:p=>({Size:files[p].length}),OpenTextFile:p=>({ReadAll:()=>files[p],Close(){}}),CreateTextFile:p=>({Write:s=>files[p]=s,Close(){}})};
function control(){files[base+'control.txt']=['SRPG_LIVE3',nonce,rev,1,1,0,1,0,1,0,t,'-'].join('\t')+'\n';}
function hex(s){return Array.from({length:s.length},(_,i)=>s.charCodeAt(i).toString(16).padStart(4,'0')).join('');}
function reply(s,out){files[base+'reply.txt']=['SRPG_LIVE_REPLY3',nonce,++rev,1].join('\t')+'\n'+hex(s)+'\t'+hex(out)+'\nEND\n';}
const core={
 setCoreAnalyzerData(text,info){
   this._parserInfo=info;this._totalText=text.replace(/\\C\[\d+\]|\\wa\[\d+\]/g,'');let offset=0;
   this._textLineArray=this._totalText.split('\n').map(s=>{const r={text:s,baseIndex:offset,currentIndex:0};offset+=s.length+1;return r;});
 },
 drawCoreAnalyzer(){shown.push(this._textLineArray.map(r=>r.text.slice(0,r.currentIndex)).join('\n'));}
};
const big={getId:()=>1,getSize:()=>20,isPrivate:()=>false},small={getId:()=>2,getSize:()=>16,isPrivate:()=>false};
let fitDraw;
files[base+'fit-fonts.txt']='SRPG_FIT1\t1\n1\t20\t2:16\nEND\n';
const c={Date:function(){this.getTime=()=>t;},ActiveXObject:function(){return fso;},
 root:{getCurrentScene:()=>3,getCurrentSession:()=>({getCurrentMapInfo:()=>({getId:()=>36})}),getGameAreaWidth:()=>800,getBaseData:()=>({getFontList:()=>({getDataFromId:id=>id===2?small:null})}),getGraphicsManager:()=>({getTextWidth:(s,f)=>s.length*(f===big?10:8),drawText(){},fillRange(){}})},
 SceneType:{TITLE:0,REST:6,BATTLESETUP:3,FREE:4},MoveResult:{CONTINUE:0},InputControl:{isSelectAction:()=>false,isCancelAction:()=>false},
 TextRenderer:{drawText(x,y,s,l,color,font){fitDraw={s,l,font};},getDefaultFont:()=>1},CoreAnalyzer:core,createObject(proto){created++;return Object.create(proto);},
 MessageAnalyzer:{setMessageAnalyzerText(s){this._coreAnalyzer.setCoreAnalyzerData(s,{defaultFont:1,defaultColor:255});},getCoreAnalyzer(){return this._coreAnalyzer;}},
 BaseMessageView:{drawMessageView(){this._messageAnalyzer.getCoreAnalyzer().drawCoreAnalyzer();}},
 ScriptCall_Setup(){},ScriptCall_Move(){moves++;return 7;},ScriptCall_Draw(){}};
// Model native defineObject inheritance by copying the base method
// before installing the adapter, rather than a JS prototype lookup.
c.FaceViewBottom=Object.assign({},c.BaseMessageView,{getTextWindowWidth(){return 600;}});
vm.createContext(c);control();vm.runInContext(src,c);c.ScriptCall_Setup();c.ScriptCall_Move(3,0);
const source='Training message\n\\C[1]Open the door\\C[0]',translated='Mensaje de prueba\n\\C[1]Abre la puerta\\C[0]';
const original=Object.create(c.CoreAnalyzer),m=Object.create(c.MessageAnalyzer);m._coreAnalyzer=original;
const view=Object.create(c.FaceViewBottom);view._messageAnalyzer=m;
view._messageLayout={getWindowTextUI:()=>({getUIImage:()=>({getWidth:()=>600})}),getWindowX:()=>0,getTextX:()=>50};
m.setMessageAnalyzerText(source);
original._textLineArray[0].currentIndex=4;view.drawMessageView();assert.equal(shown.at(-1),'Trai\n');
reply(source,translated);t+=600;control();assert.equal(c.ScriptCall_Move(3,0),7);
view.drawMessageView();assert.equal(shown.at(-1),'Trai\n');assert.equal(created,0);
for(const line of original._textLineArray)line.currentIndex=line.text.length;
original._textLineArray.at(-1).currentIndex++;
const state=JSON.stringify(original._textLineArray);view.drawMessageView();assert.equal(shown.at(-1),'Mensaje de prueba\nAbre la puerta');
view.drawMessageView();assert.equal(created,1);assert.equal(JSON.stringify(original._textLineArray),state);assert.equal(original._totalText,'Training message\nOpen the door');
// Color continues across lines/pages. A raw-index host may differ in its
// base indices; unique exact native lines are still a safe presentation key.
const colored='\\C[2]First colored line\nSecond colored line',colorOut='\\C[2]Primera línea\nSegunda línea';
m.setMessageAnalyzerText(colored);
original._textLineArray=[original._textLineArray[1]];original._textLineArray[0].baseIndex=999;
original._textLineArray[0].currentIndex=original._textLineArray[0].text.length;
reply(colored,colorOut);t+=600;control();c.ScriptCall_Move(3,0);view.drawMessageView();
assert.equal(shown.at(-1),'Segunda línea');assert.equal(created,2);
assert.equal(original._textLineArray[0].text,'Second colored line');
// A complete independent page is sufficient even when a later part of
// the whole message is still missing/rejected. Emulate real 3-row pages.
const multi='Tutorial first\n\\C[1]Open the door\\C[0]\n\nTutorial second\nThank you';
const piece='Tutorial first\n\\C[1]Open the door\\C[0]';
m.setMessageAnalyzerText(multi);
reply(multi,'');t+=600;control();c.ScriptCall_Move(3,0);
original._textLineArray=original._textLineArray.slice(0,3);
view.drawMessageView();
t+=600;control();c.ScriptCall_Move(3,0);
assert.equal(decodeURIComponent(files[base+'requests.txt'].split('\n')[1]),piece);
// A terminal empty reply must not poison a later accepted derived page.
reply(piece,'');t+=600;control();c.ScriptCall_Move(3,0);
reply(piece,'Primer tutorial\n\\C[1]Abre la puerta\\C[0]');t+=600;control();c.ScriptCall_Move(3,0);
for(const line of original._textLineArray)line.currentIndex=line.text.length;
original._textLineArray.at(-1).currentIndex++;
const pageState=JSON.stringify(original._textLineArray);
view.drawMessageView();assert.equal(shown.at(-1),'Primer tutorial\nAbre la puerta');
assert.equal(JSON.stringify(original._textLineArray),pageState);assert.equal(created,3);
// Native wa timing stays in the original state; the detached view has
// no timing control to execute again. This is not the unknown \W control.
const waitSource='Wait here\\wa[60]\nOpen the door',waitTarget='Espera aquí\\wa[60]\nAbre la puerta';
m.setMessageAnalyzerText(waitSource);
for(const line of original._textLineArray)line.currentIndex=line.text.length;
const waitState=JSON.stringify(original._textLineArray);
reply(waitSource,waitTarget);t+=600;control();c.ScriptCall_Move(3,0);view.drawMessageView();
assert.equal(shown.at(-1),'Espera aquí\nAbre la puerta');
assert.equal(JSON.stringify(original._textLineArray),waitState);
assert.equal(created,4);
// A timed control must never be processed a second time through the shadow.
const timed='Wait\\W[10] please';m.setMessageAnalyzerText(timed);for(const line of original._textLineArray)line.currentIndex=line.text.length;
reply(timed,'Espera\\W[10] por favor');t+=600;control();c.ScriptCall_Move(3,0);view.drawMessageView();assert.equal(created,4);
reply('Short label','Texto más largo');t+=600;control();c.ScriptCall_Move(3,0);
c.TextRenderer.drawText(0,0,'Short label',130,0,big);assert.equal(fitDraw.s,'Texto más largo');assert.equal(fitDraw.font,small);assert.equal(fitDraw.l,130);
t+=600;control();c.ScriptCall_Move(3,0);
const h=files[base+'requests.txt'].split('\n')[0].split('\t');
assert.equal(Number(h[28]),4);assert.equal(Number(h[29]),4);assert.equal(Number(h[32]),3);assert.equal(Number(h[33]),37);assert.equal(Number(h[34]),1);assert(Number(h[36])>=1);assert(Number(h[40])>=1);assert(Number(h[41])>=1);assert.equal(Number(h[42]),1);assert.equal(Number(h[43]),1);assert(Number(h[44])>=2);
console.log('SRPG_NATIVE_LATE_PAGE_NO_PARSER_RESET_PASS_NOT_GAMEPLAY');
