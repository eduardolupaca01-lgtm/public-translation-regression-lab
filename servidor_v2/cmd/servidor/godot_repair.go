package main

import (
 "os"
 "path/filepath"
 "strings"
)

// No current PCK/header requirement for recovery: selection is only
// used to find the exact owned sidecar. All activation bytes are
// individually checked by godotRecover before any rename.
func godotRecoverySelection(selected string)(string,godotOwner,error){
 var m godotOwner
 p,e:=filepath.Abs(selected)
 if e!=nil||!godotFile(p){return "",m,godotErr("SELECCION_INVALIDA")}
 root:=filepath.Dir(p);side:=filepath.Join(root,godotSide)
 m,e=godotOwnerAt(side);if e!=nil{return "",m,e}
 name:=filepath.Base(p)
 if m.Target==nil{
  if !strings.EqualFold(name,"project.godot"){return "",m,godotErr("JUEGO_ORIGINAL_DISTINTO")}
 }else{
  if !strings.EqualFold(name,m.Target.Launcher)&&!(m.Target.Kind=="external-pck"&&strings.EqualFold(name,m.Target.Pack)){return "",m,godotErr("JUEGO_ORIGINAL_DISTINTO")}
 }
 return root,m,nil
}

func godotRepairEngine(side,replacement string)error{
 // Called under install lock, after validating exact owned manifest,
 // idle game, unchanged original target and absent activation files.
 // Retain old worker/manifest, never touch database, saves or resources.
 engine,owner:=filepath.Join(side,"engine"),filepath.Join(side,"owner-v1.json")
 if !godotFile(owner){return godotErr("PROPIEDAD_NO_VERIFICADA")}
 hasEngine:=!godotAbsent(engine)
 if hasEngine{
  st,e:=os.Lstat(engine)
  if e!=nil||!st.IsDir()||st.Mode()&os.ModeSymlink!=0||!godotDir(engine){return godotErr("MOTOR_NO_VERIFICADO")}
 }
 backup,e:=os.MkdirTemp(side,"retired-engine-");if e!=nil{return e}
 oldEngine,oldOwner:=filepath.Join(backup,"engine"),filepath.Join(backup,"owner-v1.json")
 if hasEngine{if e=os.Rename(engine,oldEngine);e!=nil{_ =os.Remove(backup);return e}}
 if e=os.Rename(owner,oldOwner);e!=nil{
  if hasEngine{if os.Rename(oldEngine,engine)!=nil{return godotErr("REPARACION_PENDIENTE")}}
  _ =os.Remove(backup);return e
 }
 if e=os.Rename(filepath.Join(replacement,"engine"),engine);e!=nil{
  if hasEngine{if os.Rename(oldEngine,engine)!=nil{return godotErr("REPARACION_PENDIENTE")}}
  if os.Rename(oldOwner,owner)!=nil{return godotErr("REPARACION_PENDIENTE")}
  _ =os.Remove(backup);return e
 }
 if e=os.Rename(filepath.Join(replacement,"owner-v1.json"),owner);e!=nil{
  if os.Rename(engine,filepath.Join(replacement,"engine"))!=nil{return godotErr("REPARACION_PENDIENTE")}
  if hasEngine{if os.Rename(oldEngine,engine)!=nil{return godotErr("REPARACION_PENDIENTE")}}
  if os.Rename(oldOwner,owner)!=nil{return godotErr("REPARACION_PENDIENTE")}
  _ =os.Remove(backup);return e
 }
 return nil
}
