package main

import (
 "encoding/json"
 "os"
 "path/filepath"
 "strings"
)

// Read-only recognition of a custom Phaser front end that reuses MV logic.
// It is NOT a supported MV plugin host. Do not execute or alter these files.
func r48HybridRPG(root string)bool{
 if !vxaceCloneOrdinaryPath(root){return false}
 read:=func(rel string,limit int64)([]byte,bool){
  p:=filepath.Join(root,filepath.FromSlash(rel))
  if !ordinary(p)||!vxaceCloneOrdinaryPath(p){return nil,false}
  st,e:=os.Stat(p);if e!=nil||st.Size()<=0||st.Size()>limit{return nil,false}
  b,e:=os.ReadFile(p);return b,e==nil
 }
 meta,ok:=read("package.json",65536);if !ok{return false}
 var pkg struct{Main string `json:"main"`};if json.Unmarshal(meta,&pkg)!=nil||strings.TrimPrefix(pkg.Main,"./")!="www/index.html"{return false}
 html,ok:=read("www/index.html",1<<20);if !ok{return false}
 for _,name:=range []string{"js/lib/phaser.min.js","js/lib/mv/Game_Message.js","js/lib/mv/Game_Interpreter.js","js/mv/bridge.js","data/bundle.js"}{
  if !strings.Contains(string(html),name){return false}
  p:=filepath.Join(root,"www",filepath.FromSlash(name))
  st,e:=os.Stat(p);if e!=nil||st.Size()<=0||!ordinary(p)||!vxaceCloneOrdinaryPath(p){return false}
 }
 system,ok:=read("www/data/mv/System.json",2<<20);if !ok||!json.Valid(system){return false}
 return true
}
