import flash.display.Sprite;
import flash.display.Loader;
import flash.display.DisplayObject;
import flash.display.DisplayObjectContainer;
import flash.events.Event;
import flash.events.KeyboardEvent;
import flash.events.MouseEvent;
import flash.events.IOErrorEvent;
import flash.events.SecurityErrorEvent;
import flash.text.TextField;
import flash.text.TextFieldType;
import flash.text.TextFormat;
import flash.text.Font;
import flash.net.URLLoader;
import flash.net.URLRequest;
import flash.net.URLRequestMethod;
import flash.system.LoaderContext;
import flash.system.ApplicationDomain;
import flash.system.System;

import haxe.Json;

private class Slot {
 public var field:TextField;
 public var source:String="";
 public var output:String="";
 public var stable:Int=0;
 public var sent:String="";
 public var style:TextFormat;
 public var embed:Bool=false;
 public var oldWrap:Bool=false;
 public var fallback:Bool=false;
 public var scanned:Bool=false;
 public var blocked:String="";
 public function new(f:TextField){field=f;}
}

// Independent Servidor adapter. Does not rewrite ActionScript, saves or input fields.
class FlashRA extends Sprite {
 var loader:Loader;
 var hud:Sprite;
 var label:TextField;
 var badge:Sprite;
 var cont:Sprite;
 var copy:Sprite;
 var fields:Array<Slot>=[];
 var walk:Array<DisplayObject>=[];
 var children:DisplayObjectContainer;
 var childCursor:Int=0;
 var cursor:Int=0;
 var walkIndex:Int=0;
 var nextDiscover:Int=0;
 var nextPoll:Int=0;
 var pollStart:Int=0;
 var busy:Bool=false;
 var request:URLLoader;
 var inFlight:Array<String>=[];
 var inFlightLang:String="auto";
 var after:Int=0;
 var registry:flash.utils.Dictionary=new flash.utils.Dictionary(true);
 var base:String;
 var ticket:String;
 var widthGame:Float=960;
 var heightGame:Float=640;
 var started:Int;
 var ready:Bool=false;
 var detailed:Bool=false;
 var dismissed:Bool=false;
 var preparation:Bool=true;
 var sourceLang:String="auto";
 var observed:Int=0;
 var applied:Int=0;
 var excluded:Int=0;
 var stale:Int=0;
 var clipped:Int=0;
 var fonts:Int=0;
 var failures:Int=0;
 var maxPass:Int=0;
 var state:Dynamic={phase:"iniciando",ready:0,pending:0,memory:0,rejected:0,prepared:0,inventory_complete:false};
 var cache:Map<String,String>=new Map();
 var waiting:Array<String>=[];
 var waitingSet:Map<String,Bool>=new Map();
 var lastActive:Int;

 public static function main(){flash.Lib.current.addChild(new FlashRA());}
 public function new(){super(); addEventListener(Event.ADDED_TO_STAGE,init);}
 function init(e:Event):Void {
  removeEventListener(Event.ADDED_TO_STAGE,init);
  var p=flash.Lib.current.loaderInfo.parameters;
  base=Std.string(p.base); ticket=Std.string(p.ticket);
  // Only the private same-origin loopback bridge is accepted.
  if(!~/^http:\/\/127\.0\.0\.1:[0-9]{1,5}$/.match(base)||!~/^[a-f0-9]{64}$/.match(ticket))return;
  var fps=Std.parseFloat(Std.string(p.fps));if(fps>=1&&fps<=240)stage.frameRate=fps;
  var w=Std.parseFloat(Std.string(p.w)),h=Std.parseFloat(Std.string(p.h));
  if(w>=100&&w<=8192)widthGame=w;if(h>=100&&h<=8192)heightGame=h;
  stage.scaleMode=flash.display.StageScaleMode.SHOW_ALL;stage.align="";
  started=flash.Lib.getTimer();lastActive=started;
  loader=new Loader();addChild(loader);
  loader.contentLoaderInfo.addEventListener(Event.COMPLETE,function(_){ready=true;state.phase="descubriendo";walk=[stage];nextDiscover=0;});
  loader.contentLoaderInfo.addEventListener(IOErrorEvent.IO_ERROR,function(_){state.phase="FLASH_GAME_LOAD_FAILED";failures++;});
  loader.contentLoaderInfo.addEventListener(SecurityErrorEvent.SECURITY_ERROR,function(_){state.phase="FLASH_GAME_SANDBOX_DENIED";failures++;});
  var ctx=new LoaderContext(false,new ApplicationDomain(null));
  loader.load(new URLRequest(base+"/"+ticket+"/game/"+Std.string(p.entry)),ctx);
  makeHud();stage.addEventListener(KeyboardEvent.KEY_DOWN,function(e){if(e.keyCode==121){detailed=!detailed;drawHud();}});
  stage.addEventListener(Event.RESIZE,function(_){layout();});
  addEventListener(Event.ENTER_FRAME,tick);layout();
 }
 function text(s:String,w:Float,h:Float):TextField {var t=new TextField();t.defaultTextFormat=new TextFormat("_sans",14,0xffffff);t.width=w;t.height=h;t.multiline=true;t.wordWrap=true;t.selectable=false;t.text=s;return t;}
 function button(s:String,w:Float,fn:Void->Void):Sprite {var b=new Sprite();b.graphics.beginFill(0x303c48,.96);b.graphics.drawRoundRect(0,0,w,25,4);b.graphics.endFill();var t=text(s,w,24);t.mouseEnabled=false;b.addChild(t);b.buttonMode=true;b.addEventListener(MouseEvent.CLICK,function(e){e.stopPropagation();fn();});return b;}
 function makeHud():Void {
  hud=new Sprite();addChild(hud);hud.graphics.beginFill(0x101923,.90);hud.graphics.drawRoundRect(0,0,440,239,6);hud.graphics.endFill();
  label=text("",426,135);label.x=7;label.y=6;hud.addChild(label);
  cont=button("Continuar sin esperar",425,function(){dismissed=true;preparation=false;drawHud();});cont.x=7;cont.y=140;hud.addChild(cont);
  copy=button("Copiar diagnostico",425,function(){try{System.setClipboard(diagnostic());}catch(e:Dynamic){failures++;}});copy.x=7;copy.y=171;hud.addChild(copy);
  var langs=["auto","en","ja"];var captions=["Automatico","Ingles","Japones"];
  for(i in 0...3){var mode=langs[i];var b=button(captions[i],138,function(){sourceLang=mode;for(s in fields)s.sent="";waiting=[];waitingSet=new Map();});b.x=7+143*i;b.y=204;hud.addChild(b);}
  badge=button("IA Traductora | F10",170,function(){detailed=!detailed;drawHud();});addChild(badge);
 }
 function layout():Void {
  // Resize the wrapper viewport, not the game's frame rate or logic.
  if(stage==null||hud==null)return;
  // The adapter header now has the original RECT and FPS. Do not double-scale the loaded game.
  var hs=Math.min(1,Math.max(.5,stage.stageWidth/470));hud.scaleX=hs;hud.scaleY=hs;
  hud.x=Math.max(0,stage.stageWidth-448*hs);hud.y=39;badge.x=Math.max(0,stage.stageWidth-175);badge.y=5;
 }
 function diagnostic():String{return "[FLASH_RA03 AVM2] "+Std.string(state.phase)+"\nListos: "+state.ready+" | Pendientes: "+state.pending+" | Memoria: "+state.memory+"\nCapturados: "+observed+" | Aplicados: "+applied+" | Excluidos: "+excluded+"\nFuentes: "+fonts+" | No caben: "+clipped+" | Descartes tardios: "+stale+"\nFallos: "+failures+" | Maximo captura ms: "+maxPass+"\nPreparados: "+state.prepared+" | F10: cerrar panel";}
 function drawHud():Void {
  if(hud==null)return;
  var remaining=25-Math.floor((flash.Lib.getTimer()-started)/1000);
  if(remaining<=0)preparation=false;
  if(ready&&state.inventory_complete==true&&state.pending==0&&waiting.length==0&&!busy&&flash.Lib.getTimer()-lastActive>=2000)preparation=false;
  if(dismissed)preparation=false;
  hud.visible=detailed||preparation;copy.visible=detailed;cont.visible=preparation;
  var hudText=(preparation?"Preparacion inicial: "+Std.int(Math.max(0,remaining))+" s (opcional)\n":"")+diagnostic();
  if(label.text!=hudText)label.text=hudText;
  // Keep status above content added by a game directly to the stage.
  if(parent!=null&&parent.numChildren>0)try{parent.setChildIndex(this,parent.numChildren-1);}catch(e:Dynamic){}
 }
 function enroll(t:TextField):Void {
  if(untyped registry[t]!=null)return;
  if(fields.length<4096){var s=new Slot(t);fields.push(s);untyped registry[t]=s;}
 }
 function isVisible(t:TextField):Bool {var o:DisplayObject=t;var n=0;while(o!=null&&n++<100){if(!o.visible||o.alpha<=.01)return false;o=o.parent;}return t.stage!=null;}
 function tick(e:Event):Void {
  var now=flash.Lib.getTimer();
  if(ready&&now>=nextPoll){
   var start=now;
   // Discover bounded slices. New frames/scenes are revisited without a global scan.
   if(children==null&&walkIndex>=walk.length&&now>=nextDiscover){walk=[stage];walkIndex=0;nextDiscover=now+1000;}
   var nodes=0;
   while((children!=null||walkIndex<walk.length)&&nodes++<80&&flash.Lib.getTimer()-start<2){
    try{
     if(children!=null){
      if(childCursor>=children.numChildren||walk.length>=16000){children=null;continue;}
      walk.push(children.getChildAt(childCursor++));continue;
     }
     var o=walk[walkIndex++];if(o==hud||o==badge)continue;
     if(Std.isOfType(o,TextField))enroll(cast o);
     if(Std.isOfType(o,DisplayObjectContainer)){children=cast o;childCursor=0;}
    }catch(e:Dynamic){children=null;}
   }
   var count=0;
   while(fields.length>0&&count++<64&&flash.Lib.getTimer()-start<3){
    if(cursor>=fields.length)cursor=0;var s=fields[cursor++];
    if(s.field.stage==null&&now-s.stable>10000){untyped __delete__(registry,s.field);fields.remove(s);cursor--;continue;}
    try{visit(s,now);}catch(e:Dynamic){failures++;}
   }
   maxPass=Std.int(Math.max(maxPass,flash.Lib.getTimer()-start));nextPoll=now+50;
  }
  if(busy&&now-pollStart>12000){var expired=request;request=null;try{expired.close();}catch(e:Dynamic){}for(s in inFlight)waitingSet.remove(inFlightLang+"\n"+s);for(s in fields)s.sent="";busy=false;state.phase="FLASH_BRIDGE_TIMEOUT";failures++;}
  if(!busy&&now>=pollStart+250)poll();
  drawHud();
 }
 function visit(s:Slot,now:Int):Void {
  var t=s.field;
  if(t.stage==null)return;
  if(t.type==TextFieldType.INPUT||t.displayAsPassword){if(!s.scanned){excluded++;s.scanned=true;}return;}
  if(!isVisible(t))return;
  var current=t.text;
  if(current==s.output&&s.output!="")return;
  if(current!=s.source){
   if(s.fallback){t.embedFonts=s.embed;s.fallback=false;}
   s.source=current;s.blocked="";s.output="";s.sent="";s.stable=now;s.style=t.getTextFormat();s.embed=t.embedFonts;s.oldWrap=t.wordWrap;s.scanned=false;
  }
  // Stability window suppresses most per-glyph updates; never freezes the game.
  if(now-s.stable<200||current.length<2||current.length>4800)return;
  var k=sourceLang+"\n"+current;
  var fitKey=k+"\n"+t.width+"x"+t.height;if(s.blocked==fitKey)return;
  if(cache.exists(k)){
   var translated=cache.get(k);
   if(translated==""||translated==current)return;
   if(t.text!=s.source||t.type==TextFieldType.INPUT){stale++;return;}
   // Do not destroy interactive HTML (links/images). Static style wrappers are retained via TextFormat.
   if(~/<(?:a|img)\b/i.match(t.htmlText)){if(!s.scanned){excluded++;s.scanned=true;}return;}
   t.text=translated;t.setTextFormat(s.style);
   if(t.embedFonts){var has=false;for(f in Font.enumerateFonts(false))if(f.fontName==s.style.font&&f.hasGlyphs(translated))has=true;
    if(!has){t.embedFonts=false;var fs=t.getTextFormat();fs.font="_sans";t.setTextFormat(fs);s.fallback=true;fonts++;}}
   var size:Float=Std.parseFloat(Std.string(s.style.size));
   if(!Math.isNaN(size)&&size>7&&(t.textHeight>t.height+1||(!t.wordWrap&&t.textWidth>t.width+1))){
    var fit=t.getTextFormat();for(i in 0...5){fit.size=Math.max(8,size*(.95-.05*i));t.setTextFormat(fit);if(t.textHeight<=t.height+1&&(t.wordWrap||t.textWidth<=t.width+1))break;}
   }
   if(t.textHeight>t.height+2||(!t.wordWrap&&t.textWidth>t.width+2)){t.text=s.source;t.embedFonts=s.embed;t.setTextFormat(s.style);s.fallback=false;clipped++;s.blocked=fitKey;return;}
   s.output=translated;applied++;
  }else if(s.sent!=k&&waiting.length<256){s.sent=k;if(!waitingSet.exists(k)){waiting.push(current);waitingSet.set(k,true);observed++;lastActive=now;}}
 }
 function poll():Void {
  busy=true;pollStart=flash.Lib.getTimer();request=new URLLoader();
  var batch=waiting.splice(0,16);inFlight=batch;inFlightLang=sourceLang;var active=request;var requestLang=sourceLang;
  var req=new URLRequest(base+"/"+ticket+"/api");req.method=URLRequestMethod.POST;req.contentType="application/json";
  req.data=Json.stringify({version:1,after:after,language:sourceLang,texts:batch,telemetry:{game_loaded:ready,fields:fields.length,walk:walkIndex,observed:observed,applied:applied,excluded:excluded,stale:stale,clipped:clipped,fonts:fonts,failures:failures,max_capture_ms:maxPass}});
  request.addEventListener(Event.COMPLETE,function(_){
   if(request!=active)return;busy=false;try{
    var result:Dynamic=Json.parse(Std.string(active.data));state=result.status;
    if(result.retry!=null){var retry:Array<String>=result.retry;for(s in retry)waitingSet.remove(requestLang+"\n"+s);if(retry.length>0)for(s in fields)s.sent="";}
    var rows:Array<Dynamic>=result.results;
    for(r in rows)if(Std.isOfType(r.source,String)&&Std.isOfType(r.output,String)){cache.set(Std.string(r.language==null?sourceLang:r.language)+"\n"+r.source,r.output);if(r.id!=null)after=Std.int(Math.max(after,r.id));}
   }catch(e:Dynamic){failures++;state.phase="FLASH_RESPONSE_INVALID";}
  });
  var fail=function(_:Dynamic){if(request!=active)return;busy=false;failures++;state.phase="FLASH_BRIDGE_UNREACHABLE";for(s in batch)waitingSet.remove(requestLang+"\n"+s);for(s in fields)s.sent="";};
  request.addEventListener(IOErrorEvent.IO_ERROR,fail);request.addEventListener(SecurityErrorEvent.SECURITY_ERROR,fail);
  try{request.load(req);}catch(e:Dynamic){fail(e);}
 }
}
