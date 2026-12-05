/* Servidor SRPG RA12 - bounded request/reply native display bridge.
 * No full cache read on the game's main thread. Original game values, save
 * objects, controls and progressive messages remain native.
 */
(function(){
    var base='IA Traductora\\SRPG\\live\\',fs=null,session='',seq=0,rev=0;
    var cache={},queue={},order=[],warmName='-',warmLoaded={},warmSources={},warmSeen={},outputs={},warmBudget=3,observed=0,applied=0,hud=0,hooks=0;
    var lastTick=0,lastSend=0,lastToggle=0,expanded=false,ready=false,scanDone=false,initialDone=false;
    var accepted=0,pending=0,errors=0,gate=0,gateUsed=false,ack='',connected=false,lastHeartbeat=0;
    var replyRows=0,replyErrors=0,fitRejected=0,lookupHits=0,messageApplied=0,maxTick=0,replyBytes=0,toggles=0,replyApplied=0,replyReads=0,replyHeaderErrors=0,replyMissing=0,replyUnique=0,appliedSources={},warmReads=0,warmHits=0,warmUnique=0,warmErrors=0,scrollApplied=0,latePages=0,lateUnique=0,lateSeen={},messageMissing=0,fitUnique=0,fitSeen={},sceneHint=0,mapHint=0,fitRecovered=0,fitRecoveredSeen={},fontTable=null,fitCache={},fitCacheSize=0,focused='',focusAt=0,focusSent=0,lateFailures={},lateWaiting=0,lateControls=0,lateGeometry=0,lateParser=0,lateFit=0,pageRequested=0,pageApplied=0,pageUnique=0,terminalIndex=0,pageSeen={},terminalSeen={};
    var own=Object.prototype.hasOwnProperty,cap=98304;
    function now(){return (new Date()).getTime();}
    function canonical(s){return s.replace(/\r\n/g,'\n').replace(/\r/g,'\n');}
    function key(s){return '$'+canonical(s);}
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
    var technicalTerms={"オン":"Sí","オフ":"No","高速":"Alta","普通":"Normal","低速":"Baja","瞬時":"Instant.","早送り":"Rápido","なし":"No","攻撃":"Ataque","命中":"Acierto","必殺":"Crítico","射程":"Alcance","耐久":"Durab.","所持":"En stock","守備":"Defensa","魔力":"Magia","力":"Fuerza","技":"Destreza","速さ":"Veloc.","幸運":"Suerte","魔防":"Def. mag.","移動":"Mov.","体格":"Constit.","修理":"Reparar","強化":"Mejorar","売却":"Vender","購入":"Comprar","武器強化":"Mejorar armas","アイテム修理":"Reparar objetos","物資補給":"Suministros","治療薬":"Medicina","ヒールミスト":"Bruma curativa","リペアハンマー":"Martillo reparador","戦闘画面の拡大":"Ampliar combate","リアル戦闘形式":"Combate animado","オートカーソル":"Cursor auto.","オートターンエンド":"Fin turno auto.","敵ターンスキップ":"Omitir turno rival","敵ユニットスピード":"Veloc. enemigo","ユニットスピード":"Veloc. unidad","マップのグリッド":"Cuadrícula","BGMの音量":"Vol. música","SEの音量":"Vol. efectos","情報収集":"Información","獲得ゴールド":"Oro obtenido","獲得ボーナス":"Bonos obtenidos","獲得アイテム":"Objetos obtenidos","ボーナスポイント":"Puntos de bonificación","アイテムの使用":"Usar objeto","アイテム交換":"Cambiar objetos","ストック交換":"Cambiar almacén","ユニット入替":"Cambiar unidades","ステータス確認":"Ver estado","身支度":"Equipamiento","チュートリアル":"Tutorial","確認":"Confirmar","はい":"Sí","いいえ":"No","キャンセル":"Cancelar"};
    function localTerm(s){
        if(own.call(technicalTerms,s))return technicalTerms[s];
        var numbered=s.match(/^(.+?)(\s*[-\u2013]\s*\d+)$/);
        if(numbered&&own.call(technicalTerms,numbered[1]))return technicalTerms[numbered[1]]+numbered[2];
        var m=s.match(/^([【\[\u2605\u2606≪《「『]*)(.*?)([】\]\u2605\u2606≫》」』]*)$/);
        if(!m)return null;
        if(own.call(terms,m[2]))return m[1]+terms[m[2]]+m[3];
        var ch=m[2].match(/^([一二三四五六七八九十])章から始める$/),n;
        if(ch){n='一二三四五六七八九十'.indexOf(ch[1])+1;return m[1]+'Desde el cap. '+n+m[3];}
        return null;
    }
    function remember(s){
        if(!validText(s)||!connected||own.call(outputs,key(s))||own.call(cache,key(s))||own.call(queue,key(s))||order.length>=512)return;
        s=canonical(s);queue[key(s)]=true;order.push(s);observed++;
    }
    function value(s,important){
        if(!validText(s))return s;
        var k=key(s),local=localTerm(s),out;
        if(own.call(outputs,k))return s;
        if(local){lookupHits++;outputs[key(local)]=true;return local;}
        if(!own.call(cache,k))warmLookup(canonical(s),important);
        if(own.call(cache,k)){
            out=cache[k];
            if(out){lookupHits++;if(own.call(warmSources,k))warmHits++;return canonical(out);}
            return s;
        }
        remember(s);return s;
    }
    function focusText(s){if(validText(s)){focused=canonical(s);focusAt=now();}}
    function countApplied(s,out){
        applied++;
        if(own.call(cache,key(s))&&cache[key(s)]===out&&out!==s&&!localTerm(s)){
            if(own.call(warmSources,key(s))){
                if(!own.call(warmSeen,key(s))){warmSeen[key(s)]=true;warmUnique++;}
            }else{replyApplied++;if(!own.call(appliedSources,key(s))){appliedSources[key(s)]=true;replyUnique++;}}
        }
    }
    function unhex(h){
        if(h.length>48000||h.length%4||/[^0-9a-f]/.test(h))return null;
        var parts=[],i;
        for(i=0;i<h.length;i+=4)parts.push(String.fromCharCode(parseInt(h.substr(i,4),16)));
        return parts.join('');
    }
    // Legacy JScript differs from modern JS on regex split and empty
    // matches. Parse literal LF/CRLF records; an explicit END frame marker
    // proves completeness without depending on a trailing empty element.
    function records(raw){
        var rows=[],p=0,n,line;
        if(typeof raw!=='string'||!raw.length)return null;
        while((n=raw.indexOf('\n',p))>=0){
            line=raw.substring(p,n);p=n+1;
            if(line.charAt(line.length-1)==='\r')line=line.substring(0,line.length-1);
            rows.push(line);
            if(rows.length>34)return null;
        }
        if(p!==raw.length)return null;
        return rows;
    }
    function bucket(s){
        var h=5381,i;for(i=0;i<s.length;i++)h=(h*33+s.charCodeAt(i))>>>0;
        return h%1024;
    }
    function warmLookup(source,important){
        if(warmName==='-'||!connected)return;
        var ident=bucket(source),k='$'+ident,raw,rows,head,n,i,p,s,out;
        if(own.call(warmLoaded,k)||(!important&&warmBudget<=0))return;
        warmBudget--;warmLoaded[k]=true;warmReads++;
        // A single bounded exact bucket, never a full memory scan.
        raw=read(warmName+'\\'+ident+'.txt',32768);
        if(!raw)return;
        rows=records(raw);
        if(!rows||rows.length<3){warmErrors++;return;}
        head=rows[0].split('\t');n=Number(head[2]);
        if(head.length!==3||head[0]!=='SRPG_WARM1'||head[1]!==String(ident)||!/^[0-9]+$/.test(head[2])||n<1||n>32||rows.length!==n+2||rows[rows.length-1]!=='END'){warmErrors++;return;}
        for(i=1;i<=n;i++){
            p=rows[i].split('\t');if(p.length!==2){warmErrors++;continue;}
            s=unhex(p[0]);out=unhex(p[1]);
            if(s===null||!validText(s)||bucket(s)!==ident||!out||out.length>12000||s===out){warmErrors++;continue;}
            if(!own.call(cache,key(s))||!cache[key(s)]){
                cache[key(s)]=canonical(out);warmSources[key(s)]=true;outputs[key(out)]=true;
                delete queue[key(s)];
            }
        }
        var left=[];for(i=0;i<order.length;i++)if(own.call(queue,key(order[i])))left.push(order[i]);order=left;
    }
    function receive(expected){
        replyReads++;
        var raw=read('reply.txt',cap);
        if(!raw){replyMissing++;return;}
        replyBytes+=raw.length;
        var rows=records(raw),head,v,count,i,fields,s,out,seen={};
        if(!rows||rows.length<2){replyHeaderErrors++;return;}
        head=rows[0].split('\t');v=Number(head[2]);count=Number(head[3]);
        if(head.length!==4||head[0]!=='SRPG_LIVE_REPLY3'||head[1]!==session||
            !/^[0-9]+$/.test(head[2])||v!==expected||v<=rev||
            !/^[0-9]+$/.test(head[3])||count<1||count>32||
            rows.length!==count+2||rows[rows.length-1]!=='END'){
            replyHeaderErrors++;return;
        }
        for(i=1;i<=count;i++){
            fields=rows[i].split('\t');
            if(fields.length!==2){replyErrors++;continue;}
            s=unhex(fields[0]);out=fields[1]==='-'?'':unhex(fields[1]);
            if(s===null||!validText(s)||out===null||out.length>12000||own.call(seen,key(s))){replyErrors++;continue;}
            seen[key(s)]=true;
            if(!own.call(cache,key(s))||(!cache[key(s)]&&out)){
                cache[key(s)]=canonical(out);replyRows++;if(out)outputs[key(out)]=true;
            }
            delete queue[key(s)];
        }
        // Acknowledge only a structurally complete frame. Invalid individual
        // rows are isolated and remain eligible for a later visible request.
        rev=v;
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
            if(h.length===12&&(/^(?:-|warm-[0-9a-f]{16})$/).test(h[11])&&h[0]==='SRPG_LIVE3'&&/^[0-9a-f]{32}$/.test(h[1])&&/^[0-9]+$/.test(h[10])&&Math.abs(t-Number(h[10]))<6000){
                if(session!==h[1]){session=h[1];seq=0;rev=0;lastToggle=Number(h[9]);gateUsed=false;ack='';cache={};queue={};order=[];appliedSources={};warmLoaded={};warmSources={};warmSeen={};outputs={};}
                connected=true;lastHeartbeat=t;scanDone=h[3]==='1';initialDone=h[4]==='1';
                if(warmName!==h[11]){warmName=h[11];warmLoaded={};}
                accepted=Number(h[5])||0;pending=Number(h[6])||0;errors=Number(h[7])||0;ready=h[8]==='1';
                if(Number(h[9])!==lastToggle){
                    var delta=Number(h[9])-lastToggle;
                    if(delta>0&&delta%2){expanded=!expanded;toggles++;}
                    lastToggle=Number(h[9]);
                }
                if(Number(h[2])>rev)receive(Number(h[2]));
            }
        }
        if(t-lastHeartbeat>6000){connected=false;gate=0;return;}
        if(t-lastSend>=(order.length?250:500)){
            lines=[];refs=[];var included={};
            // Report the current full message even on a warm cache hit.
            // This lets the worker prepare following event messages before
            // the player advances. The frame carries at most eight strings.
            if(focused&&t-focusAt<12000)try{lines.push(encodeURIComponent(focused));refs.push(focused);included[key(focused)]=true;focusSent++;}catch(ignore){}
            n=Math.min(8,order.length);
            for(i=0;i<n&&lines.length<8;i++){
                s=order.shift();order.push(s);
                if(own.call(included,key(s)))continue;
                try{lines.push(encodeURIComponent(s));refs.push(s);included[key(s)]=true;}catch(ignore){}
            }
            var next=seq+1;
            var head=['SRPG_LIVE_REQUEST3',session,next,lines.length,observed,applied,hud,hooks,ack||'none',replyRows,replyErrors,fitRejected,lookupHits,messageApplied,maxTick,replyBytes,toggles,replyApplied,rev,replyReads,replyHeaderErrors,replyMissing,replyUnique,warmReads,warmHits,warmUnique,warmErrors,scrollApplied,latePages,lateUnique,messageMissing,fitUnique,sceneHint,mapHint,fitRecovered,lateWaiting,lateControls,lateGeometry,lateParser,lateFit,focusSent,pageRequested,pageApplied,pageUnique,terminalIndex].join('\t');
            if(write('requests.txt',head+'\n'+lines.join('\n')+(lines.length?'\n':''))){
                seq=next;lastSend=t;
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
    function getFontTable(){
        if(fontTable!==null)return fontTable;
        fontTable={};var raw=read('fit-fonts.txt',8192),rows=records(raw),h,i,a,b;
        if(!rows||rows.length<2)return fontTable;
        h=rows[0].split('\t');
        if(h.length!==2||h[0]!=='SRPG_FIT1'||Number(h[1])!==rows.length-2||rows[rows.length-1]!=='END')return fontTable;
        for(i=1;i<rows.length-1;i++){
            a=rows[i].split('\t');if(a.length!==3||!/^\d{1,5}$/.test(a[0])||!/^\d{1,2}$/.test(a[1]))continue;
            b=a[2].split(',');if(b.length>8)continue;
            fontTable['$'+a[0]]={size:Number(a[1]),choices:b};
        }
        return fontTable;
    }
    function fitFont(font,out,limit){
        try{
            var id=font.getId(),size=font.getSize(),data=getFontTable()['$'+id],list,i,p,n,f,k=id+'|'+limit+'|'+out;
            if(!data||data.size!==size||font.isPrivate())return null;
            if(own.call(fitCache,k))return fitCache[k];
            list=root.getBaseData().getFontList();f=null;
            for(i=0;i<data.choices.length;i++){
                p=data.choices[i].split(':');if(p.length!==2||!/^\d{1,5}$/.test(p[0])||!/^\d{1,2}$/.test(p[1]))continue;
                n=Number(p[1]);if(n<12||n>=size||n*100<size*72)continue;
                var candidate=list.getDataFromId(Number(p[0]));
                if(candidate&&candidate.getSize()===n&&!candidate.isPrivate()&&root.getGraphicsManager().getTextWidth(out,candidate)<=limit){f=candidate;break;}
            }
            if(fitCacheSize<2048){fitCache[k]=f;fitCacheSize++;}
            return f;
        }catch(e){return null;}
    }
    function rejectFit(s){fitRejected++;if(!own.call(fitSeen,key(s))){fitSeen[key(s)]=true;fitUnique++;}}
    // The original width parameter is a pixel limit. A range also has its
    // own width. Do not arbitrarily enlarge a menu or overwrite neighbors.
    function wrapDraw(name,textIndex,lengthIndex,fontIndex,isCount,rangeIndex){
        if(typeof TextRenderer==='undefined'||typeof TextRenderer[name]!=='function')return;
        var original=TextRenderer[name];
        TextRenderer[name]=function(){
            var s=arguments[textIndex],out,limit,args,i,w,chosen=null;
            if(!validText(s))return original.apply(this,arguments);
            if(isCount&&typeof arguments[lengthIndex]==='number'&&arguments[lengthIndex]<s.length){remember(s);return original.apply(this,arguments);}
            out=value(s);
            if(out===s)return original.apply(this,arguments);
            limit=arguments[lengthIndex];
            if(rangeIndex>=0&&arguments[rangeIndex]&&typeof arguments[rangeIndex].width==='number'){
                w=arguments[rangeIndex].width;limit=typeof limit==='number'&&limit>=0?Math.min(w,limit):w;
            }
            if(!isCount&&typeof limit==='number'&&limit>=0){
                try{if(root.getGraphicsManager().getTextWidth(out,arguments[fontIndex])>limit){
                    chosen=fitFont(arguments[fontIndex],out,limit);
                    if(!chosen){rejectFit(s);return original.apply(this,arguments);}
                    if(!own.call(fitRecoveredSeen,key(s))){fitRecoveredSeen[key(s)]=true;fitRecovered++;}
                }}
                catch(e){rejectFit(s);return original.apply(this,arguments);}
            }
            args=[];for(i=0;i<arguments.length;i++)args[i]=arguments[i];args[textIndex]=out;
            if(chosen)args[fontIndex]=chosen;
            if(isCount&&typeof args[lengthIndex]==='number')args[lengthIndex]=out.length;
            var result=original.apply(this,args);countApplied(s,out);return result;
        };
        hooks++;
    }
    function wrapMessage(){
        if(typeof MessageAnalyzer==='undefined'||typeof MessageAnalyzer.setMessageAnalyzerText!=='function')return;
        var setter=MessageAnalyzer.setMessageAnalyzerText;
        MessageAnalyzer.setMessageAnalyzerText=function(text){
            // No per-dialog pause and no parser reset. Prefetched memory
            // is available before a scene; a cache miss renders normally.
            focusText(text);
            var out=value(text,true),r=setter.call(this,out);
            if(out!==text){countApplied(text,out);messageApplied++;}
            else if(validText(text)&&!own.call(outputs,key(text)))messageMissing++;
            return r;
        };
        hooks++;
    }
    // SRPG's CoreAnalyzer draws formatted glyphs directly, bypassing
    // TextRenderer. A late result may be presented on a completely revealed
    // normal dialogue page, without moving or resetting the original parser.
    // Only plain text and balanced native color controls qualify.
    function lateFailure(reason,s){
        var k=reason+'|'+key(s);
        if(own.call(lateFailures,k))return;
        lateFailures[k]=true;
        if(reason==='waiting')lateWaiting++;
        else if(reason==='controls')lateControls++;
        else if(reason==='geometry')lateGeometry++;
        else if(reason==='parser')lateParser++;
        else if(reason==='fit')lateFit++;
    }
    function colorLines(s){
        if(typeof s!=='string'||s.length>4800)return null;
        s=canonical(s);
        // Native color spans can legitimately continue across a line or page.
        // Strip only the native visual-inert wait markers for a detached
        // page. The live parser still executes all original timing.
        s=s.replace(/\\(?:wa\[[0-9]{1,5}\]|[._])/g,'');
        if(s.replace(/\\C\[[0-9]{1,3}\]/g,'').indexOf('\\')>=0)return null;
        var rows=s.split('\n'),out=[],i,line,tokens,active=0,j;
        for(i=0;i<rows.length;i++){
            line=rows[i];tokens=line.match(/\\C\[[0-9]{1,3}\]/g)||[];
            out.push({raw:line,text:line.replace(/\\C\[[0-9]{1,3}\]/g,''),tokens:tokens.join('|'),initial:active});
            for(j=0;j<tokens.length;j++)active=Number(tokens[j].substring(3,tokens[j].length-1));
        }
        return out;
    }
    function wrapCore(){
        if(typeof CoreAnalyzer==='undefined'||typeof CoreAnalyzer.setCoreAnalyzerData!=='function'||typeof CoreAnalyzer.drawCoreAnalyzer!=='function')return;
        var set=CoreAnalyzer.setCoreAnalyzerData,draw=CoreAnalyzer.drawCoreAnalyzer;
        CoreAnalyzer.setCoreAnalyzerData=function(text,info){
            if(!own.call(outputs,key(typeof text==='string'?text:'')))focusText(text);
            var out=value(text,true);
            this.__iaSource=out===text&&validText(text)&&!own.call(outputs,key(text))?text:null;
            this.__iaShadow=null;this.__iaShadowKey='';this.__iaShadowLines=null;this.__iaShadowOut=null;this.__iaShadowWidth=0;this.__iaPageLines=null;this.__iaPage=null;
            if(out!==text){countApplied(text,out);messageApplied++;}
            return set.call(this,out,info);
        };
        function pageDescriptor(obj,source,lines){
            if(obj.__iaPageLines===lines)return obj.__iaPage;
            obj.__iaPageLines=lines;obj.__iaPage=null;
            var src=colorLines(source),idx={},offset=0,i,j,at,start=-1,matches=0,last,raw=[];
            if(!src){lateFailure('controls',source);return null;}
            for(i=0;i<src.length;i++){idx['$'+offset]=i;offset+=src[i].text.length+1;}
            function matchesRow(i,j){
                var text=lines[j].text;
                // The native final-row extraction can include one terminal LF.
                if(typeof text!=='string')return false;
                if(text===src[i].text)return true;
                return j===lines.length-1&&i===src.length-2&&src[i+1].text===''&&text===src[i].text+'\n';
            }
            at=idx['$'+lines[0].baseIndex];
            if(typeof at==='number'&&at+lines.length<=src.length){
                start=at;
                for(i=0;i<lines.length;i++)if(!matchesRow(start+i,i)||idx['$'+lines[i].baseIndex]!==start+i){start=-1;break;}
            }
            if(start<0){
                for(i=0;i+lines.length<=src.length;i++){
                    for(j=0;j<lines.length;j++)if(!matchesRow(i+j,j))break;
                    if(j===lines.length){start=i;matches++;}
                    if(matches>1)break;
                }
                if(matches!==1){lateFailure('parser',source);return null;}
            }
            last=start+lines.length;
            // Blank trailing rows have no visual content. A standalone
            // presentation must not let the native parser duplicate them.
            while(last>start&&src[last-1].raw==='')last--;
            if(last<=start)return null;
            for(i=start;i<last;i++)raw.push(src[i].raw);
            if(src[start].initial)raw[0]='\\C['+src[start].initial+']'+raw[0];
            var active=0,joined=raw.join('\n'),tokens=joined.match(/\\C\[[0-9]{1,3}\]/g)||[];
            for(i=0;i<tokens.length;i++)active=Number(tokens[i].substring(3,tokens[i].length-1));
            if(active)joined+='\\C[0]';
            obj.__iaPage={src:src,start:start,last:last,text:joined};
            if(joined!==canonical(source)&&validText(joined)&&!(own.call(cache,key(source))&&cache[key(source)]&&colorLines(cache[key(source)]))){
                focusText(joined);remember(joined);pageRequested++;
            }
            return obj.__iaPage;
        }
        function latePage(obj){
            var source=obj.__iaSource,k=typeof source==='string'?key(source):'',out;
            if(!source||typeof createObject!=='function')return null;
            var lines=obj._textLineArray,info=obj._parserInfo,i,j,n;
            if(!lines||!lines.length||!info||!info.defaultFont){lateFailure('parser',source);return null;}
            var page=pageDescriptor(obj,source,lines);
            if(!page)return null;
            // The real host advances one final step after READBLOCK/ENDTEXT:
            // only the final row may be exactly length+1. Other incomplete
            // or out-of-bounds indices never qualify.
            for(i=0;i<lines.length;i++){
                var length=lines[i].text.length,current=lines[i].currentIndex;
                if(current===length)continue;
                if(i===lines.length-1&&current===length+1){
                    var terminalKey=k+'|'+lines[0].baseIndex;
                    if(!own.call(terminalSeen,terminalKey)){terminalSeen[terminalKey]=true;terminalIndex++;}
                }else return null;
            }
            var full=own.call(cache,k)?cache[k]:null,partial=false,selected=source;
            if(full&&colorLines(full)){
                out=full;
            }else{
                var pageKey=key(page.text);
                if(!own.call(cache,pageKey))warmLookup(canonical(page.text),true);
                if(own.call(cache,pageKey)&&cache[pageKey]){
                    out=cache[pageKey];selected=page.text;partial=key(selected)!==k;
                }else{
                    lateFailure('waiting',source);return null;
                }
            }
            if(!(obj.__iaWidth>0)){lateFailure('geometry',source);return null;}
            if(obj.__iaShadow&&obj.__iaShadowLines===lines&&obj.__iaShadowOut===out&&obj.__iaShadowWidth===obj.__iaWidth)return obj.__iaShadow;
            var src=partial?colorLines(selected):page.src,dst=colorLines(out),rows=[],start=partial?0:page.start,last=partial?(src?src.length:0):page.last;
            if(!src||!dst||src.length!==dst.length){lateFailure('controls',source);return null;}
            for(i=0;i<src.length;i++){
                if(src[i].tokens!==dst[i].tokens||src[i].initial!==dst[i].initial){lateFailure('controls',source);return null;}
            }
            var font=info.defaultFont,fit=null,gm=root.getGraphicsManager(),maxText='',maxWidth=-1,w;
            for(i=start;i<last;i++){
                n=dst[i];rows.push(n);w=gm.getTextWidth(n.text,font);
                if(w>maxWidth){maxWidth=w;maxText=n.text;}
            }
            if(!rows.length)return null;
            if(maxWidth>obj.__iaWidth){
                fit=fitFont(font,maxText,obj.__iaWidth);
                if(!fit){rejectFit(source);lateFailure('fit',source);return null;}
                for(i=0;i<rows.length;i++)if(gm.getTextWidth(rows[i].text,fit)>obj.__iaWidth){lateFailure('fit',source);return null;}
            }
            var shadow=createObject(CoreAnalyzer),copy={},raw=[];
            for(var prop in info)if(own.call(info,prop))copy[prop]=info[prop];
            if(fit)copy.defaultFont=fit;
            shadow._maxRowCount=rows.length;
            for(i=0;i<rows.length;i++)raw.push(rows[i].raw);
            if(rows[0].initial)raw[0]='\\C['+rows[0].initial+']'+raw[0];
            set.call(shadow,raw.join('\n'),copy);
            if(!shadow._textLineArray||shadow._textLineArray.length!==rows.length){lateFailure('parser',source);return null;}
            for(i=0;i<rows.length;i++){
                if(shadow._textLineArray[i].text!==rows[i].text){lateFailure('parser',source);return null;}
                shadow._textLineArray[i].currentIndex=rows[i].text.length;
            }
            obj.__iaShadow=shadow;obj.__iaShadowLines=lines;obj.__iaShadowOut=out;obj.__iaShadowWidth=obj.__iaWidth;
            latePages++;if(!own.call(lateSeen,k)){lateSeen[k]=true;lateUnique++;}
            if(partial){pageApplied++;if(!own.call(pageSeen,key(selected))){pageSeen[key(selected)]=true;pageUnique++;}}
            return shadow;
        }
        CoreAnalyzer.drawCoreAnalyzer=function(){
            var shadow=null;
            try{shadow=latePage(this);}catch(e){shadow=null;if(this.__iaSource)lateFailure('parser',this.__iaSource);}
            return draw.apply(shadow||this,arguments);
        };
        // Native defineObject may copy inherited methods at class creation.
        // Wrap the concrete message views as well as the base, using the
        // real native window width and layout origin. Do not guess a global
        // screen width for unknown custom message windows.
        function viewGeometry(proto){
            if(!proto||typeof proto.drawMessageView!=='function')return;
            var view=proto.drawMessageView;
            if(view.__iaGeometry)return;
            var wrapped=function(){
                var core=null,previous=0;
                try{
                    core=this._messageAnalyzer.getCoreAnalyzer();
                    previous=core.__iaWidth||0;
                    var layout=this._messageLayout,width=0,ui,pic;
                    if(typeof this.getTextWindowWidth==='function')width=this.getTextWindowWidth();
                    else{
                        ui=layout.getWindowTextUI();pic=ui&&ui.getUIImage();
                        if(pic&&typeof pic.getWidth==='function')width=pic.getWidth();
                    }
                    if(typeof width==='number'&&width>0){
                        core.__iaWidth=Math.max(0,width+layout.getWindowX()-layout.getTextX()-24);
                    }
                }catch(e){}
                try{return view.apply(this,arguments);}finally{if(core)core.__iaWidth=previous;}
            };
            wrapped.__iaGeometry=true;proto.drawMessageView=wrapped;
        }
        if(typeof BaseMessageView!=='undefined')viewGeometry(BaseMessageView);
        if(typeof FaceViewTop!=='undefined')viewGeometry(FaceViewTop);
        if(typeof FaceViewCenter!=='undefined')viewGeometry(FaceViewCenter);
        if(typeof FaceViewBottom!=='undefined')viewGeometry(FaceViewBottom);
        if(typeof TeropView!=='undefined')viewGeometry(TeropView);
        if(typeof StillView!=='undefined')viewGeometry(StillView);
        hooks++;
    }
    function wrapScroll(){
        if(typeof ScrollTextView==='undefined'||typeof ScrollTextView._prepareMemberData!=='function')return;
        var prepare=ScrollTextView._prepareMemberData;
        ScrollTextView._prepareMemberData=function(){
            var result=prepare.apply(this,arguments),s=this._text;focusText(s);var out=value(s,true);
            if(typeof s==='string'&&out!==s){this._text=out;countApplied(s,out);scrollApplied++;}
            return result;
        };
        hooks++;
    }
    function drawHud(){
        if(typeof TextRenderer==='undefined')return;
        try{
            var gm=root.getGraphicsManager(),font=TextRenderer.getDefaultFont(),w=root.getGameAreaWidth(),width=Math.min(w-12,gate?310:(expanded?286:192)),x=Math.max(6,w-width-6),height=gate?118:(expanded?153:29);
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
                gm.drawText(x+8,105,'OPUS distintos: '+replyUnique+' | Memoria: '+warmUnique,width-12,0xffffff,255,font);
                gm.drawText(x+8,128,'Páginas: '+latePages+' | Fallos: '+(errors+replyErrors+replyHeaderErrors+warmErrors),width-12,0xffffff,255,font);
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
            wrapMessage();wrapCore();wrapScroll();
            if(typeof TitleCommand!=='undefined'){
                var commands=[TitleCommand.NewGame,TitleCommand.Continue],i;
                for(i=0;i<commands.length;i++)if(commands[i]&&typeof commands[i].openCommand==='function'){
                    (function(obj){var open=obj.openCommand;obj.openCommand=function(){var r=open.apply(this,arguments);startGate();return r;};})(commands[i]);hooks++;
                }
            }
        }
        tick();return setup.apply(this,arguments);
    };
    ScriptCall_Move=function(scene,commandType){
        warmBudget=3;
        sceneHint=0;mapHint=0;
        try{
            if(typeof SceneType!=='undefined'){
                if(scene===SceneType.TITLE)sceneHint=1;
                else if(scene===SceneType.REST)sceneHint=2;
                else if(scene===SceneType.BATTLESETUP||scene===SceneType.FREE)sceneHint=3;
            }
            if(sceneHint>=2&&typeof root.getCurrentSession==='function'){
                var current=root.getCurrentSession(),map=current&&current.getCurrentMapInfo(),id=map&&map.getId();
                if(typeof id==='number'&&id>=0&&id<=65535&&Math.floor(id)===id)mapHint=id+1;
            }
        }catch(e){}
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
