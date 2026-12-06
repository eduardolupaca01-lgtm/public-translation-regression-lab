package main

import (
 "os"
 "path/filepath"
 "strings"
 "testing"
)

func TestR48HybridPhaserMVDetection(t *testing.T){
 root:=t.TempDir()
 files:=map[string]string{
  "Game.exe":"synthetic executable path",
  "package.json":`{"main":"www/index.html"}`,
  "www/index.html":`<script src="js/lib/phaser.min.js"></script><script src="js/lib/mv/Game_Message.js"></script><script src="js/lib/mv/Game_Interpreter.js"></script><script src="js/mv/bridge.js"></script><script src="data/bundle.js"></script>`,
  "www/js/lib/phaser.min.js":"fixture", "www/js/lib/mv/Game_Message.js":"fixture",
  "www/js/lib/mv/Game_Interpreter.js":"fixture","www/js/mv/bridge.js":"fixture","www/data/bundle.js":"fixture",
  "www/data/mv/System.json":"{}",
 }
 for name,value:=range files{
  p:=filepath.Join(root,filepath.FromSlash(name))
  if e:=os.MkdirAll(filepath.Dir(p),0700);e!=nil{t.Fatal(e)}
  if e:=os.WriteFile(p,[]byte(value),0600);e!=nil{t.Fatal(e)}
 }
 if !r48HybridRPG(root){t.Fatal("hybrid not detected")}
 if _,_,e:=detectGame(filepath.Join(root,"Game.exe"));e==nil||!strings.Contains(e.Error(),"IA_RPG_HIBRIDO_PHASER_MV_ADAPTADOR_PENDIENTE"){t.Fatal("wrong installation route",e)}
 if e:=os.Remove(filepath.Join(root,"www","js","mv","bridge.js"));e!=nil{t.Fatal(e)}
 if r48HybridRPG(root){t.Fatal("incomplete hybrid accepted")}
}
