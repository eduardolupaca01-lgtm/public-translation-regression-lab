import flash.display.Sprite;
import flash.text.TextField;
import flash.text.TextFormat;
import flash.text.TextFieldType;
import flash.events.Event;

class Fixture extends Sprite {
 var t:TextField;var started:Int;var changed=false;var firstOK=false;var lastOK=false;var input:TextField;
 public static function main(){flash.Lib.current.addChild(new Fixture());}
 public function new(){super();started=flash.Lib.getTimer();
  graphics.beginFill(0x132132);graphics.drawRect(0,0,800,600);graphics.endFill();
  t=new TextField();t.defaultTextFormat=new TextFormat("_sans",24,0xffffff);t.x=30;t.y=260;t.width=730;t.height=120;t.multiline=true;t.wordWrap=true;t.text="Open the door, please.";addChild(t);
  input=new TextField();input.defaultTextFormat=new TextFormat("_sans",20,0xffffff);input.type=TextFieldType.INPUT;input.x=30;input.y=450;input.width=400;input.text="PRIVATE_USER_INPUT_931";addChild(input);
  addEventListener(Event.ENTER_FRAME,function(_){if(flash.Lib.getTimer()-started>6000&&!changed){firstOK=t.text!="Open the door, please."&&t.text.length>5;changed=true;t.text="Thank you very much.";}
   if(flash.Lib.getTimer()-started>13000&&!lastOK){lastOK=true;var ok=firstOK&&t.text!="Thank you very much."&&t.text.length>5&&input.text=="PRIVATE_USER_INPUT_931";flash.Lib.trace(ok?"FLASH_NATIVE_FIXTURE_PASS":"FLASH_NATIVE_FIXTURE_FAIL");}
   if(flash.Lib.getTimer()-started>15000)flash.Lib.fscommand("quit"); });
 }
}
