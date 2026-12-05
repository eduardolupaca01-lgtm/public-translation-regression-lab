// Modern Node contract with deliberately incompatible legacy regex split.
const assert=require('assert'),vm=require('vm'),fs=require('fs');
const src=fs.readFileSync('srpg_ra/live_adapter.js','utf8');
let t=100000,origMoves=0,draws=[],messages=[],files={},confirm=false,rev=0,readSizes=[],moveCount=0;
const nonce='a'.repeat(32),base='IA Traductora\\SRPG\\live\\';
const fso={FileExists:p=>p in files,GetFile:p=>({Size:files[p].length}),OpenTextFile:p=>({ReadAll:()=>{readSizes.push(files[p].length);assert(!p.endsWith('cache.txt'));return files[p];},Close(){}}),CreateTextFile:p=>({Write:s=>files[p]=s,Close(){}})};
const warm='warm-0123456789abcdef';
function control(done,toggle=0){files[base+'control.txt']=['SRPG_LIVE3',nonce,rev,1,done?1:0,2510,8191,0,1,toggle,t,warm].join('\t')+'\n';}
function request(){const lines=files[base+'requests.txt'].split('\n');return {head:lines[0].split('\t'),rows:lines.slice(1,-1).map(decodeURIComponent)};}
function hex(s){return Array.from({length:s.length},(_,i)=>s.charCodeAt(i).toString(16).padStart(4,'0')).join('');}
function reply(map,corrupt=false){
 const rows=Object.keys(map).map(s=>hex(s)+'\t'+(hex(map[s])||'-'));
 if(corrupt)rows.push('invalid\tinvalid');
 files[base+'reply.txt']=['SRPG_LIVE_REPLY3',nonce,++rev,rows.length].join('\t')+'\n'+rows.join('\n')+'\nEND\n';
}
function warmRow(s,out){let h=5381;for(let i=0;i<s.length;i++)h=(h*33+s.charCodeAt(i))>>>0;let b=h%1024;files[base+warm+'\\'+b+'.txt']=['SRPG_WARM1',b,1].join('\t')+'\n'+hex(s)+'\t'+hex(out)+'\nEND\n';}
warmRow('First warm dialogue','Primer diálogo');warmRow('Scrolling story','Historia narrada');
const gm={drawText:(...args)=>draws.push(args),fillRange(){},getTextWidth:s=>s.length*8};
const c={Date:function(){this.getTime=()=>t;},ActiveXObject:function(n){assert.equal(n,'Scripting.FileSystemObject');return fso;},root:{getGraphicsManager:()=>gm,getGameAreaWidth:()=>800,getCurrentScene:()=>0},SceneType:{TITLE:0,REST:6,BATTLESETUP:3,FREE:4},MoveResult:{CONTINUE:0},InputControl:{isSelectAction:()=>confirm,isCancelAction:()=>false},TextRenderer:{drawText(x,y,s,l,c,f){gm.drawText(x,y,s,l,c,255,f);},drawRangeText(range,format,s,l,c,f){gm.drawText(range.x,range.y,s,l,c,255,f);},getDefaultFont:()=>1},MessageAnalyzer:{setMessageAnalyzerText(s){messages.push(s);},moveMessageAnalyzer(){moveCount++;return 8;},drawMessageAnalyzer(){draws.push(['message']);}},ScrollTextView:{_prepareMemberData(p){this._text=p.text;}},TitleCommand:{NewGame:{openCommand(){}},Continue:{openCommand(){}}},ScriptCall_Setup(){},ScriptCall_Move(){origMoves++;return 7;},ScriptCall_Draw(){}};
vm.createContext(c);
vm.runInContext("var origSplit=String.prototype.split;String.prototype.split=function(s){var a=origSplit.apply(this,arguments);if(s instanceof RegExp){while(a.length&&a[a.length-1]==='')a.pop();}return a;};",c);
files[base+'cache.txt']='x'.repeat(1200000);control(false);vm.runInContext(src,c);c.ScriptCall_Setup();
assert.equal(c.ScriptCall_Move(0,0),7);
c.MessageAnalyzer.setMessageAnalyzerText('First warm dialogue');assert.equal(messages.at(-1),'Primer diálogo');
const originalScroll={text:'Scrolling story'};c.ScrollTextView._prepareMemberData(originalScroll);assert.equal(c.ScrollTextView._text,'Historia narrada');assert.equal(originalScroll.text,'Scrolling story');
c.TextRenderer.drawText(1,2,'必殺',100,0,1);assert.equal(draws.at(-1)[2],'Crítico');
c.TextRenderer.drawText(1,2,'治療薬 - 10',150,0,1);assert.equal(draws.at(-1)[2],'Medicina - 10');
c.TextRenderer.drawRangeText({x:1,y:2,width:150},0,'【SAVE】',-1,0,1);assert.equal(draws.at(-1)[2],'【GUARDAR】');
c.TitleCommand.NewGame.openCommand();t+=1000;control(false);assert.equal(c.ScriptCall_Move(0,0),0);
c.ScriptCall_Draw(0,1,0);assert(draws.some(x=>String(x[2]).includes('Preparando:')));
t+=25000;control(false);assert.equal(c.ScriptCall_Move(0,0),7);t+=800;control(true);c.ScriptCall_Move(0,0);assert(request().head.includes('done'));
c.TextRenderer.drawText(1,2,'Open the door',200,0,1);
c.MessageAnalyzer.setMessageAnalyzerText('Unknown line');assert.equal(messages.at(-1),'Unknown line');
assert.equal(c.MessageAnalyzer.moveMessageAnalyzer(),8);assert.equal(moveCount,1);
t+=400;control(true);c.ScriptCall_Move(0,0);assert(request().rows.includes('Open the door'));assert.equal(request().rows[0],'Unknown line');
// Prefetched dialogue has never been requested; still usable at first draw.
reply({'Open the door':'Abre la puerta','Thank you':'Gracias','Next scene':'Siguiente escena'},true);
t+=600;control(true,1);c.ScriptCall_Move(0,0);
c.TextRenderer.drawText(1,2,'Open the door',200,0,1);assert.equal(draws.at(-1)[2],'Abre la puerta');
c.TextRenderer.drawText(1,2,'Thank you',200,0,1);assert.equal(draws.at(-1)[2],'Gracias');
c.MessageAnalyzer.setMessageAnalyzerText('Next scene');assert.equal(messages.at(-1),'Siguiente escena');
assert.equal(c.MessageAnalyzer.moveMessageAnalyzer(),8);
assert.equal(messages.filter(x=>x==='Unknown line').length,1);
c.ScriptCall_Draw(0,1,0);assert(draws.some(x=>String(x[2]).includes('Recibidos:')));
t+=800;control(true,2);c.ScriptCall_Move(0,0);draws=[];c.ScriptCall_Draw(0,1,0);assert(!draws.some(x=>String(x[2]).includes('Recibidos:')));
c.TitleCommand.NewGame.openCommand();assert.equal(c.ScriptCall_Move(0,0),7);
assert(readSizes.every(x=>x<98304));
t+=800;control(true,2);c.ScriptCall_Move(0,0);
assert(Number(request().head[17])>=3);assert.equal(Number(request().head[18]),1);assert.equal(Number(request().head[22]),3);assert.equal(Number(request().head[25]),2);assert.equal(Number(request().head[27]),1);
console.log('SRPG_ACKED_PREFETCH_NO_DIALOGUE_DELAY_PASS_NOT_GAMEPLAY');
