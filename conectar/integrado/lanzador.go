// Lanzador portátil. No acepta órdenes, directorios ni ejecutables por parámetros.
package main

import (
 "crypto/sha256"
 "encoding/binary"
 "encoding/hex"
 "encoding/json"
 "errors"
 "io"
 "os"
 "os/exec"
 "path/filepath"
 "strings"
 "syscall"
 "unsafe"
)
type contrato struct { Juego, Huella, Perfil, Aux, Puente, Ajustes, Motor, Pack string }
func comprobar(path,sha string)bool{
 st,e:=os.Lstat(path); if e!=nil||!st.Mode().IsRegular()||st.Mode()&os.ModeSymlink!=0{return false}
 f,e:=os.Open(path);if e!=nil{return false};defer f.Close()
 h:=sha256.New();_,e=io.Copy(h,f);return e==nil&&hex.EncodeToString(h.Sum(nil))==sha
}
func fallo(code string){
 t,_:=syscall.UTF16PtrFromString(code);h,_:=syscall.UTF16PtrFromString("IA Traductora")
 syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0,uintptr(unsafe.Pointer(t)),uintptr(unsafe.Pointer(h)),0x10)
}
func iniciar()error{
 self,e:=os.Executable();if e!=nil{return e}
 f,e:=os.Open(self);if e!=nil{return e};defer f.Close()
 st,e:=f.Stat();if e!=nil{return e}
 var end [12]byte
 if _,e=f.ReadAt(end[:],st.Size()-12);e!=nil||string(end[4:])!="IAGAME02"{return errors.New("IA_ENTRADA_NO_VALIDA")}
 n:=int64(binary.LittleEndian.Uint32(end[:4]));if n<=0||n>8192{return errors.New("IA_RECIBO")}
 data:=make([]byte,n);var c contrato
 if _,e=f.ReadAt(data,st.Size()-12-n);e!=nil||json.Unmarshal(data,&c)!=nil||!filepath.IsLocal(c.Juego)||filepath.Base(c.Juego)!=c.Juego||!strings.EqualFold(filepath.Ext(c.Juego),".exe")||strings.HasSuffix(strings.ToLower(c.Juego),"ia.exe"){return errors.New("IA_DESTINO")}
 dir:=filepath.Dir(self);game:=filepath.Join(dir,c.Juego)
 if !comprobar(game,c.Huella){return errors.New("IA_JUEGO_CAMBIADO. Vuelve a instalar la IA para esta versión.")}
 cmd:=exec.Command(game);cmd.Dir=dir
 if c.Perfil=="classic"{
  side:=filepath.Join(dir,"IA Traductora RenPy");entry:=filepath.Join(side,"classic_entry.py")
  if !filepath.IsLocal(c.Pack)||!comprobar(entry,c.Aux)||!comprobar(filepath.Join(side,"classic_start.py"),c.Puente)||!comprobar(filepath.Join(side,"client.py"),c.Ajustes){return errors.New("IA_RENPY_VERIFICAR_CLASICO")}
  cmd=exec.Command(game,"--python",entry);cmd.Dir=dir
  for _,v:=range os.Environ(){
   k:=strings.ToUpper(strings.SplitN(v,"=",2)[0])
   if !strings.HasPrefix(k,"IA_RENPY_CLASSIC_")&&k!="PYTHONHOME"&&k!="PYTHONPATH"{cmd.Env=append(cmd.Env,v)}
  }
  cmd.Env=append(cmd.Env,"IA_RENPY_CLASSIC_ROOT="+dir,"IA_RENPY_CLASSIC_GAME="+filepath.Join(dir,c.Pack))
  return cmd.Run()
 }
 if c.Perfil=="legacy"{
  side:=filepath.Join(dir,"IA Traductora Godot");worker:=filepath.Join(side,"engine","IATraductora.exe")
  if !comprobar(worker,c.Aux)||!comprobar(filepath.Join(dir,"override.cfg"),c.Ajustes)||!comprobar(filepath.Join(dir,"ia_godot_bridge","bridge.gd"),c.Puente){return errors.New("IA_GODOT_REVISAR_INSTALACION")}
  cmd=exec.Command(worker,"--godot-root",dir,"--godot-legacy-launch",c.Juego,"--diagnostic-file",filepath.Join(side,"worker-startup.json"));cmd.Dir=dir
  return cmd.Run()
 }
 if c.Perfil=="lectura2"{
  if c.Motor!="WOLF RPG"&&c.Motor!="RPG Bakin"&&c.Motor!="JavaScript"{return errors.New("IA_MOTOR")}
  slug:=map[string]string{"WOLF RPG":"WOLF","RPG Bakin":"Bakin","JavaScript":"JavaScript"}[c.Motor]
  side:=filepath.Join(dir,"IA Traductora",".local",slug,"engine")
  worker:=filepath.Join(side,"IATraductora.exe")
  if !comprobar(worker,c.Aux){return errors.New("IA_LECTOR_INCOMPLETO. Usa Estado / Diagnóstico.")}
  cmd=exec.Command(worker,c.Juego,c.Huella,c.Motor);cmd.Dir=side
  return cmd.Run()
 }
 if c.Perfil!="original"{return errors.New("IA_PERFIL_DESCONOCIDO")}
 return cmd.Run()
}
func main(){if e:=iniciar();e!=nil{fallo(e.Error());os.Exit(1)}}
