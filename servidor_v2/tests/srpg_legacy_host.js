/* ES3 fixture executed by Microsoft's real cscript JScript engine.
   The adapter source is appended by the Python harness. Real COM FSO.
   No commercial game scripts are included. */
var rendered='',message='',moves=0,draws=0;
var gm={drawText:function(x,y,s){rendered=s;draws++;},fillRange:function(){},getTextWidth:function(s){return s.length*8;}};
var root={getGraphicsManager:function(){return gm;},getGameAreaWidth:function(){return 800;},getCurrentScene:function(){return 0;}};
var SceneType={TITLE:0,REST:6,BATTLESETUP:3,FREE:4},MoveResult={CONTINUE:0};
var InputControl={isSelectAction:function(){return false;},isCancelAction:function(){return false;}};
var TextRenderer={drawText:function(x,y,s,l,c,f){gm.drawText(x,y,s,l,c,255,f);},getDefaultFont:function(){return 1;}};
var MessageAnalyzer={setMessageAnalyzerText:function(s){message=s;},moveMessageAnalyzer:function(){moves++;return 8;},drawMessageAnalyzer:function(){}};
var TitleCommand={NewGame:{openCommand:function(){}},Continue:{openCommand:function(){}}};
function ScriptCall_Setup(){}
function ScriptCall_Move(){return 7;}
function ScriptCall_Draw(){}
function assert(ok,code){if(!ok){WScript.Echo(code);WScript.Quit(1);}}
function hostRun(){
    ScriptCall_Setup();
    var start=(new Date()).getTime(),menu=false,dialogue=false,inventory=false;
    ScriptCall_Move(0,0);
    MessageAnalyzer.setMessageAnalyzerText('First warm dialogue');
    assert(message==='Primer di\u00e1logo','SRPG_LEGACY_WARM_FIRST_PRESENTATION');
    MessageAnalyzer.setMessageAnalyzerText('Unseen message');
    assert(message==='Unseen message'&&MessageAnalyzer.moveMessageAnalyzer()===8,'SRPG_LEGACY_DIALOGUE_PAUSED');
    while((new Date()).getTime()-start<15000){
        assert(ScriptCall_Move(0,0)===7,'SRPG_LEGACY_MOVE_PAUSED');
        TextRenderer.drawText(0,0,'Open the door',300,0,1);if(rendered==='Abre la puerta')menu=true;
        TextRenderer.drawText(0,0,'Healing potion',300,0,1);if(rendered==='Poci\u00f3n curativa')inventory=true;
        // Prefetched text is not queued by this fixture before receipt.
        if(menu&&inventory){
            MessageAnalyzer.setMessageAnalyzerText('Next scene');
            assert(MessageAnalyzer.moveMessageAnalyzer()===8,'SRPG_LEGACY_DIALOGUE_MOVE');
            if(message==='Siguiente escena')dialogue=true;
        }
        ScriptCall_Draw(0,1,0);
        if(menu&&inventory&&dialogue){WScript.Sleep(700);ScriptCall_Move(0,0);WScript.Echo('SRPG_REAL_JSCRIPT_COM_FILE_ROUNDTRIP_PASS');return;}
        WScript.Sleep(50);
    }
    WScript.Echo('SRPG_LEGACY_TIMEOUT '+menu+' '+inventory+' '+dialogue);WScript.Quit(1);
}
