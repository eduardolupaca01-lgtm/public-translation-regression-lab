const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
let clock=0;
class Text{
 constructor(text){this._text=text;this.dirty=true;this.output='';}
 updateText(){if(this.dirty){this.output=this._text;this.dirty=false;}}
 get text(){return this._text;}
}
const window={PIXI:{Text}},document={body:null,querySelectorAll:()=>[],addEventListener:()=>{}};
const context={window,document,performance:{now:()=>clock},setInterval:()=>{},console};
vm.runInNewContext(fs.readFileSync(__dirname+'/native_adapter.js','utf8').replace('const PIXI_FAMILY=false;','const PIXI_FAMILY=true;'),context);
const bridge=window.__iaJavascriptNative,object=new Text('Open the door.');
bridge.drain();object.updateText();clock=400;object.updateText();
assert.equal(bridge.drain().requests[0],'Open the door.');
bridge.receive([['Open the door.','Abre la puerta.']]);object.updateText();
assert.equal(object.output,'Abre la puerta.');assert.equal(object.text,'Open the door.');
object._text='Leave the room.';object.dirty=true;object.updateText();
assert.equal(object.output,'Leave the room.');assert.equal(object.text,'Leave the room.');
console.log('PIXI_NATIVE_TEXTURE_RENDER_AND_ORIGINAL_STATE_OK');
