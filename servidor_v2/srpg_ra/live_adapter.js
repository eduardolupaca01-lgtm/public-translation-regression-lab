/* Servidor SRPG RA06 - bounded request/reply native display bridge.
 * No full cache read on the game's main thread. Original game values, save
 * objects, controls and progressive messages remain native.
 */
(function(){
    var base='IA Traductora\\SRPG\\live\\',fs=null,session='',seq=0,rev=-1;
    var cache={},queue={},order=[],sent={},observed=0,applied=0,hud=0,hooks=0;
    var lastTick=0,lastSend=0,lastToggle=0,expanded=false,ready=false,scanDone=false,initialDone=false;
    var accepted=0,pending=0,errors=0,gate=0,gateUsed=false,ack='',connected=false,lastHeartbeat=0;
    var replyRows=0,replyErrors=0,fitRejected=0,lookupHits=0,messageApplied=0,maxTick=0,replyBytes=0,toggles=0,replyApplied=0;
    var own=Object.prototype.hasOwnProperty,cap=98304;
    function now(){return (new Date()).getTime();}
    function key(s){return '$'+s;}
    function read(name,limit){
        if(!fs)return null;
        var path=base+name,stream=null;
        try{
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
    function validText(s){return typeof s==='string'&&s.length>0&&s.length<=4800&&/[A-Za-z\u3040-\u30ff\u3400-\u9fff]/.test(s)&&!/[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(s);}
    // Short exact interface terminology. Never replace substrings or
    // modify stored names/identifiers. Use the normal neural route otherwise.
    var terms={'SAVE':'GUARDAR','LOAD':'CARGAR','CONFIG':'AJUSTES','EXTRA':'EXTRAS','START':'INICIAR',
        'New Game':'Nueva partida','Continue':'Continuar','Cancel':'Cancelar','Back':'Volver',
        'セーブ':'Guardar','ロード':'Cargar','コンフィグ':'Ajustes','タイトルへ':'Título','ターン終了':'Fin del turno',
        'ユニット整理':'Unidades','レベルアップ':'Subir nivel','ショップ':'Tienda','ショップ一覧':'Tiendas',
        '目標確認':'Objetivos','経験値配分':'Repartir EXP','スキル一覧':'Habilidades','ユニット概要':'Unidades',
        'クエストマップ':'Misiones','サブイベント':'Eventos','会話選択':'Conversaciones','次の話へ進む':'Siguiente cap.',
        'ボーナス交換':'Canjear bonos','シーン回想':'Escenas','キャラクター解説':'Personajes','用語解説':'Glosario',
        'ギャラリー':'Galería','サウンドルーム':'Música','最初から始める':'Desde el inicio'};
    function localTerm(s){
        var m=s.match(/^([【\[\u2605\u2606≪《「『]*)(.*?)([】\]\u2605\u2606≫》」』]*)$/);
        if(!m)return null;
        if(own.call(terms,m[2]))return m[1]+terms[m[2]]+m[3];
        var ch=m[2].match(/^([一二三四五六七八九十])章から始める$/),n;
        if(ch){n='一二三四五六七八九十'.indexOf(ch[1])+1;return m[1]+'Desde el cap. '+n+m[3];}
        return null;
    }
    function remember(s){
        if(!validText(s)||!connected||own.call(cache,key(s))||own.call(queue,key(s))||order.length>=512)return;
        queue[key(s)]=true;order.push(s);observed++;
    }
    function value(s){
        if(!validText(s))return s;
        var k=key(s),local=localTerm(s),out;
        if(local){lookupHits++;return local;}
        if(own.call(cache,k)){out=cache[k];if(out){lookupHits++;return out;}return s;}
        remember(s);return s;
    }
    function countApplied(s,out){
        applied++;
        if(own.call(cache,key(s))&&cache[key(s)]===out&&out!==s&&!localTerm(s))replyApplied++;
    }
    function unhex(h){
        if(h.length>48000||h.length%4||/[^0-9a-f]/.test(h))return null;
        var parts=[],i;
        for(i=0;i<h.length;i+=4)parts.push(String.fromCharCode(parseInt(h.substr(i,4),16)));
        return parts.join('');
    }
    function receive(){
        var raw=read('reply.txt',cap);
        if(!raw)return;
        var rows=raw.split(/\r?\n/),head=rows[0].split('\t'),v=Number(head[2]),request=Number(head[3]),count=Number(head[4]),refs=sent['$'+request],i,fields,index,out,s;
        if(head.length!==5||head[0]!=='SRPG_LIVE_REPLY2'||head[1]!==session||!isFinite(v)||v<=rev||!refs||!isFinite(count)||count<0||count>8||rows.length!==count+2||rows[rows.length-1]!=='')return;
        rev=v;replyBytes+=raw.length;
        for(i=1;i<=count;i++){
            fields=rows[i].split('\t');index=Number(fields[0]);
            if(fields.length!==2||!/^[0-7]$/.test(fields[0])||index>=refs.length){replyErrors++;continue;}
            out=unhex(fields[1]);s=refs[index];
            if(out===null||out.length>12000){replyErrors++;continue;}
            if(!own.call(cache,key(s))){cache[key(s)]=out;replyRows++;}
            delete queue[key(s)];
        }
        var left=[];
        for(i=0;i<order.length;i++)if(own.call(queue,key(order[i])))left.push(order[i]);
        order=left;
    }
    function tickImpl(t){
        var raw,h,i,lines,refs,n,s;
        if(!fs){
            try{if(typeof ActiveXObject!=='undefined')fs=new ActiveXObject('Scripting.FileSystemObject');}catch(e){}
            if(!fs){connected=false;return;}
        }
        raw=read('control.txt',2048);
        if(raw){
            h=raw.replace(/\r?\n$/,'').split('\t');
            if(h.length===11&&h[0]==='SRPG_LIVE2'&&/^[0-9a-f]{32}$/.test(h[1])&&/^[0-9]+$/.test(h[10])&&Math.abs(t-Number(h[10]))<6000){
                if(session!==h[1]){session=h[1];seq=0;rev=-1;sent={};lastToggle=Number(h[9]);gateUsed=false;ack='';cache={};queue={};order=[];}
                connected=true;lastHeartbeat=t;scanDone=h[3]==='1';initialDone=h[4]==='1';
                accepted=Number(h[5])||0;pending=Number(h[6])||0;errors=Number(h[7])||0;ready=h[8]==='1';
                if(Number(h[9])!==lastToggle){
                    var delta=Number(h[9])-lastToggle;
                    if(delta>0&&delta%2){expanded=!expanded;toggles++;}
                    lastToggle=Number(h[9]);
                }
                if(Number(h[2])>rev)receive();
            }
        }
        if(t-lastHeartbeat>6000){connected=false;gate=0;return;}
        if(t-lastSend>=(order.length?300:750)){
            n=Math.min(8,order.length);lines=[];refs=[];
            // Rotate unresolved requests, so a slow dialogue cannot starve
            // newly visible labels. Retain recent sequence maps for replies.
            for(i=0;i<n;i++){
                s=order.shift();order.push(s);
                try{lines.push(encodeURIComponent(s));refs.push(s);}catch(ignore){}
            }
            var next=seq+1;
            var head=['SRPG_LIVE_REQUEST2',session,next,lines.length,observed,applied,hud,hooks,ack||'none',replyRows,replyErrors,fitRejected,lookupHits,messageApplied,maxTick,replyBytes,toggles,replyApplied].join('\t');
            if(write('requests.txt',head+'\n'+lines.join('\n')+(lines.length?'\n':''))){
                seq=next;sent['$'+seq]=refs;delete sent['$'+(seq-16)];lastSend=t;
            }
        }
    }
    function tick(){
        var t=now();if(t-lastTick<180)return;lastTick=t;
        try{tickImpl(t);}catch(e){replyErrors++;}
        var elapsed=now()-t;if(elapsed>maxTick)maxTick=elapsed;
    }
    function startGate(){
        if(!connected||!ready||initialDone||gateUsed)return;
        gateUsed=true;gate=now();
    }
    function holding(){
        if(!gate)return false;
        var elapsed=now()-gate;
        if(!connected||!ready){gate=0;ack='skip';return false;}
        if(elapsed>=25000||(scanDone&&pending===0)){
            ack=scanDone?'done':'skip';gate=0;return false;
        }
        if(elapsed>=700)try{
            if(InputControl.isSelectAction()||InputControl.isCancelAction()){ack='skip';gate=0;return false;}
        }catch(e){}
        return true;
    }
    // The original width parameter is a pixel limit. A range also has its
    // own width. Do not arbitrarily enlarge a menu or overwrite neighbors.
    function wrapDraw(name,textIndex,lengthIndex,fontIndex,isCount,rangeIndex){
        if(typeof TextRenderer==='undefined'||typeof TextRenderer[name]!=='function')return;
        var original=TextRenderer[name];
        TextRenderer[name]=function(){
            var s=arguments[textIndex],out,limit,args,i,w;
            if(!validText(s))return original.apply(this,arguments);
            if(isCount&&typeof arguments[lengthIndex]==='number'&&arguments[lengthIndex]<s.length){remember(s);return original.apply(this,arguments);}
            out=value(s);
            if(out===s)return original.apply(this,arguments);
            limit=arguments[lengthIndex];
            if(rangeIndex>=0&&arguments[rangeIndex]&&typeof arguments[rangeIndex].width==='number'){
                w=arguments[rangeIndex].width;limit=typeof limit==='number'&&limit>=0?Math.min(w,limit):w;
            }
            if(!isCount&&typeof limit==='number'&&limit>=0){
                try{if(root.getGraphicsManager().getTextWidth(out,arguments[fontIndex])>limit){fitRejected++;return original.apply(this,arguments);}}
                catch(e){fitRejected++;return original.apply(this,arguments);}
            }
            args=[];for(i=0;i<arguments.length;i++)args[i]=arguments[i];args[textIndex]=out;
            if(isCount&&typeof args[lengthIndex]==='number')args[lengthIndex]=out.length;
            var result=original.apply(this,args);countApplied(s,out);return result;
        };
        hooks++;
    }
    function wrapMessage(){
        if(typeof MessageAnalyzer==='undefined'||typeof MessageAnalyzer.setMessageAnalyzerText!=='function')return;
        var setter=MessageAnalyzer.setMessageAnalyzerText,move=MessageAnalyzer.moveMessageAnalyzer,draw=MessageAnalyzer.drawMessageAnalyzer;
        MessageAnalyzer.setMessageAnalyzerText=function(text){
            var out=value(text),r=setter.call(this,out);
            this.__iaPendingMessage=null;
            if(out!==text){countApplied(text,out);messageApplied++;}
            else if(connected&&ready&&validText(text)&&!own.call(cache,key(text))){
                // Original parser is initialized for callers that immediately
                // inspect it. A bounded pre-presentation hold may replace it
                // once, before the first move/draw; never reset visible text.
                this.__iaPendingMessage={source:text,until:now()+1400};
            }
            return r;
        };
        function resolve(obj){
            var item=obj.__iaPendingMessage,out;
            if(!item)return true;
            out=value(item.source);
            if(out!==item.source){
                obj.__iaPendingMessage=null;
                setter.call(obj,out);countApplied(item.source,out);messageApplied++;return true;
            }
            if(!connected||!ready||now()>=item.until||own.call(cache,key(item.source))){
                obj.__iaPendingMessage=null;return true;
            }
            return false;
        }
        if(typeof move==='function')MessageAnalyzer.moveMessageAnalyzer=function(){
            if(!resolve(this))return MoveResult.CONTINUE;
            return move.apply(this,arguments);
        };
        if(typeof draw==='function')MessageAnalyzer.drawMessageAnalyzer=function(){
            if(!resolve(this))return;
            return draw.apply(this,arguments);
        };
        // Do not defer alternative description paths which synchronously cut
        // pages or build their own text containers from the original parser.
        if(typeof MessageAnalyzer.cutPage==='function'){
            var cut=MessageAnalyzer.cutPage;
            MessageAnalyzer.cutPage=function(){this.__iaPendingMessage=null;return cut.apply(this,arguments);};
        }
        if(typeof MessageAnalyzer.getEnsureText==='function'){
            var get=MessageAnalyzer.getEnsureText;
            MessageAnalyzer.getEnsureText=function(){this.__iaPendingMessage=null;return get.apply(this,arguments);};
        }
        hooks++;
    }
    function drawHud(){
        if(typeof TextRenderer==='undefined')return;
        try{
            var gm=root.getGraphicsManager(),font=TextRenderer.getDefaultFont(),w=root.getGameAreaWidth(),width=Math.min(w-12,gate?310:(expanded?286:192)),x=Math.max(6,w-width-6),height=gate?118:(expanded?130:29);
            gm.fillRange(x,6,width,height,0x14263a,224);
            gm.drawText(x+8,11,connected?'IA Traductora | F10':'IA Traductora | sin enlace',width-12,0xffffff,255,font);
            if(gate){
                gm.drawText(x+8,36,'Preparando: '+Math.max(0,Math.ceil((25000-(now()-gate))/1000))+' s',width-12,0xffffff,255,font);
                gm.drawText(x+8,59,'Listos: '+accepted+' | Pendientes: '+pending,width-12,0xffffff,255,font);
                gm.drawText(x+8,82,'Aceptar / Cancelar: continuar',width-12,0xffffff,255,font);
            }else if(expanded){
                gm.drawText(x+8,36,'Listos: '+accepted+' | Pendientes: '+pending,width-12,0xffffff,255,font);
                gm.drawText(x+8,59,'Capturados: '+observed+' | Aplicados: '+applied,width-12,0xffffff,255,font);
                gm.drawText(x+8,82,'Recibidos: '+replyRows+' | No caben: '+fitRejected,width-12,0xffffff,255,font);
                gm.drawText(x+8,105,'OPUS aplicado: '+replyApplied+' | Fallos: '+(errors+replyErrors),width-12,0xffffff,255,font);
            }
            hud++;
        }catch(e){}
    }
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
            wrapMessage();
            if(typeof TitleCommand!=='undefined'){
                var commands=[TitleCommand.NewGame,TitleCommand.Continue],i;
                for(i=0;i<commands.length;i++)if(commands[i]&&typeof commands[i].openCommand==='function'){
                    (function(obj){var open=obj.openCommand;obj.openCommand=function(){var r=open.apply(this,arguments);startGate();return r;};})(commands[i]);hooks++;
                }
            }
        }
        return setup.apply(this,arguments);
    };
    ScriptCall_Move=function(scene,commandType){
        tick();
        if(typeof SceneType!=='undefined'&&(scene===SceneType.REST||scene===SceneType.BATTLESETUP||scene===SceneType.FREE))startGate();
        if(holding()&&typeof MoveResult!=='undefined')return MoveResult.CONTINUE;
        return move.apply(this,arguments);
    };
    ScriptCall_Draw=function(scene,layer,commandType){
        var r=draw.apply(this,arguments);
        if(layer===1)try{if(scene===root.getCurrentScene())drawHud();}catch(e){}
        return r;
    };
})();
