package main

import (
 "crypto/md5"
 "encoding/json"
 "os"
 "path/filepath"
 "strings"
)

// Enrich only an existing, target-bound plan for a verified Dialogic
// export. Preserve prior entries, memory and original game files.
func godot53RefreshDialogicPlan(d godotDetection,target *godotTarget,destination string) error {
 if target==nil||d.Kind!="external-pck"||!godotFile(destination){return nil}
 old,e:=godotRead(destination,godotPreparePlanLimit)
 if e!=nil{return nil}
 var plan godotPreparePlan
 if json.Unmarshal(old,&plan)!=nil||plan.Schema!=godotPrepareSchema||plan.Target!=target.PackSHA||len(plan.Sources)>godotPrepareLimit{return nil}
 seen:=map[string]bool{};textBytes:=0
 for _,s:=range plan.Sources{if !godotPrepareEligible(s){return nil};seen[s]=true;textBytes+=len(s)+16}
 found:=false;var readBytes uint64;added:=0
 visit:=func(f *os.File,name string,off,size uint64,checksum [16]byte)error{
  normalized:=strings.ToLower(strings.TrimPrefix(name,"res://"))
  if normalized=="addons/dialogic/modules/text/node_dialog_text.gdc"||normalized=="addons/dialogic/modules/text/node_dialog_text.gd"{found=true;return nil}
  if !godot51TimelineName(name)||size==0||size>godotPrepareFileLimit||readBytes+size>32<<20{return nil}
  b:=make([]byte,int(size));if _,e:=f.ReadAt(b,int64(off));e!=nil||md5.Sum(b)!=checksum{return godotErr("PREPARACION_DIALOGIC_INTEGRIDAD")}
  readBytes+=size
  godot51Timeline(name,b,func(s string){
   for _,p:=range godot51PrepareCandidates(s){
    if seen[p]||len(plan.Sources)>=godotPrepareLimit||textBytes+len(p)+16>godotPrepareTextLimit{continue}
    seen[p]=true;plan.Sources=append(plan.Sources,p);textBytes+=len(p)+16;added++
   }
  })
  return nil
 }
 if e=godotPackInventoryVisit(d.PackPath,d.PackOffset,true,visit);e!=nil||!found||added==0{return nil}
 after,e:=godotTargetFor(d);if e!=nil||!godotSameTarget(target,after){return godotErr("JUEGO_ORIGINAL_DISTINTO")}
 raw,e:=json.Marshal(plan);if e!=nil||len(raw)>godotPreparePlanLimit{return nil}
 tmp,e:=os.CreateTemp(filepath.Dir(destination),".dialogic-plan-*");if e!=nil{return nil}
 defer os.Remove(tmp.Name())
 _,we:=tmp.Write(raw);se:=tmp.Sync();ce:=tmp.Close()
 if we!=nil||se!=nil||ce!=nil{return nil}
 // The installer holds the game lock and verified the worker is stopped.
 // os.Rename replaces atomically when supported; failure keeps old plan.
 if e=os.Rename(tmp.Name(),destination);e!=nil{return nil}
 return nil
}
