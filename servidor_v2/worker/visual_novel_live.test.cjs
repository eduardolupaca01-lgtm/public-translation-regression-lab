"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

function loadBridge(options = {}) {
  const electron = !!options.electron;
  const source = fs.readFileSync(__dirname + "/visual_novel_live.js", "utf8");
  const session = JSON.stringify({
    schema: "ia-traductora-bridge-v1",
    token: "a".repeat(64), port: 43127, pid: 10, start_unix: 1
  });
  const calls = [];
  let responseFactory = options.responseFactory || null;
  let sessionAvailable = true;
  let sessionPath = "";
  const mockFs = {
    existsSync: (file) => { sessionPath=String(file); return sessionAvailable; },
    lstatSync: () => ({isFile: () => true, isSymbolicLink: () => false, size: session.length}),
    readFileSync: () => session
  };
  const mockHttp = {
    request(_options, onResponse) {
      const requestHandlers = {};
      return {
        on(name, callback) { requestHandlers[name]=callback; return this; },
        destroy() {},
        end(body) {
          const request=JSON.parse(body); calls.push(request);
          const responseHandlers={};
          const response={
            statusCode:200,
            setEncoding() {},
            on(name, callback) { responseHandlers[name]=callback; return this; }
          };
          onResponse(response);
          queueMicrotask(()=>{
            const results=responseFactory
              ? responseFactory(request)
              : request.texts.map(text=>({translated:"ES: "+text}));
            if(responseHandlers.data) responseHandlers.data(JSON.stringify({results}));
            if(responseHandlers.end) responseHandlers.end();
          });
        }
      };
    }
  };
  const nativeRequire=(name)=>{
    if(name==="fs") return mockFs;
    if(name==="path") return path;
    if(name==="http") return mockHttp;
    if(name==="buffer") return {Buffer};
    if(name==="process") return processObject;
    throw new Error("unexpected require: "+name);
  };
  const processObject = electron
    ? {execPath:"/game/Game.exe",resourcesPath:"/game/resources",versions:{electron:"30.0.0"},cwd:()=>"/game"}
    : {execPath:"/game/Game.exe",cwd:()=>"/game",versions:{}};
  const messageCalls=[];
  const choiceCalls=[];
  let window;
  function TextBehavior(text) {
    this.text=text;
    const font={
      size:20,
      get lineHeight(){return this.size*1.2;},
      measureText(value){return {width:String(value).length*this.size*0.5,height:this.lineHeight};}
    };
    this.object={text,dstRect:{width:120,height:24},sizeToFit:{horizontal:true,vertical:true},
      font,bitmap:{width:120,height:24},srcRect:null,formatting:false,wordWrap:true};
    this.object.textRenderer={
      object:this.object,
      measureText(value){return this.object.font.measureText(value);},
      measureFormattedText(value,wordWrap){
        const font=this.object.font,maxWidth=this.object.bitmap.width;
        const words=String(value).replace(/\{[A-Za-z]+:[^{}]*\}/g,"").split(/\s+/);
        let lineWidth=0,lines=1,maxLine=0;
        words.forEach(word=>{
          const wordWidth=font.measureText(word).width,spaceWidth=font.measureText(" ").width;
          if(wordWrap&&lineWidth>0&&lineWidth+spaceWidth+wordWidth>maxWidth){
            maxLine=Math.max(maxLine,lineWidth);lineWidth=wordWidth;lines++;
          }else lineWidth+=wordWidth+(lineWidth>0?spaceWidth:0);
        });
        maxLine=Math.max(maxLine,lineWidth);
        return {width:maxLine,height:lines*font.lineHeight};
      }
    };
    this.drawn=[];
    this.drawnMeta=[];
  }
  TextBehavior.prototype.refreshSize=function() {
    this.text=this.object.text;
    const value=window.lcsm(this.object.text);
    this.object.dstRect.width=Math.max(80,String(value).length*9);
    this.object.dstRect.height=24;
  };
  TextBehavior.prototype.refreshBitmap=function() {
    this.object.bitmap={width:this.object.dstRect.width,height:this.object.dstRect.height};
  };
  TextBehavior.prototype.redraw=function() {
    const value=window.lcsm(this.text);
    this.drawn.push(value);
    this.drawnMeta.push({width:this.object.dstRect.width,height:this.object.dstRect.height,
      bitmapWidth:this.object.bitmap.width,bitmapHeight:this.object.bitmap.height,fontSize:this.object.font.size});
    return value;
  };
  function MessageBehavior() {}
  MessageBehavior.prototype.showMessage=function(sender,params){messageCalls.push({sender,params});return "message-ok";};
  function GameSceneBehavior() {}
  GameSceneBehavior.prototype.showChoices=function(callback){choiceCalls.push(callback);return "choices-ok";};
  const elements={};
  const listeners={};
  const document={
    body:{appendChild:(element)=>{elements[element.id]=element;}},
    getElementById:(id)=>elements[id]||null,
    createElement:(tag)=>({tagName:tag,style:{},setAttribute:()=>{}})
  };
  window={
    nw:electron?undefined:{require:nativeRequire},
    document,
    require:electron?nativeRequire:undefined,
    process:processObject,
    XMLHttpRequest:function(){throw new Error("Electron/NW should use native HTTP");},
    setInterval:()=>1, clearInterval:()=>{}, setTimeout, clearTimeout,
    addEventListener:(name,callback)=>{listeners[name]=callback;},
    dispatchKey:(key,repeat=false)=>listeners.keydown&&listeners.keydown({
      key,keyCode:key==="F10"?121:0,repeat,preventDefault(){this.prevented=true;}
    }),
    __elements:elements,
    vn:{Component_MessageBehavior:MessageBehavior,Component_GameSceneBehavior:GameSceneBehavior},
    gs:{Component_TextBehavior:TextBehavior},
    Rect:function(x,y,width,height){this.x=x;this.y=y;this.width=width;this.height=height;},
    SceneManager:{scene:{choices:[]}},
    lcsm:(v)=>v && typeof v==="object" ? (v.defaultText || "") : v
  };
  const context={window, JSON, Date, Number, Object, Array, String, Error, RegExp};
  vm.runInNewContext(source,context,{timeout:1000});
  window.__IA_VISUAL_NOVEL_LIVE__.install();
  return {window,calls,messageCalls,choiceCalls,MessageBehavior,GameSceneBehavior,TextBehavior,
    setSessionAvailable:(v)=>{sessionAvailable=v;},setResponseFactory:(fn)=>{responseFactory=fn;},
    getSessionPath:()=>sessionPath};
}

test("Visual Novel Maker control codes such as GT/GN/GS and Y styles are opaque to OPUS",async()=>{
  const h=loadBridge(),behavior=new h.MessageBehavior();
  const raw="Value {GT:1} {GN:2} {GS:3} {Y:I}italic{Y:N}";
  behavior.showMessage({}, {message:raw,voice:"keep"});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(h.calls.length,1);
  assert.equal(h.calls[0].texts[0],"Value __VNM_KEEP_0__ __VNM_KEEP_1__ __VNM_KEEP_2__ __VNM_KEEP_3__italic__VNM_KEEP_4__");
  assert.equal(h.messageCalls[0].params.message,"ES: "+raw);
  assert.equal(h.messageCalls[0].params.voice,"keep");
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.failed,0);
});

test("NW.js dialogue hook translates asynchronously and preserves message metadata",async()=>{
  const h=loadBridge(), behavior=new h.MessageBehavior(), sender={id:1};
  const params={message:"Hello \\V[1]",characterId:4,partial:false,voice:"v1"};
  const result=behavior.showMessage(sender,params);
  assert.equal(result,undefined);
  assert.equal(h.messageCalls.length,0);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(h.messageCalls.length,1);
  assert.equal(h.messageCalls[0].sender,sender);
  assert.notEqual(h.messageCalls[0].params,params);
  assert.equal(h.messageCalls[0].params.characterId,4);
  assert.equal(h.messageCalls[0].params.voice,"v1");
  assert.equal(h.messageCalls[0].params.message,"ES: Hello \\V[1]");
  assert.equal(params.message,"Hello \\V[1]");
  assert.equal(h.calls.length,1);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.dialogueCalls,1);
  assert.equal(h.getSessionPath(),path.resolve("/game","data","IATraductora","bridge.json"));
});

test("Electron resources/app uses its own bridge session and native HTTP translation",async()=>{
  const h=loadBridge({electron:true}), behavior=new h.MessageBehavior();
  const params={message:"Thank you for helping me.",characterId:8,voice:"electron"};
  assert.equal(behavior.showMessage({},params),undefined);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(h.getSessionPath(),path.resolve("/game","resources","app","data","IATraductora","bridge.json"));
  assert.equal(h.messageCalls.length,1);
  assert.equal(h.messageCalls[0].params.message,"ES: Thank you for helping me.");
  assert.equal(h.messageCalls[0].params.voice,"electron");
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.failed,0);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.translated,1);
});

test("choice hook changes labels only and preserves order/actions/callback",async()=>{
  const h=loadBridge(), behavior=new h.GameSceneBehavior();
  const actionA={label:"A"}, actionB={label:"B"}, callback=function(){};
  const choices=[
    {text:"Stay here",action:actionA,index:0,isDefault:true,isEnabled:true,dstRect:null},
    {text:"Leave now",action:actionB,index:1,isDefault:false,isEnabled:true,dstRect:{x:1}}
  ];
  h.window.SceneManager.scene.choices=choices;
  assert.equal(behavior.showChoices(callback),undefined);
  assert.equal(behavior.showChoices(callback),undefined);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(h.choiceCalls.length,1);
  assert.deepEqual(choices.map(x=>x.text),["ES: Stay here","ES: Leave now"]);
  assert.equal(choices[0].action,actionA);
  assert.equal(choices[1].action,actionB);
  assert.equal(choices[0].isDefault,true);
  assert.equal(choices[1].isDefault,false);
  assert.equal(choices[1].dstRect.x,1);
  assert.equal(h.choiceCalls[0],callback);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.choiceCalls,2);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.choiceDuplicates,1);
});

test("a rejected translation row leaves only that choice unchanged and preserves its action",async()=>{
  const h=loadBridge(),behavior=new h.GameSceneBehavior(),callback=function(){};
  const actionA={id:"A"},actionB={id:"B"};
  const choices=[
    {text:"Stay here",action:actionA,index:0},
    {text:"Leave now",action:actionB,index:1}
  ];
  h.window.SceneManager.scene.choices=choices;
  h.setResponseFactory(request=>request.texts.map((text,i)=>
    i===1?{error:"IA_QUALITY_UNTRANSLATED",permanent:true}:{translated:"ES: "+text}
  ));
  behavior.showChoices(callback);
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(choices.map(x=>x.text),["ES: Stay here","Leave now"]);
  assert.equal(choices[0].action,actionA);
  assert.equal(choices[1].action,actionB);
  assert.equal(h.choiceCalls.length,1);
  assert.equal(h.choiceCalls[0],callback);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.failed,1);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.lastError,"TRANSLATION_ITEM_REJECTED:IA_QUALITY_UNTRANSLATED");
});

test("missing worker session fails open without blocking original dialogue",async()=>{
  const h=loadBridge();
  h.setSessionAvailable(false);
  const behavior=new h.MessageBehavior();
  const params={message:"Hello"};
  assert.equal(behavior.showMessage({},params),undefined);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(h.messageCalls[0].params,params);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.failed,1);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.translated,0);
});


test("Visual Novel Maker title and menu labels translate through the actual text renderer",async()=>{
  const h=loadBridge();
  const labels=["New Game","Load Game","Gallery","Settings","Quit"];
  const controls=labels.map((label,i)=>new h.TextBehavior({lcId:"menu-"+i,defaultText:label}));
  controls.forEach(control=>control.redraw());
  await new Promise(resolve=>setTimeout(resolve,20));
  controls.forEach((control,i)=>{
    assert.equal(control.drawn[control.drawn.length-1],"ES: "+labels[i]);
    assert.deepEqual(control.object.text,{lcId:"menu-"+i,defaultText:labels[i]});
  });
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.uiTextTranslated,5);
  assert.equal(h.calls.length,1);
  assert.deepEqual(h.calls[0].texts,labels);
});

test("Visual Novel Maker choice labels translate at render time when choice objects are not exposed",async()=>{
  const h=loadBridge({electron:true});
  h.window.SceneManager.scene.choices=undefined;
  const callback=function(){};
  const sceneBehavior=new h.GameSceneBehavior();
  assert.equal(sceneBehavior.showChoices(callback),"choices-ok");
  assert.equal(h.choiceCalls[0],callback);
  const labels=["No, I couldn't accept that.","Thank you, that's very kind!","Bring me a beer, too."];
  const controls=labels.map(label=>new h.TextBehavior(label));
  controls.forEach(control=>control.redraw());
  await new Promise(resolve=>setTimeout(resolve,20));
  controls.forEach((control,i)=>{
    assert.equal(control.drawn[control.drawn.length-1],"ES: "+labels[i]);
    assert.equal(control.object.text,labels[i]);
  });
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.uiTextTranslated,3);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.failed,0);
  assert.equal(h.getSessionPath(),path.resolve("/game","resources","app","data","IATraductora","bridge.json"));
});

test("translated UI labels shrink to fit without expanding the original control",async()=>{
  const h=loadBridge();
  const control=new h.TextBehavior("A long menu title");
  control.object.dstRect.width=180;control.object.dstRect.height=24;
  control.object.bitmap={width:180,height:24};
  control.redraw();
  await new Promise(resolve=>setTimeout(resolve,20));
  assert.equal(control.drawn[control.drawn.length-1],"ES: A long menu title");
  const meta=control.drawnMeta[control.drawnMeta.length-1];
  assert.deepEqual([meta.width,meta.height,meta.bitmapWidth,meta.bitmapHeight],[180,24,180,24]);
  assert.ok(meta.fontSize<20,"font size is reduced instead of enlarging the game object");
  assert.equal(control.object.dstRect.width,180);
  assert.equal(control.object.dstRect.height,24);
  assert.equal(control.object.font.size,20,"original font settings are restored after drawing");
});

test("formatted translated UI text wraps inside its original fixed-height box",async()=>{
  const h=loadBridge();
  const control=new h.TextBehavior("A long description that needs multiple lines");
  control.object.formatting=true;control.object.wordWrap=true;
  control.object.dstRect.width=180;control.object.dstRect.height=40;
  control.object.bitmap={width:180,height:40};
  control.redraw();
  await new Promise(resolve=>setTimeout(resolve,20));
  const meta=control.drawnMeta[control.drawnMeta.length-1];
  assert.deepEqual([meta.width,meta.height,meta.bitmapWidth,meta.bitmapHeight],[180,40,180,40]);
  assert.ok(meta.fontSize<20,"formatted text is fitted to the existing box");
  assert.equal(control.object.dstRect.width,180);
  assert.equal(control.object.dstRect.height,40);
});

test("UI renderer reuses cached translations and does not translate its own Spanish output twice",async()=>{
  const h=loadBridge();
  const first=new h.TextBehavior("Start game");
  first.redraw();
  await new Promise(resolve=>setTimeout(resolve,20));
  const requests=h.calls.length;
  const second=new h.TextBehavior("Start game");
  second.redraw();
  assert.equal(second.drawn[second.drawn.length-1],"ES: Start game");
  assert.equal(h.calls.length,requests);
  const translated=new h.TextBehavior("ES: Start game");
  translated.redraw();
  assert.equal(h.calls.length,requests);
});

test("Visual Novel diagnostics start collapsed at top-right and F10 toggles details",()=>{
  const h=loadBridge();
  const state=h.window.__IA_VISUAL_NOVEL_LIVE__;
  const badge=h.window.__elements["ia-vnm-live-badge"];
  const panel=h.window.__elements["ia-vnm-live-diagnostic"];
  assert.ok(badge);
  assert.ok(panel);
  assert.equal(badge.textContent,"IA Traductora | F10");
  assert.equal(state.overlayVisible,false);
  assert.equal(panel.style.display,"none");
  assert.equal(badge.style.display,"block");
  assert.match(badge.style.cssText,/right:10px/);
  assert.match(panel.style.cssText,/right:10px/);
  assert.doesNotMatch(panel.style.cssText,/left:10px/);
  h.window.dispatchKey("F10");
  assert.equal(state.overlayVisible,true);
  assert.equal(panel.style.display,"block");
  assert.equal(badge.style.display,"none");
  h.window.dispatchKey("F10");
  assert.equal(state.overlayVisible,false);
  assert.equal(panel.style.display,"none");
  assert.equal(badge.style.display,"block");
});
