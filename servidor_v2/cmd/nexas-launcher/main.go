package main

import (
 "bufio"
 "crypto/sha256"
 "encoding/hex"
 "encoding/json"
 "errors"
 "fmt"
 "io"
 "os"
 "os/exec"
 "path/filepath"
 "strings"
)
type receipt struct{
 Schema string `json:"schema"`
 Profile string `json:"profile"`
 GameEXE string `json:"game_exe"`
 GameSHA string `json:"game_sha256"`
 LauncherSHA string `json:"launcher_sha256"`
 EngineFiles map[string]string `json:"engine_files"`
}
func digest(p string)(string,error){
 st,e:=os.Lstat(p);if e!=nil||!st.Mode().IsRegular()||st.Mode()&os.ModeSymlink!=0{return "",errors.New("IA_NEXAS_RUTA")}
 f,e:=os.Open(p);if e!=nil{return "",e};defer f.Close();h:=sha256.New();if _,e=io.Copy(h,f);e!=nil{return "",e};return hex.EncodeToString(h.Sum(nil)),nil
}
func verified(p,expected string)bool{q,e:=digest(p);return e==nil&&q==expected}
func run()error{
 own,e:=os.Executable();if e!=nil{return e};root:=filepath.Dir(own)
 side:=filepath.Join(root,"IA Traductora",".local","NeXAS")
 engine:=filepath.Join(side,"engine")
 raw,e:=os.ReadFile(filepath.Join(root,".ia-nexas-install-v1"));var rc receipt
 if e!=nil||len(raw)>65536||json.Unmarshal(raw,&rc)!=nil||rc.Schema!="ia-nexas-install-v1"||rc.Profile!="nexas-1.05-pac3-bin-v1"||filepath.Base(rc.GameEXE)!=rc.GameEXE||len(rc.EngineFiles)!=17{return errors.New("IA_NEXAS_NO_INSTALADO")}
 game:=filepath.Join(root,rc.GameEXE)
 if !verified(game,rc.GameSHA)||!verified(own,rc.LauncherSHA){return errors.New("IA_NEXAS_INSTALACION_CAMBIADA")}
 for n,h:=range rc.EngineFiles{
  rel:=filepath.Clean(filepath.FromSlash(n))
  if rel=="."||rel==".."||strings.HasPrefix(rel,".."+string(filepath.Separator))||filepath.IsAbs(rel)||!verified(filepath.Join(engine,rel),h){return errors.New("IA_NEXAS_ASSET_CAMBIADO")}
 }
 worker:=filepath.Join(engine,"IATraductora.exe")
 if rc.EngineFiles["IATraductora.exe"]==""{return errors.New("IA_NEXAS_WORKER_AUSENTE")}
 lock:=filepath.Join(side,"session.lock")
 f,e:=os.OpenFile(lock,os.O_WRONLY|os.O_CREATE|os.O_EXCL,0600);if e!=nil{return errors.New("IA_NEXAS_SESION_OCUPADA")};f.Close();defer os.Remove(lock)
 fmt.Println("NeXAS IA · Motor 17 · Preparando traducción local. No cierres esta ventana.")
 cmd:=exec.Command(worker,"--nexas-session","--game",game,"--side",side);cmd.Dir=engine
 cmd.Stdout=os.Stdout;cmd.Stderr=os.Stderr
 e=cmd.Run()
 if b,err:=os.ReadFile(filepath.Join(side,"diagnostic.json"));err==nil&&len(b)<65536{fmt.Println(string(b))}
 return e
}
func main(){if err:=run();err!=nil{fmt.Fprintln(os.Stderr,err);fmt.Println("Pulsa Enter para cerrar.");_,_=bufio.NewReader(os.Stdin).ReadString('\n');os.Exit(1)}}
