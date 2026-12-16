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
  function TextRenderer(object) { this.object=object; this.drawCalls=[]; }
  TextRenderer.prototype.drawFormattedText=function(x,y,width,height,text,wordWrap) {
    const call={method:"drawFormattedText",x,y,width,height,text,wordWrap,fontSize:this.object.font.size,
      rectWidth:this.object.dstRect.width,rectHeight:this.object.dstRect.height};
    this.drawCalls.push(call);return call;
  };
  TextRenderer.prototype.drawText=function(x,y,width,height,text) {
    const call={method:"drawText",x,y,width,height,text,fontSize:this.object.font.size,
      rectWidth:this.object.dstRect.width,rectHeight:this.object.dstRect.height};
    this.drawCalls.push(call);return call;
  };
  function MessageTextRenderer(object) { TextRenderer.call(this,object); }
  MessageTextRenderer.prototype=Object.create(TextRenderer.prototype);
  MessageTextRenderer.prototype.constructor=MessageTextRenderer;
  MessageTextRenderer.prototype.drawFormattedText=function(x,y,width,height,text,wordWrap) {
    const call={method:"message-drawFormattedText",x,y,width,height,text,wordWrap,fontSize:this.object.font.size,
      rectWidth:this.object.dstRect.width,rectHeight:this.object.dstRect.height};
    this.drawCalls.push(call);return call;
  };
  MessageTextRenderer.prototype.drawFormattedTextImmediately=function(x,y,width,height,text,wordWrap) {
    const call={method:"message-drawFormattedTextImmediately",x,y,width,height,text,wordWrap,fontSize:this.object.font.size,
      rectWidth:this.object.dstRect.width,rectHeight:this.object.dstRect.height};
    this.drawCalls.push(call);return call;
  };
  function TextBehavior(text) {
    this.text=text;
    const font={size:20};
    this.object={text,dstRect:{width:120,height:24},sizeToFit:{horizontal:true,vertical:true},
      font,bitmap:{width:120,height:24},srcRect:null,formatting:false,wordWrap:false};
    this.object.textRenderer=new TextRenderer(this.object);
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
    const renderer=this.object.textRenderer;
    const call=this.object.formatting
      ? renderer.drawFormattedText(0,0,null,null,value,this.object.wordWrap)
      : renderer.drawText(0,0,null,null,value);
    this.drawnMeta.push({width:this.object.dstRect.width,height:this.object.dstRect.height,
      bitmapWidth:this.object.bitmap.width,bitmapHeight:this.object.bitmap.height,fontSize:this.object.font.size,
      wordWrap:call.wordWrap,method:call.method});
    return value;
  };
  function MessageBehavior() {
    this.renderer=new MessageTextRenderer({font:{size:20},dstRect:{width:180,height:42}});
  }
  MessageBehavior.prototype.showMessage=function(sender,params){
    messageCalls.push({sender,params});
    this.lastSpeaker=window.SceneManager.scene.currentCharacter || null;
    this.renderer.drawFormattedText(0,0,null,null,params.message,false);
    return "message-ok";
  };
  function GameSceneBehavior() {}
  if(options.twoArgumentChoices) {
    GameSceneBehavior.prototype.showChoices=function(choices,callback){
      choiceCalls.push({choices,callback});return "choices-ok";
    };
  } else {
    GameSceneBehavior.prototype.showChoices=function(callback){choiceCalls.push(callback);return "choices-ok";};
  }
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
    gs:{Component_TextBehavior:TextBehavior,Component_TextRenderer:TextRenderer,Component_MessageTextRenderer:MessageTextRenderer},
    Rect:function(x,y,width,height){this.x=x;this.y=y;this.width=width;this.height=height;},
    SceneManager:{scene:{choices:[]}},
    lcsm:(v)=>v && typeof v==="object" ? (v.defaultText || "") : v
  };
  const context={window, JSON, Date, Number, Object, Array, String, Error, RegExp};
  vm.runInNewContext(source,context,{timeout:1000});
  window.__IA_VISUAL_NOVEL_LIVE__.install();
  return {window,calls,messageCalls,choiceCalls,MessageBehavior,GameSceneBehavior,TextBehavior,TextRenderer,MessageTextRenderer,
    setSessionAvailable:(v)=>{sessionAvailable=v;},setResponseFactory:(fn)=>{responseFactory=fn;},
    getSessionPath:()=>sessionPath};
}

test("VNM control codes never enter OPUS and are restored byte-for-byte around translated text",async()=>{
  const h=loadBridge({responseFactory:request=>request.texts.map(text=>({translated:"ES:"+text}))});
  const behavior=new h.MessageBehavior();
  const raw="Value {GT:1} {GN:2} {GS:3} {Y:I}italic{Y:N} and \\V[4]";
  behavior.showMessage({}, {message:raw,voice:"keep"});
  await new Promise(resolve=>setTimeout(resolve,25));
  assert.deepEqual(h.calls[0].texts,["Value","italic","and"]);
  assert.ok(h.calls.every(call=>call.texts.every(text=>!text.includes("__VNM_KEEP_"))));
  assert.equal(h.messageCalls[0].params.message,
    "ES:Value {GT:1} {GN:2} {GS:3} {Y:I}ES:italic{Y:N} ES:and \\V[4]");
  assert.equal(h.messageCalls[0].params.voice,"keep");
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.failed,0);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.lastError,"");
});

test("VNM documented text codes and extended markup stay outside OPUS",async()=>{
  const h=loadBridge({responseFactory:request=>request.texts.map(text=>({translated:"ES: "+text}))});
  const behavior=new h.MessageBehavior();
  const raw="Before {N:1} middle {GL:1,0} after \\N<Actor> <color=#fff>colored</color> end";
  behavior.showMessage({}, {message:raw});
  await new Promise(resolve=>setTimeout(resolve,25));
  const controls=["{N:1}","{GL:1,0}","\\N<Actor>","<color=#fff>","</color>"];
  assert.ok(controls.every(token=>h.messageCalls[0].params.message.includes(token)));
  assert.ok(controls.every(token=>h.calls.every(call=>call.texts.every(text=>!text.includes(token)))));
  assert.deepEqual(h.calls.flatMap(call=>call.texts),["Before","middle","after","colored","end"]);
  assert.match(h.messageCalls[0].params.message,/ES: Before/);
  assert.match(h.messageCalls[0].params.message,/ES: middle/);
  assert.match(h.messageCalls[0].params.message,/ES: colored/);
  assert.match(h.messageCalls[0].params.message,/ES: end/);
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
  assert.equal(behavior.renderer.drawCalls[0].text,"ES: Hello \\V[1]");
  assert.equal(behavior.renderer.drawCalls[0].wordWrap,true);
  assert.equal(behavior.renderer.drawCalls[0].fontSize,20);
  assert.equal(params.message,"Hello \\V[1]");
  assert.equal(h.calls.length,1);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.dialogueCalls,1);
  assert.equal(h.getSessionPath(),path.resolve("/game","data","IATraductora","bridge.json"));
});

test("async dialogue restores the character used by VNM's independent name box",async()=>{
  const h=loadBridge(),behavior=new h.MessageBehavior();
  const speaker={name:"Mc",textColor:"#ffffff"};
  h.window.SceneManager.scene.currentCharacter=speaker;
  behavior.showMessage({}, {message:"Hello, how are you?",characterId:17});
  // Simulate the command interpreter moving on while OPUS is translating.
  h.window.SceneManager.scene.currentCharacter=null;
  await new Promise(resolve=>setTimeout(resolve,25));
  assert.equal(behavior.lastSpeaker,speaker);
  assert.equal(h.window.SceneManager.scene.currentCharacter,speaker);
  assert.equal(behavior.lastSpeaker.name,"Mc");
});

test("speaker-name UI text stays original and is never sent to OPUS",async()=>{
  const h=loadBridge();
  const speaker={name:{lcId:"speaker-name",defaultText:"Mc"},textColor:"#ffffff"};
  h.window.SceneManager.scene.currentCharacter=speaker;
  const nameControl=new h.TextBehavior({lcId:"speaker-name",defaultText:"Mc"});
  nameControl.redraw();
  await new Promise(resolve=>setTimeout(resolve,25));
  assert.deepEqual(nameControl.drawn,["Mc"]);
  assert.equal(h.calls.length,0);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.speakerNamesSkipped,1);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.failed,0);
});


test("speaker name stays protected while async dialogue temporarily clears currentCharacter",async()=>{
  const h=loadBridge(),behavior=new h.MessageBehavior(),sender={id:1};
  const speaker={name:{lcId:"speaker-name",defaultText:"Mc"},textColor:"#ffffff"};
  h.window.SceneManager.scene.currentCharacter=speaker;
  behavior.showMessage(sender, {message:"Hello, how are you?",characterId:17});
  // The event interpreter can clear the scene field while OPUS is still pending.
  h.window.SceneManager.scene.currentCharacter=null;
  const nameControl=new h.TextBehavior({lcId:"speaker-name",defaultText:"Mc"});
  nameControl.redraw();
  await new Promise(resolve=>setTimeout(resolve,25));
  assert.deepEqual(nameControl.drawn,["Mc"]);
  assert.equal(h.calls.length,1);
  assert.equal(h.messageCalls[0].params.message,"ES: Hello, how are you?");
  assert.equal(h.messageCalls[0].sender,sender);
  assert.equal(h.window.SceneManager.scene.currentCharacter,speaker);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.speakerNamesSkipped,1);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.failed,0);
});


test("dialogue payload preserves inherited and non-enumerable speaker metadata",async()=>{
  const h=loadBridge(),behavior=new h.MessageBehavior(),sender={id:17,name:"Mc"};
  const prototype={speakerLabel:"Mc"};
  const params=Object.create(prototype);
  Object.defineProperty(params,"characterId",{value:17,enumerable:false});
  Object.defineProperty(params,"name",{value:"Mc",enumerable:false});
  params.message="Hello, how are you?";
  behavior.showMessage(sender,params);
  await new Promise(resolve=>setTimeout(resolve,25));
  const received=h.messageCalls[0].params;
  assert.equal(h.messageCalls[0].sender,sender);
  assert.equal(Object.getPrototypeOf(received),prototype);
  assert.equal(received.speakerLabel,"Mc");
  assert.equal(received.characterId,17);
  assert.equal(received.name,"Mc");
  assert.equal(received.message,"ES: Hello, how are you?");
  assert.equal(params.message,"Hello, how are you?");
});

test("consecutive dialogue messages from one VNM behavior are both translated in order",async()=>{
  const h=loadBridge(),behavior=new h.MessageBehavior();
  const first={message:"First line.",characterId:1};
  const second={message:"Second line.",characterId:2};
  behavior.showMessage({},first);
  behavior.showMessage({},second);
  await new Promise(resolve=>setTimeout(resolve,25));
  assert.deepEqual(h.messageCalls.map(x=>x.params.message),["ES: First line.","ES: Second line."]);
  assert.deepEqual(behavior.renderer.drawCalls.map(x=>x.text),["ES: First line.","ES: Second line."]);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.dialoguePending,0);
  assert.equal(h.window.__IA_VISUAL_NOVEL_LIVE__.translated,2);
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

test("mixed English and Japanese choices use the matching OPUS model per item",async()=>{
  const h=loadBridge({twoArgumentChoices:true,responseFactory:request=>
    request.texts.map(text=>({translated:(request.source==="ja"?"ES-JA: ":"ES-EN: ")+text}))
  });
  const behavior=new h.GameSceneBehavior(),callback=function(){};
  const actionA={id:"A"},actionB={id:"B"};
  const choices=[{text:"Stay here",action:actionA},{text:"こんにちは",action:actionB}];
  h.window.SceneManager.scene.choices=choices;
  behavior.showChoices(choices,callback);
  await new Promise(resolve=>setTimeout(resolve,25));
  assert.deepEqual(h.calls.map(call=>call.source),["en","ja"]);
  assert.deepEqual(h.calls.map(call=>call.texts),[["Stay here"],["こんにちは"]]);
  assert.deepEqual(choices.map(choice=>choice.text),["ES-EN: Stay here","ES-JA: こんにちは"]);
  assert.equal(choices[0].action,actionA);
  assert.equal(choices[1].action,actionB);
  assert.equal(h.choiceCalls[0].choices,choices);
  assert.equal(h.choiceCalls[0].callback,callback);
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

test("translated UI labels keep the original font and preserve the game's plain renderer",async()=>{
  const h=loadBridge();
  const control=new h.TextBehavior("A long menu title");
  control.object.dstRect.width=180;control.object.dstRect.height=24;
  control.object.bitmap={width:180,height:24};
  control.redraw();
  await new Promise(resolve=>setTimeout(resolve,20));
  assert.equal(control.drawn[control.drawn.length-1],"ES: A long menu title");
  const meta=control.drawnMeta[control.drawnMeta.length-1];
  assert.deepEqual([meta.width,meta.height,meta.bitmapWidth,meta.bitmapHeight],[180,24,180,24]);
  assert.equal(meta.fontSize,20,"the game's original font size is preserved");
  assert.equal(meta.method,"drawText","plain translated UI text keeps the original renderer path");
  assert.equal(meta.wordWrap,undefined,"plain UI text is not redirected into formatted rendering");
  assert.equal(control.object.dstRect.width,180);
  assert.equal(control.object.dstRect.height,24);
  assert.equal(control.object.font.size,20);
});

test("translated formatted UI text keeps font size and enables native word-wrap",async()=>{
  const h=loadBridge();
  const control=new h.TextBehavior("A long description that needs multiple lines");
  control.object.formatting=true;control.object.wordWrap=false;
  control.object.dstRect.width=180;control.object.dstRect.height=40;
  control.object.bitmap={width:180,height:40};
  control.redraw();
  await new Promise(resolve=>setTimeout(resolve,20));
  const meta=control.drawnMeta[control.drawnMeta.length-1];
  assert.deepEqual([meta.width,meta.height,meta.bitmapWidth,meta.bitmapHeight],[180,40,180,40]);
  assert.equal(meta.fontSize,20);
  assert.equal(meta.wordWrap,true);
  assert.equal(control.object.dstRect.width,180);
  assert.equal(control.object.dstRect.height,40);
});

test("untranslated text keeps the game's original word-wrap setting",()=>{
  const h=loadBridge();
  const renderer=new h.TextRenderer({font:{size:20},dstRect:{width:100,height:24}});
  const call=renderer.drawFormattedText(0,0,null,null,"Original source",false);
  assert.equal(call.wordWrap,false);
});

test("message renderer immediate redraw also enables native wrapping for translated text",async()=>{
  const h=loadBridge(),behavior=new h.MessageBehavior();
  behavior.showMessage({}, {message:"A long dialogue line that must wrap."});
  await new Promise(resolve=>setTimeout(resolve,20));
  const renderer=new h.MessageTextRenderer({font:{size:20},dstRect:{width:160,height:42}});
  const translated=behavior.renderer.drawCalls[0].text;
  const call=renderer.drawFormattedTextImmediately(0,0,null,null,translated,false);
  assert.equal(call.wordWrap,true);
  assert.equal(call.fontSize,20);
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
