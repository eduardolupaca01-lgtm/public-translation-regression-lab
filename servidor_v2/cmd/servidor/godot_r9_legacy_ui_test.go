package main

import (
 "encoding/json"
 "os"
 "path/filepath"
 "testing"
)

func TestGodotR9LegacyUIActions(t *testing.T){
 for _,version:=range []string{"1.0.0","1.1.0","2.0.0","2.1.6"}{t.Run(version,func(t *testing.T){
  root:=t.TempDir()
  side,hook,cfg:=filepath.Join(root,godotSide),filepath.Join(root,godotHook),filepath.Join(root,"override.cfg")
  d:=godotDetection{Root:root,Kind:"external-pck",Version:version,PackFormat:0,ExportReady:true,Launcher:filepath.Join(root,"Game.exe"),PackPath:filepath.Join(root,"data.pck")}
  check:=func(i,p bool){t.Helper();a,b:=godotLegacyUIActions(d);if a!=i||b!=p{t.Fatalf("install=%v play=%v want %v %v",a,b,i,p)}}
  write:=func(path string,data []byte){t.Helper();if e:=os.WriteFile(path,data,0600);e!=nil{t.Fatal(e)}}
  mkdir:=func(path string){t.Helper();if e:=os.Mkdir(path,0700);e!=nil{t.Fatal(e)}}
  remove:=func(path string){t.Helper();if e:=os.Remove(path);e!=nil{t.Fatal(e)}}
  check(true,false)
  write(cfg,[]byte("foreign"));check(false,false);remove(cfg)
  mkdir(side);check(false,false)
  owner:=godotOwner{Schema:godotSchema,Bridge:hash(godotBridgeLegacy12),Override:hash([]byte(godotLegacyOverride)),Target:&godotTarget{Kind:d.Kind,Launcher:"Game.exe",Pack:"data.pck"}}
  raw,e:=json.Marshal(owner);if e!=nil{t.Fatal(e)};write(filepath.Join(side,"owner-v1.json"),raw)
  check(true,false)
  mkdir(hook);write(filepath.Join(hook,"bridge.gd"),godotBridgeLegacy12);check(false,false)
  write(cfg,[]byte(godotLegacyOverride));check(false,true)
  active:=filepath.Join(side,"active.lock");write(active,[]byte("active"));check(false,false);remove(active)
  session:=filepath.Join(side,"legacy-session-test");mkdir(session);check(false,false);remove(session)
  lock:=filepath.Join(root,".ia-godot-install.lock");write(lock,[]byte("active"));check(false,false);remove(lock)
  write(filepath.Join(hook,"bridge.gd"),[]byte("foreign"));check(false,false)
  write(filepath.Join(hook,"bridge.gd"),godotBridgeLegacy12);check(false,true)
  d.PackPath=filepath.Join(root,"foreign.pck");check(false,false)
  d.PackPath=filepath.Join(root,"data.pck")
  remove(cfg);remove(filepath.Join(hook,"bridge.gd"));remove(hook);check(true,false)
  // Exact historical ownership permits restoration and subsequent upgrade, not play.
  for _,prior:=range [][]byte{godotBridgeLegacy12R8,godotBridgeLegacy12R12,godotBridgeLegacy12R15,godotBridgeLegacy12Fix21}{
   owner.Bridge=hash(prior)
   if !godotLegacyHistoricalBridgeSHA(owner.Bridge)||owner.Bridge==hash(godotBridgeLegacy12){t.Fatal("historical bridge identity")}
   raw,e=json.Marshal(owner);if e!=nil{t.Fatal(e)};write(filepath.Join(side,"owner-v1.json"),raw)
   check(true,false)
   mkdir(hook);write(filepath.Join(hook,"bridge.gd"),prior);write(cfg,[]byte(godotLegacyOverride));check(false,false)
   write(d.Launcher,[]byte("fixture"));write(d.PackPath,[]byte("fixture"))
   if e=godotRecover(d.Launcher);e!=nil{t.Fatal(e)}
   check(true,false)
  }
  d.ExportReady=false;check(false,false)
 })}
}
