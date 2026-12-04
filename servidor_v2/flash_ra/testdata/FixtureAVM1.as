class FixtureAVM1 {
    static function main(mc:MovieClip):Void {
        mc.createTextField("dialogue",1,30,220,730,120);
        var t:TextField=mc.dialogue;t.multiline=true;t.wordWrap=true;t.text="Open the door, please.";t.setTextFormat(new TextFormat("_sans",24,0xffffff));
        mc.createTextField("input",2,30,420,400,40);mc.input.type="input";mc.input.text="PRIVATE_USER_INPUT_931";
        mc.boundValue="BOUND_GAME_STATE_817";mc.createTextField("bound",3,30,470,400,40);mc.bound.variable="_root.boundValue";_root.boundValue="BOUND_GAME_STATE_817";
        var start:Number=getTimer();var changed:Boolean=false;var first:Boolean=false;var tested:Boolean=false;
        mc.onEnterFrame=function(){
            var age:Number=getTimer()-start;
            if(age>6000&&!changed){first=t.text!="Open the door, please."&&t.text.length>5;changed=true;t.text="Thank you very much.";}
            if(age>13000&&!tested){tested=true;trace(first&&t.text!="Thank you very much."&&t.text.length>5&&mc.input.text=="PRIVATE_USER_INPUT_931"&&_root.boundValue=="BOUND_GAME_STATE_817"?"FLASH_NATIVE_FIXTURE_PASS":"FLASH_NATIVE_FIXTURE_FAIL");}
            if(age>15000)fscommand("quit");
        };
    }
}
