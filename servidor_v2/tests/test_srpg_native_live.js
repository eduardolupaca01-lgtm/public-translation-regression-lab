// Synthetic contract using the actual appended adapter, not a real game.
const assert=require('assert'),vm=require('vm'),fs=require('fs');
const src=fs.readFileSync('srpg_ra/live_adapter.js','utf8');
let t=100000,origMoves=0,draws=[],messages=[],files={},confirm=false,gen=0;
const nonce='a'.repeat(32),base='IA Traductora\\SRPG\\live\\';
const fso={FileExists:p=>p in files,GetFile:p=>({Size:files[p].length}),OpenTextFile:p=>({ReadAll:()=>files[p],Close(){}}),CreateTextFile:p=>({Write:s=>files[p]=s,Close(){}})};
function control(done,toggle=0){files[base+'control.txt']=['SRPG_LIVE1',nonce,gen,1,done?1:0,2,10,0,1,toggle,t].join('\t')+'\n';}
function cache(rows){files[base+'cache.txt']=['SRPG_LIVE_CACHE1',nonce,gen,rows.length].join('\t')+'\n'+rows.map(r=>r.map(encodeURIComponent).join('\t')+'\n').join('');}
const gm={drawText:(...args)=>draws.push(args),fillRange(){},getTextWidth:s=>s.length*8};
const c={Date:function(){this.getTime=()=>t;},ActiveXObject:function(n){assert.equal(n,'Scripting.FileSystemObject');return fso;},root:{getGraphicsManager:()=>gm,getGameAreaWidth:()=>800,getCurrentScene:()=>0},SceneType:{TITLE:0,REST:6,BATTLESETUP:3,FREE:4},MoveResult:{CONTINUE:0},InputControl:{isSelectAction:()=>confirm,isCancelAction:()=>false},TextRenderer:{drawText(x,y,s,l,c,f){gm.drawText(x,y,s,l,c,255,f);},getDefaultFont:()=>1},MessageAnalyzer:{setMessageAnalyzerText(s){messages.push(s);}},TitleCommand:{NewGame:{openCommand(){}},Continue:{openCommand(){}}},ScriptCall_Setup(){},ScriptCall_Move(){origMoves++;return 7;},ScriptCall_Draw(){}};
vm.createContext(c);cache([['Open the door','Abre la puerta'],['Start','Iniciar']]);control(false);vm.runInContext(src,c);c.ScriptCall_Setup();
assert.equal(c.ScriptCall_Move(0,0),7);assert.equal(origMoves,1);
c.TextRenderer.drawText(1,2,'Start',200,0,1);assert.equal(draws.at(-1)[2],'Iniciar');
c.TitleCommand.NewGame.openCommand();t+=1000;control(false);assert.equal(c.ScriptCall_Move(0,0),0);
c.ScriptCall_Draw(0,1,0);assert(draws.some(x=>String(x[2]).includes('Preparando:')));
t+=25000;control(false);assert.equal(c.ScriptCall_Move(0,0),7);t+=500;control(true);c.ScriptCall_Move(0,0);assert(files[base+'requests.txt'].includes('\tdone\n'));
c.MessageAnalyzer.setMessageAnalyzerText('Open the door');assert.equal(messages.at(-1),'Abre la puerta');
c.MessageAnalyzer.setMessageAnalyzerText('Next scene');assert.equal(messages.at(-1),'Next scene');
t+=500;control(true);c.ScriptCall_Move(0,0);assert(files[base+'requests.txt'].includes('Next%20scene'));
gen++;cache([['Next scene','Siguiente escena']]);t+=500;control(true,1);c.ScriptCall_Move(0,0);c.MessageAnalyzer.setMessageAnalyzerText('Next scene');assert.equal(messages.at(-1),'Siguiente escena');
c.TitleCommand.NewGame.openCommand();assert.equal(c.ScriptCall_Move(0,0),7);
c.ScriptCall_Draw(0,1,0);assert(draws.some(x=>String(x[2]).includes('Capturados:')));
console.log('SRPG_NATIVE_LIFECYCLE_CONTRACT_PASS_NOT_GAMEPLAY');
