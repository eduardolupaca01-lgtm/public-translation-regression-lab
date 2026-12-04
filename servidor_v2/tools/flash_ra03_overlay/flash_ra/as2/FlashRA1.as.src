// Independent Servidor AVM1 adapter. Game bytes and editable fields remain unchanged.
class FlashRA1 {
    var root:MovieClip;
    var game:MovieClip;
    var panel:MovieClip;
    var badge:MovieClip;
    var fields:Array;
    var todo:Array;
    var cursor:Number=0;
    var nextWalk:Number=0;
    var nextTick:Number=0;
    var started:Number;
    var lastActivity:Number;
    var pollAt:Number=0;
    var pollGeneration:Number=0;
    var busy:Boolean=false;
    var serial:Number=0;
    var base:String;
    var ticket:String;
    var lang:String="auto";
    var cache:Object;
    var pending:Array;
    var sent:Object;
    var after:Number=0;
    var observed:Number=0;
    var applied:Number=0;
    var excluded:Number=0;
    var clipped:Number=0;
    var failures:Number=0;
    var maxPass:Number=0;
    var detailed:Boolean=false;
    var dismissed:Boolean=false;
    var preparationDone:Boolean=false;
    var loaded:Boolean=false;
    var state:Object;
    var keys:Object;
    var label:TextField;
    var resume:MovieClip;
    var widthGame:Number=800;
    var heightGame:Number=600;

    static function main(mc:MovieClip):Void {mc.__ia_controller=new FlashRA1(mc);}
    function FlashRA1(mc:MovieClip) {
        root=mc;base=String(root.base);ticket=String(root.ticket);
        if(base.indexOf("http://127.0.0.1:")!=0||ticket.length!=64)return;
        for(var j:Number=0;j<ticket.length;j++)if("0123456789abcdef".indexOf(ticket.charAt(j))<0)return;
        widthGame=Number(root.w);heightGame=Number(root.h);
        if(!(widthGame>=100&&widthGame<=8192))widthGame=800;
        if(!(heightGame>=100&&heightGame<=8192))heightGame=600;
        Stage.scaleMode="showAll";Stage.align="";
        fields=[];todo=[];cache={};pending=[];sent={};
        state={phase:"iniciando",ready:0,pending:0,memory:0,rejected:0,prepared:0,inventory_complete:false};
        started=getTimer();lastActivity=started;
        game=root.createEmptyMovieClip("__ia_flash_game",0);game._lockroot=true;
        makeHud();
        var self:FlashRA1=this;
        keys={onKeyDown:function(){if(Key.getCode()==121){self.detailed=!self.detailed;self.draw();}}};
        Key.addListener(keys);
        var listener:Object={onLoadInit:function(target:MovieClip){self.loaded=true;self.nextWalk=0;},onLoadError:function(){self.state.phase="FLASH_GAME_LOAD_FAILED";self.failures++;}};
        var loader:MovieClipLoader=new MovieClipLoader();
        loader.addListener(listener);
        // Retain loader and listener until game assets have finished loading.
        root.__ia_loader=loader;root.__ia_listener=listener;
        loader.loadClip(base+"/"+ticket+"/game/"+String(root.entry),game);
        root.onEnterFrame=function(){self.tick();};
    }
    function button(parent:MovieClip,name:String,title:String,x:Number,y:Number,w:Number,fn:Function):MovieClip {
        var b:MovieClip=parent.createEmptyMovieClip(name,parent.getNextHighestDepth());
        b._x=x;b._y=y;b.beginFill(0x263849,95);b.moveTo(0,0);b.lineTo(w,0);b.lineTo(w,25);b.lineTo(0,25);b.endFill();
        b.createTextField("caption",1,3,2,w-6,23);
        b.caption.text=title;b.caption.selectable=false;
        b.caption.setTextFormat(new TextFormat("_sans",13,0xffffff));
        b.onRelease=fn;
        return b;
    }
    function makeHud():Void {
        var self:FlashRA1=this;
        panel=root.createEmptyMovieClip("__ia_flash_hud",1048570);
        panel._x=Math.max(0,widthGame-447);panel._y=37;
        panel.beginFill(0x101923,94);panel.moveTo(0,0);panel.lineTo(440,0);panel.lineTo(440,244);panel.lineTo(0,244);panel.endFill();
        panel.createTextField("label",1,7,6,426,143);label=panel.label;
        label.multiline=true;label.wordWrap=true;label.selectable=false;
        resume=button(panel,"resume","Continuar sin esperar",7,150,425,function(){self.dismissed=true;});
        button(panel,"copy","Copiar diagnostico",7,179,425,function(){System.setClipboard(self.diagnostic());});
        button(panel,"auto","Automatico",7,210,138,function(){self.mode("auto");});
        button(panel,"en","Ingles",150,210,138,function(){self.mode("en");});
        button(panel,"ja","Japones",293,210,138,function(){self.mode("ja");});
        badge=button(root,"__ia_flash_badge","IA Traductora | F10",Math.max(0,widthGame-175),5,170,function(){self.detailed=!self.detailed;});
    }
    function mode(value:String):Void {lang=value;pending=[];sent={};}
    function diagnostic():String {
        return "[FLASH RA03 AVM1] "+state.phase+"\nListos: "+state.ready+" | Memoria: "+state.memory+" | Pendientes: "+state.pending+
        "\nCapturados: "+observed+" | Aplicados: "+applied+" | Excluidos: "+excluded+"\nNo caben: "+clipped+" | Fallos: "+failures+
        "\nPreparados: "+state.prepared+" | Campos: "+fields.length+"\nIdioma: "+lang+" | F10: cerrar panel";
    }
    function draw():Void {
        var remaining:Number=25-Math.floor((getTimer()-started)/1000);
        var preparing:Boolean=!dismissed&&!preparationDone&&remaining>0;
        if(loaded&&state.inventory_complete=="true"&&Number(state.pending)==0&&pending.length==0&&getTimer()-lastActivity>=2000)preparing=false;
        if(!preparing)preparationDone=true;
        panel._visible=detailed||preparing;resume._visible=preparing;
        label.text=(preparing?"Preparacion inicial: "+remaining+" s (opcional)\n":"")+diagnostic();
        label.setTextFormat(new TextFormat("_sans",13,0xffffff));
    }
    function visible(t:TextField):Boolean {
        var o:Object=t;
        for(var j:Number=0;o!=undefined&&j<100;j++){if(o._visible==false||o._alpha<=1)return false;o=o._parent;}
        return t._parent!=undefined;
    }
    function discover(mc:MovieClip):Void {
        for(var key:String in mc) {
            var obj:Object=mc[key];
            if(obj instanceof TextField) {
                if(obj.__ia_flash_slot!=undefined)continue;
                if(fields.length>=4096)continue;
                var slot:Object={field:obj,source:"",output:"",changed:getTimer(),blocked:"",excluded:false};
                obj.__ia_flash_slot=slot;fields.push(slot);
            } else if(typeof(obj)=="movieclip"&&obj!=mc&&obj!=root&&obj!=panel&&obj!=badge&&todo.length<12000) {
                if(obj.__ia_flash_walk!=serial){obj.__ia_flash_walk=serial;todo.push(obj);}
            }
        }
    }
    function tick():Void {
        var now:Number=getTimer();
        if(loaded&&now>=nextTick){
            var begin:Number=now;var n:Number=0;
            if(todo.length==0&&now>=nextWalk){serial++;todo.push(game);game.__ia_flash_walk=serial;for(var level:Number=1;level<=32;level++){var extra:Object=eval("_level"+level);if(typeof(extra)=="movieclip"&&extra!=root&&extra!=game){extra.__ia_flash_walk=serial;todo.push(extra);}}nextWalk=now+1500;}
            while(todo.length>0&&n++<40&&getTimer()-begin<2){var c:MovieClip=MovieClip(todo.shift());if(c!=undefined)discover(c);}
            n=0;
            while(fields.length>0&&n++<64&&getTimer()-begin<3){
                if(cursor>=fields.length)cursor=0;
                var s:Object=fields[cursor++];
                if(s.field._parent==undefined){fields.splice(--cursor,1);continue;}
                visit(s,now);
            }
            maxPass=Math.max(maxPass,getTimer()-begin);nextTick=now+50;
        }
        if(busy&&now-pollAt>12000){pollGeneration++;busy=false;failures++;state.phase="FLASH_BRIDGE_TIMEOUT";sent={};}
        if(!busy&&now-pollAt>=300)poll();
        draw();
    }
    function visit(s:Object,now:Number):Void {
        var t:TextField=s.field;
        if(t.type=="input"||t.password||(t.variable!=undefined&&t.variable!="")){if(!s.excluded){excluded++;s.excluded=true;}return;}
        if(!visible(t))return;
        var current:String=t.text;
        if(s.output!=""&&current==s.output)return;
        if(current!=s.source){
            s.source=current;s.output="";s.changed=now;s.blocked="";
            s.format=t.getTextFormat();s.embed=t.embedFonts;
        }
        if(now-s.changed<200||current.length<2||current.length>4800)return;
        var key:String=lang+"\n"+current;
        if(cache[key]!=undefined){
            var out:String=cache[key];
            if(out==""||out==current)return;
            var fit:String=key+":"+t._width+":"+t._height;
            if(s.blocked==fit)return;
            var html:String=t.htmlText.toLowerCase();
            if(html.indexOf("<a ")>=0||html.indexOf("<img")>=0){if(!s.excluded){excluded++;s.excluded=true;}return;}
            if(t.text!=current||t.type=="input"||(t.variable!=undefined&&t.variable!=""))return;
            t.text=out;t.setTextFormat(s.format);
            // Device fonts avoid missing Spanish glyphs in embedded subsets.
            if(t.embedFonts){var f:TextFormat=t.getTextFormat();f.font="_sans";t.embedFonts=false;t.setTextFormat(f);}
            var size:Number=Number(s.format.size);
            for(var j:Number=0;j<5&&(t.textHeight>t._height+2||!t.wordWrap&&t.textWidth>t._width+2);j++){
                var f:TextFormat=t.getTextFormat();f.size=Math.max(8,size*(0.95-0.05*j));t.setTextFormat(f);
            }
            if(t.textHeight>t._height+2||!t.wordWrap&&t.textWidth>t._width+2){
                t.text=current;t.embedFonts=s.embed;t.setTextFormat(s.format);s.blocked=fit;clipped++;return;
            }
            s.output=out;applied++;
        }else if(sent[key]==undefined&&pending.length<256){
            sent[key]=true;pending.push(current);observed++;lastActivity=now;
        }
    }
    function poll():Void {
        busy=true;pollAt=getTimer();var generation:Number=++pollGeneration;
        var request:LoadVars=new LoadVars();
        request.version=1;request.language=lang;request.after=after;
        var batch:Array=pending.splice(0,16);request.count=batch.length;
        for(var j:Number=0;j<batch.length;j++)request["t"+j]=batch[j];
        request.observed=observed;request.applied=applied;request.excluded=excluded;request.clipped=clipped;
        request.failures=failures;request.fields=fields.length;request.max_capture_ms=maxPass;request.game_loaded=loaded?"true":"false";
        var response:LoadVars=new LoadVars();var self:FlashRA1=this;var requestLang:String=lang;
        response.onLoad=function(ok:Boolean){
            if(self.pollGeneration!=generation)return;
            self.busy=false;
            if(!ok||this.phase==undefined){self.failures++;self.state.phase="FLASH_BRIDGE_UNREACHABLE";self.sent={};return;}
            self.state=this;
            var retries:Number=Number(this.retry_count);
            if(retries>=0&&retries<=16)for(var k:Number=0;k<retries;k++)delete self.sent[requestLang+"\n"+this["retry"+k]];
            var count:Number=Number(this.count);
            if(count<0||count>64){self.failures++;return;}
            for(var j:Number=0;j<count;j++){
                var source:String=this["s"+j];var out:String=this["o"+j];var language:String=this["l"+j];
                if(source!=undefined&&out!=undefined)self.cache[language+"\n"+source]=out;
                self.after=Math.max(self.after,Number(this["i"+j]));
            }
        };
        request.sendAndLoad(base+"/"+ticket+"/api-avm1",response,"POST");
    }
}
