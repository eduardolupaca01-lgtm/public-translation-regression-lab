// Lanzador portátil. No acepta órdenes, directorios ni ejecutables por parámetros.
package main

import (
 "crypto/sha256"
 "crypto/rand"
 "encoding/binary"
 "encoding/hex"
 "encoding/json"
 "errors"
 "fmt"
 "io"
 "os"
 "os/exec"
 "path/filepath"
 "strings"
 "syscall"
 "time"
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
 clickStarted:=time.Now()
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
  if c.Motor!="WOLF RPG"{return cmd.Run()}
  started:=clickStarted
  var nonce [16]byte
  if _,e=rand.Read(nonce[:]);e!=nil{return e}
  launchID:=hex.EncodeToString(nonce[:])
  makeCmd:=func()*exec.Cmd{
   next:=exec.Command(worker,c.Juego,c.Huella,c.Motor);next.Dir=side
   for _,v:=range os.Environ(){if !strings.HasPrefix(strings.ToUpper(v),"IA_WOLF_START_ID=")&&!strings.HasPrefix(strings.ToUpper(v),"IA_WOLF_CLICK_MS="){next.Env=append(next.Env,v)}}
   next.Env=append(next.Env,"IA_WOLF_START_ID="+launchID,fmt.Sprintf("IA_WOLF_CLICK_MS=%d",started.UnixMilli()))
   return next
  }
  // Retry only failed CreateProcess or an early worker exit before its
  // mandatory launch receipt. Once the worker can launch a game, never retry.
  for boot:=0;boot<2;boot++{
   cmd=makeCmd()
   for n:=0;;n++{
    e=cmd.Start()
    if e==nil{break}
    if n>=5||time.Since(started)>=15*time.Second||!(errors.Is(e,syscall.Errno(5))||errors.Is(e,syscall.Errno(32))||errors.Is(e,syscall.Errno(33))){return fmt.Errorf("IA_WOLF_LANZAR_LECTOR: %w",e)}
    time.Sleep(time.Duration(n+1)*200*time.Millisecond)
    cmd=makeCmd()
   }
   if e=cmd.Wait();e==nil{return nil}
   var receipt struct {Launch_id string}
   raw,err:=os.ReadFile(filepath.Join(filepath.Dir(side),"launch.json"))
   // Only absence of a valid receipt permits the single early retry.
   if boot==0&&time.Since(started)<14*time.Second&&(err!=nil||json.Unmarshal(raw,&receipt)!=nil||receipt.Launch_id!=launchID){
    time.Sleep(1200*time.Millisecond);continue
   }
   break
  }
  // Replace 'exit status 1' with the current session's diagnostic if available.
  for _,name:=range []string{"launch.json","worker.json"}{
   file:=filepath.Join(filepath.Dir(side),name)
   st,err:=os.Stat(file);if err!=nil||st.Size()>8192||st.ModTime().Before(started.Add(-2*time.Second)){continue}
   raw,err:=os.ReadFile(file);if err!=nil{continue}
   var info struct { State,Reason,Game_sha,Revision string }
   if json.Unmarshal(raw,&info)!=nil||info.Game_sha!=c.Huella[:12]||info.Revision!="nativo-v4.37"||info.State!="error"{continue}
   if info.Reason!=""&&len(info.Reason)<=120&&strings.IndexFunc(info.Reason,func(r rune)bool{return !(r>='A'&&r<='Z'||r>='a'&&r<='z'||r>='0'&&r<='9'||r=='_')})==-1{
    return fmt.Errorf("IA_WOLF: %s. Consulta Estado / Diagnóstico.",info.Reason)
   }
  }
  return errors.New("IA_WOLF_LECTOR_SIN_DIAGNOSTICO. Copia Estado / Diagnóstico.")
 }
 if c.Perfil!="original"{return errors.New("IA_PERFIL_DESCONOCIDO")}
 return cmd.Run()
}
func main(){if e:=iniciar();e!=nil{fallo(e.Error());os.Exit(1)}}


