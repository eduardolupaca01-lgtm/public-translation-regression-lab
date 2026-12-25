//go:build windows

package main

import (
 "bytes"
 _ "embed"
 "encoding/json"
 "fmt"
 "os"
 "path/filepath"
 "unsafe"
)

//go:embed chime21.bin
var chimeLauncherBytes []byte

func chimeServerInstall(game string)(string,error){
 if e:=probeGameClosed();e!=nil{return "",e}
 if e:=chimeProbeCheckExe(game);e!=nil{return "",e}
 root:=filepath.Dir(game)
 v,e:=chimeVariants(root);if e!=nil{return "",e}
 if _,e=chimeOwnedPack(root,v);e!=nil{return "",e}
 p:=filepath.Join(root,chimeEntryName)
 if len(chimeLauncherBytes)<1024||!bytes.Equal(chimeLauncherBytes[:2],[]byte("MZ")){return "",chimeErr("LAUNCHER_BUILD")}
 if st,x:=os.Lstat(p);x==nil{
  if !st.Mode().IsRegular()||st.Size()!=int64(len(chimeLauncherBytes)){return "",chimeErr("FOREIGN_LAUNCHER")}
  b,x:=os.ReadFile(p);if x!=nil||!bytes.Equal(b,chimeLauncherBytes){return "",chimeErr("FOREIGN_LAUNCHER")}
 }else if !os.IsNotExist(x){return "",x
 }else if e=cnEscribe(p,chimeLauncherBytes);e!=nil{return "",e}
 return p,nil
}
func chimeServerReport(game string)string{
 root:=filepath.Dir(game);p:=filepath.Join(root,chimeEntryName)
 s:="\r\n[IA_CHIME] Motor 21 | "+chimeRevision3+" | OPUS y F10 no habilitados hasta verificar presentación."
 if st,e:=os.Lstat(p);e==nil&&st.Mode().IsRegular()&&st.Size()==int64(len(chimeLauncherBytes)){
  if b,e:=os.ReadFile(p);e==nil&&bytes.Equal(b,chimeLauncherBytes){s+="\r\n[IA_CHIME_ENTRADA_LISTA] "+chimeEntryName}
 }
 path:=filepath.Join(root,"IA Traductora",".local","CHIME","diagnostico.json")
 if st,e:=os.Lstat(path);e==nil&&st.Mode().IsRegular()&&st.Size()<32768{
  var data map[string]any
  if b,e:=os.ReadFile(path);e==nil&&json.Unmarshal(b,&data)==nil&&data["schema"]=="ia-chime-presentation-v4"&&data["motor"]==float64(21)&&data["revision"]==chimeRevision3{
   s+="\r\n[IA_CHIME_SESION] "+string(b)
  }
 }
 return s
}
func chimeServerStart(ui *iaUI){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 question:="Motor 21: instala Chime IA.exe junto al ejecutable original. La revisión reconstruye las cadenas contiguas según el lector nativo para probar la presentación; no modifica el CFSI base. Cierra el juego. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(question))),uintptr(unsafe.Pointer(iaUTF16("Servidor · CHIME CFSI"))),0x24|0x100)
 if yes!=6{return}
 game:=ui.nexasFile;ui.busy=true;ui.nexasOutput="";iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Verificando recursos Chime...")
 go func(){
  result,out:="IA_CHIME_INSTALACION_FALLO",""
  defer func(){
   if recover()!=nil{result="IA_CHIME_INSTALACION_FALLO";out=""}
   ui.mu.Lock();ui.nexasResult=result;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)
  }()
  var e error
  out,e=chimeServerInstall(game)
  if e==nil{result="IA_CHIME_ENTRADA_LISTA"}else{result=fmt.Sprintf("%s",iaSafeInstallCode(e.Error()))}
 }()
}
