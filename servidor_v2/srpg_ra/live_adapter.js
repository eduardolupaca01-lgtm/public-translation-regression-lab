/* Servidor SRPG RA05 - native experimental display bridge.
 * ES3/JScript. Fixed owned files only; no network, shell, eval, registry
 * access, save writes or game value mutation. Unavailable transport fails open.
 */
(function(){
    var base='IA Traductora\\SRPG\\live\\', fs=null, session='', sequence=0, generation=-1;
    var cache={}, queue={}, order=[], observed=0, applied=0, hud=0, hooks=0;
    var lastTick=0, lastSend=0, lastToggle=0, expanded=false, ready=false, scanDone=false, initialDone=false;
    var accepted=0,pending=0,errors=0,gate=0,gateUsed=false,ack='',connected=false,lastHeartbeat=0;
    var own=Object.prototype.hasOwnProperty, cap=16777216;
    function now(){return (new Date()).getTime();}
    function read(name,limit){
        if(!fs)return null;
        var path=base+name, stream=null;
        try {
            if(!fs.FileExists(path)||fs.GetFile(path).Size>limit)return null;
            stream=fs.OpenTextFile(path,1,false,0);
            return String(stream.ReadAll());
        }catch(e){return null;}finally{if(stream)try{stream.Close();}catch(ignore){}}
    }
    function write(name,data){
        var stream=null;
        try{stream=fs.CreateTextFile(base+name,true,false);stream.Write(data);return true;}
        catch(e){return false;}finally{if(stream)try{stream.Close();}catch(ignore){}}
    }
    function validText(s){return typeof s==='string'&&s.length>1&&s.length<=4800&&/[A-Za-z\u3040-\u30ff\u3400-\u9fff]/.test(s)&&!/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(s);}
    function key(s){return '$'+s;}
    function remember(s){
        if(!validText(s)||!connected||own.call(cache,key(s))||own.call(queue,key(s))||order.length>=256)return;
        queue[key(s)]=true;order.push(s);observed++;
    }
    function value(s){
        if(!validText(s))return s;
        var k=key(s),out=own.call(cache,k)?cache[k]:null;
        if(out===null)remember(s);
        return out?out:s;
    }
    function readCache(g){
        var raw=read('cache.txt',cap);
        if(!raw)return false;
        var rows=raw.split(/\r?\n/),h=rows[0].split('\t'),n=Number(h[3]),next={},i,fields,a,b;
        if(h.length!==4||h[0]!=='SRPG_LIVE_CACHE1'||h[1]!==session||Number(h[2])!==g||!isFinite(n)||n<0||n>50000||rows.length!==n+2||rows[rows.length-1]!=='')return false;
        for(i=1;i<=n;i++){
            fields=rows[i].split('\t');if(fields.length!==2)return false;
            try{a=decodeURIComponent(fields[0]);b=decodeURIComponent(fields[1]);}catch(e){return false;}
            if(!validText(a)||b.length>12000||own.call(next,key(a)))return false;
            next[key(a)]=b;
        }
        cache=next;generation=g;
        var left=[];
        for(i=0;i<order.length;i++){if(own.call(cache,key(order[i])))delete queue[key(order[i])];else left.push(order[i]);}
        order=left;return true;
    }
    function tick(){
        var t=now(),raw,h,i,lines,n;
        if(t-lastTick<200)return;lastTick=t;
        if(!fs){
            // Capability probe in the actual released game, not an assumption
            // that its JScript host permits COM. No fallback to arbitrary APIs.
            try{if(typeof ActiveXObject!=='undefined')fs=new ActiveXObject('Scripting.FileSystemObject');}catch(e){}
            if(!fs){connected=false;return;}
        }
        raw=read('control.txt',2048);
        if(raw){
            h=raw.replace(/\r?\n$/,'').split('\t');
            if(h.length===11&&h[0]==='SRPG_LIVE1'&&/^[0-9a-f]{32}$/.test(h[1])&&/^[0-9]+$/.test(h[10])&&Math.abs(t-Number(h[10]))<6000){
                if(session!==h[1]){session=h[1];generation=-1;sequence=0;lastToggle=Number(h[9]);gateUsed=false;ack='';}
                connected=true;lastHeartbeat=t;
                scanDone=h[3]==='1';initialDone=h[4]==='1';accepted=Number(h[5])||0;pending=Number(h[6])||0;errors=Number(h[7])||0;
                ready=h[8]==='1';
                if(Number(h[9])!==lastToggle){lastToggle=Number(h[9]);expanded=!expanded;}
                if(Number(h[2])!==generation)readCache(Number(h[2]));
            }
        }
        if(t-lastHeartbeat>6000){connected=false;gate=0;return;}
        if(t-lastSend>=400){
            n=Math.min(24,order.length);lines=[];
            for(i=0;i<n;i++)try{lines.push(encodeURIComponent(order[i]));}catch(ignore){}
            var head=['SRPG_LIVE_REQUEST1',session,++sequence,lines.length,observed,applied,hud,hooks,ack||'none'].join('\t');
            if(write('requests.txt',head+'\n'+lines.join('\n')+(lines.length?'\n':'')))lastSend=t;
        }
    }
    function startGate(){
        if(!connected||!ready||initialDone||gateUsed)return;
        gateUsed=true;gate=now();
    }
    function holding(){
        if(!gate)return false;
        var t=now(),elapsed=t-gate;
        if(!connected||!ready){gate=0;ack='skip';return false;}
        if(elapsed>=25000||(scanDone&&ready&&pending===0)){
            ack=scanDone?'done':'skip';gate=0;return false;
        }
        if(elapsed>=700){
            try{if(InputControl.isSelectAction()||InputControl.isCancelAction()){ack='skip';gate=0;return false;}}catch(e){}
        }
        return true;
    }
    function wrapDraw(name,textIndex,lengthIndex,fontIndex,isCount,rangeIndex){
        if(typeof TextRenderer==='undefined'||typeof TextRenderer[name]!=='function')return;
        var original=TextRenderer[name];
        TextRenderer[name]=function(){
            var args=[],i,s,out,limit;
            for(i=0;i<arguments.length;i++)args[i]=arguments[i];
            s=args[textIndex];if(!validText(s))return original.apply(this,args);
            if(isCount&&typeof args[lengthIndex]==='number'&&args[lengthIndex]<s.length)return original.apply(this,args);
            out=value(s);
            if(out!==s){
                limit=rangeIndex>=0&&args[rangeIndex]?args[rangeIndex].width:args[lengthIndex];
                if(!isCount&&typeof limit==='number'&&limit>=0){
                    try{if(root.getGraphicsManager().getTextWidth(out,args[fontIndex])>limit)return original.apply(this,args);}catch(e){return original.apply(this,args);}
                }
                args[textIndex]=out;
                if(isCount&&typeof args[lengthIndex]==='number')args[lengthIndex]=out.length;
                var result=original.apply(this,args);applied++;return result;
            }
            return original.apply(this,args);
        };
        hooks++;
    }
    function drawHud(){
        if(typeof TextRenderer==='undefined')return;
        try{
            var gm=root.getGraphicsManager(),font=TextRenderer.getDefaultFont(),w=root.getGameAreaWidth();
            var width=Math.min(w-12,gate?310:(expanded?275:192)),x=Math.max(6,w-width-6),height=gate?118:(expanded?105:29);
            gm.fillRange(x,6,width,height,0x14263a,224);
            // Direct graphics calls bypass translation wrappers; no HUD text
            // is ever queued. Counters are real native calls, not a fake overlay.
            gm.drawText(x+8,11,connected?'IA Traductora | F10':'IA Traductora | sin enlace',width-12,0xffffff,255,font);
            if(gate){
                gm.drawText(x+8,36,'Preparando: '+Math.max(0,Math.ceil((25000-(now()-gate))/1000))+' s',width-12,0xffffff,255,font);
                gm.drawText(x+8,59,'Listos: '+accepted+' | Pendientes: '+pending,width-12,0xffffff,255,font);
                gm.drawText(x+8,82,'Aceptar / Cancelar: continuar',width-12,0xffffff,255,font);
            }else if(expanded){
                gm.drawText(x+8,36,'Listos: '+accepted+' | Pendientes: '+pending,width-12,0xffffff,255,font);
                gm.drawText(x+8,59,'Capturados: '+observed+' | Aplicados: '+applied,width-12,0xffffff,255,font);
                gm.drawText(x+8,82,'Errores de servicio: '+errors,width-12,0xffffff,255,font);
            }
            hud++;
        }catch(e){}
    }
    // The appended script is loaded after existing author scripts. Install
    // wrappers at Setup, when native objects and root become available.
    if(typeof ScriptCall_Setup!=='function'||typeof ScriptCall_Move!=='function'||typeof ScriptCall_Draw!=='function')return;
    var setup=ScriptCall_Setup,move=ScriptCall_Move,draw=ScriptCall_Draw,installed=false;
    ScriptCall_Setup=function(){
        if(!installed){
            installed=true;
            wrapDraw('drawText',2,3,5,false,-1);
            wrapDraw('drawAlphaText',2,3,6,false,-1);
            wrapDraw('drawRangeText',2,3,5,false,0);
            wrapDraw('drawRangeAlphaText',2,3,6,false,0);
            wrapDraw('drawCharText',2,3,5,true,-1);
            if(typeof MessageAnalyzer!=='undefined'&&typeof MessageAnalyzer.setMessageAnalyzerText==='function'){
                var setter=MessageAnalyzer.setMessageAnalyzerText;
                MessageAnalyzer.setMessageAnalyzerText=function(text){
                    var out=value(text),result=setter.call(this,out);
                    if(out!==text)applied++;
                    return result;
                };
                hooks++;
            }
            if(typeof TitleCommand!=='undefined'){
                var commands=[TitleCommand.NewGame,TitleCommand.Continue],i;
                for(i=0;i<commands.length;i++)if(commands[i]&&typeof commands[i].openCommand==='function'){
                    (function(obj){var open=obj.openCommand;obj.openCommand=function(){var r=open.apply(this,arguments);tick();startGate();return r;};})(commands[i]);
                    hooks++;
                }
            }
        }
        var result=setup.apply(this,arguments);tick();return result;
    };
    ScriptCall_Move=function(scene,commandType){
        tick();
        // Some releases bypass the stock title command when loading a save.
        if(typeof SceneType!=='undefined'&&(scene===SceneType.REST||scene===SceneType.BATTLESETUP||scene===SceneType.FREE))startGate();
        if(holding()&&typeof MoveResult!=='undefined')return MoveResult.CONTINUE;
        return move.apply(this,arguments);
    };
    ScriptCall_Draw=function(scene,layer,commandType){
        var r=draw.apply(this,arguments);
        if(layer>=1)try{if(scene===root.getCurrentScene())drawHud();}catch(e){}
        return r;
    };
})();
