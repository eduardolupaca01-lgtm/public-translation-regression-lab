//go:build windows

package main

import (
 "encoding/json"
 "fmt"
 "os"
 "os/exec"
 "path/filepath"
 "runtime"
 "time"
)

type chimeSession3 struct {
 Schema string `json:"schema"`
 Motor int `json:"motor"`
 Revision string `json:"revision"`
 State string `json:"state"`
 Mode string `json:"mode"`
 Entries int `json:"catalog_entries"`
 Prepared int `json:"prepared"`
 CatalogSHA string `json:"catalog_sha256"`
 PackSHA string `json:"pack_sha256,omitempty"`
 PreviousPack string `json:"previous_pack,omitempty"`
 RuntimeConfirmed bool `json:"presentation_verified"`
 OPUS bool `json:"opus_active"`
 F10 bool `json:"f10_active"`
 Error string `json:"error,omitempty"`
 Started int64 `json:"started_unix"`
}
func chimeStatusDir(root string)(string,error){
 for _,part:=range []string{"IA Traductora",".local","CHIME"}{
  root=filepath.Join(root,part)
  if e:=os.Mkdir(root,0700);e!=nil&&!os.IsExist(e){return "",e}
  s,e:=os.Lstat(root);if e!=nil||!s.IsDir()||s.Mode()&os.ModeSymlink!=0{return "",chimeErr("DIAG_PATH")}
 }
 return root,nil
}
func chimeWriteStatus(root string,s chimeSession3)error{
 dir,e:=chimeStatusDir(root);if e!=nil{return e}
 dest:=filepath.Join(dir,"diagnostico.json")
 if st,e:=os.Lstat(dest);e==nil&&!st.Mode().IsRegular(){return chimeErr("DIAG_FOREIGN")}
 b,e:=json.MarshalIndent(s,"","  ");if e!=nil{return e}
 tmp,e:=os.CreateTemp(dir,".status-*.tmp");if e!=nil{return e}
 name:=tmp.Name();defer os.Remove(name)
 if _,e=tmp.Write(b);e!=nil{tmp.Close();return e}
 if e=tmp.Close();e!=nil{return e}
 return os.Rename(name,dest)
}
func chimeLaunch(root,exe,mode string,v chimeVariantSet)error{
 prev,e:=chimeOwnedPack(root,v);if e!=nil{return e}
 s:=chimeSession3{Schema:"ia-chime-presentation-v4",Motor:21,Revision:chimeRevision3,State:"preparing",Mode:mode,Entries:v.Entries,CatalogSHA:v.SourceSHA,PreviousPack:prev,Started:time.Now().Unix()}
 if mode=="fixed"{s.Prepared=v.Changed;s.PackSHA=chimeSHA(v.Fixed)}
 if mode=="stable"{s.Prepared=v.StableChanged;s.PackSHA=chimeSHA(v.Stable)}
 if mode=="identity"{s.PackSHA=chimeSHA(v.Original)}
 finish:=func(state string,err error){s.State=state;if err!=nil{s.Error=err.Error()};_ = chimeWriteStatus(root,s)}
 if e=chimeWriteStatus(root,s);e!=nil{return e}
 if e=probeGameClosed();e!=nil{finish("error",e);return e}
 if e=chimeSelectPack(root,mode,v);e!=nil{finish("error",e);return e}
 s.State="prepared-render-pending";if e=chimeWriteStatus(root,s);e!=nil{return e}
 cmd:=exec.Command(exe);cmd.Dir=root
 if e=cmd.Start();e!=nil{finish("launch-error",e);if probeGameClosed()==nil{_ = chimeSelectPack(root,"original",v)};return e}
 finish("running-render-pending",nil)
 e=cmd.Wait()
 // The original may hand off execution to another process. Never remove an
 // in-use package; a subsequent launch can identify it exactly and recover.
 if probeGameClosed()==nil{
  if clean:=chimeSelectPack(root,"original",v);clean!=nil{finish("cleanup-pending",clean);return clean}
  finish("exited-restored",e)
 }else{finish("handoff-pending",e)}
 return e
}
func main(){
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 if len(os.Args)==2&&os.Args[1]=="--version"{return}
 self,e:=os.Executable();if e!=nil{probeError(e);return}
 root:=filepath.Dir(self);exe:=filepath.Join(root,"ReZERO-TPT.exe")
 if e=probeGameClosed();e!=nil{probeError(e);return}
 if e=chimeProbeCheckExe(exe);e!=nil{probeError(e);return}
 v,e:=chimeVariants(root);if e!=nil{probeError(e);return}
 mode:="fixed"
 if len(os.Args)==2{
  switch os.Args[1]{case "--estable":mode="stable";case "--identidad":mode="identity";case "--original":mode="original";case "--restaurar":
   if e=chimeSelectPack(root,"original",v);e!=nil{probeError(e);return}
   probeMessage("Paquete propio retirado; se conserva el juego original.",0x40);return
  default:probeError(chimeErr("BAD_ARGUMENT"));return}
 }else if len(os.Args)!=1{probeError(chimeErr("BAD_ARGUMENT"));return
 }else{
  choice:=probeMessage(fmt.Sprintf("Motor 21 · Chime CFSI\n\n%d entradas leídas. %d etiquetas con catálogo reconstruido en orden nativo.\n\nSí: abrir el juego con el catálogo corregido.\nNo: prueba de control con el catálogo inglés intacto.\nCancelar: no abrir.\n\nOPUS y F10 en partida todavía no verificados.",v.Entries,v.Changed),0x23)
  if choice==7{mode="identity"}else if choice!=6{return}
 }
 if e=chimeLaunch(root,exe,mode,v);e!=nil{probeError(e)}
}
