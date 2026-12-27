//go:build windows

package main
import (
 "bytes"
 _ "embed"
 "debug/pe"
 "encoding/binary"
 "encoding/json"
 "errors"
 "fmt"
 "io"
 "os"
 "os/exec"
 "path/filepath"
 "runtime"
 "strings"
 "syscall"
 "unsafe"
)
//go:embed gust26.bin
var gustLauncherBytes []byte
const gustEntry="Gust Engine IA.exe"
const gustReceipt=".ia-gust-install-v1"
const gustRevision="gust-v0.3"
type gustInfo struct{Bytes int64}
func gustMessage(root string)string{return filepath.Join(root,"MASTER","ENG","fixed_data","message","message.xml.e")}
func gustPrefix(p string,n int)([]byte,error){
 if !chimeRegular(p){return nil,errors.New("IA_GUST_RECURSO_NO_REGULAR")}
 f,e:=os.Open(p);if e!=nil{return nil,e};defer f.Close();b:=make([]byte,n);_,e=io.ReadFull(f,b);return b,e
}
func gustProbe(game string)(gustInfo,error){
 var r gustInfo
 game,e:=filepath.Abs(game);if e!=nil{return r,e};root:=filepath.Dir(game)
 master:=filepath.Join(root,"MASTER");eng:=filepath.Join(master,"ENG");fixed:=filepath.Join(eng,"fixed_data")
 for _,d:=range []string{root,master,eng,fixed,filepath.Join(fixed,"message"),filepath.Join(root,"Motor")}{if !kiriSafeDir(d){return r,errors.New("IA_GUST_DIRECTORIO")}}
 if !chimeRegular(game)||!strings.EqualFold(filepath.Ext(game),".exe")||strings.HasSuffix(strings.ToLower(filepath.Base(game))," ia.exe"){return r,errors.New("IA_GUST_EXE")}
 f,e:=pe.Open(game);if e!=nil{return r,errors.New("IA_GUST_PE")};machine:=f.Machine;f.Close()
 if machine!=pe.IMAGE_FILE_MACHINE_AMD64{return r,errors.New("IA_GUST_ABI_X64_REQUERIDA")}
 h,e:=os.Open(game);if e!=nil{return r,e};raw,e:=io.ReadAll(io.LimitReader(h,(64<<20)+1));h.Close()
 if e!=nil||len(raw)>64<<20||!bytes.Contains(raw,[]byte("message.xml"))||!bytes.Contains(raw,[]byte("NAME_LABEL"))||!bytes.Contains(raw,[]byte("MASTER")){return r,errors.New("IA_GUST_PERFIL_FT_NO_VERIFICADO")}
 for _,n:=range []string{"system.rdb","ScreenLayout.rdb"}{b,e:=gustPrefix(filepath.Join(root,"Motor",n),8);if e!=nil||string(b)!="_DRK0000"{return r,errors.New("IA_GUST_RDB_NO_VERIFICADO")}}
 msg:=gustMessage(root);b,e:=gustPrefix(msg,16);s,x:=os.Stat(msg)
 if e!=nil||x!=nil||s.Size()<48||s.Size()>32<<20||s.Size()%16!=0||binary.LittleEndian.Uint32(b[:4])!=3||binary.LittleEndian.Uint32(b[4:8])==0||binary.LittleEndian.Uint32(b[4:8])>32<<20{return r,errors.New("IA_GUST_XML_E_FT_V3")}
 r.Bytes=s.Size();return r,nil
}
func gustSummary(r gustInfo)string{return fmt.Sprintf("GUST ENGINE V0.3 · perfil FT x64 · XML.E v3 · tabla ENG %.1f KiB. Consultas nativas en vivo para FT verificado. OPUS local; sin cuadros externos.",float64(r.Bytes)/1024)}
func gustSide(root string,create bool)(string,error){
 for _,n:=range []string{"IA Traductora",".local","GUST"}{
  root=filepath.Join(root,n);if create{if e:=os.Mkdir(root,0700);e!=nil&&!os.IsExist(e){return "",e}}
  if !kiriSafeDir(root){return "",errors.New("IA_GUST_SIDE")}
 };return root,nil
}
func gustInstall(game string)(string,error){
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 game,e:=filepath.Abs(game);if e!=nil{return "",e};root:=filepath.Dir(game)
 name,_:=syscall.UTF16PtrFromString("Local\\IAGust-"+chimeSHA([]byte(strings.ToLower(root))))
 h,_,e:=probeKernel32.NewProc("CreateMutexW").Call(0,1,uintptr(unsafe.Pointer(name)));if h==0{return "",e};defer probeKernel32.NewProc("CloseHandle").Call(h)
 if e==syscall.Errno(183){return "",errors.New("IA_GUST_SESION_ACTIVA")};defer probeKernel32.NewProc("ReleaseMutex").Call(h)
 if _,e=gustProbe(game);e!=nil{return "",e};if e=kiriClosed(game);e!=nil{return "",errors.New("IA_GUST_JUEGO_ABIERTO")}
 if len(gustLauncherBytes)<1024||string(gustLauncherBytes[:2])!="MZ"{return "",errors.New("IA_GUST_BUILD")}
 pins,e:=chimePayloadPins();if e!=nil{return "",e}
 prepName,_:=syscall.UTF16PtrFromString("Local\\IAGustPrepare-"+chimeSHA([]byte(strings.ToLower(root))))
 ph,_,pe:=probeKernel32.NewProc("CreateMutexW").Call(0,1,uintptr(unsafe.Pointer(prepName)));if ph==0{return "",pe}
 if pe==syscall.Errno(183){probeKernel32.NewProc("CloseHandle").Call(ph);return "",errors.New("IA_GUST_CIERRA_PREPARACION_ANTERIOR_Y_REINTENTA")}
 defer func(){if ph!=0{probeKernel32.NewProc("ReleaseMutex").Call(ph);probeKernel32.NewProc("CloseHandle").Call(ph)}}()
 side,e:=gustSide(root,true);if e!=nil{return "",e};msg:=gustMessage(root)
 if _,x:=os.Lstat(filepath.Join(side,"active-resource-v1.json"));!os.IsNotExist(x){return "",errors.New("IA_GUST_RESTAURAR_PRIMERO")}
 original,e:=os.ReadFile(msg);if e!=nil||len(original)>32<<20{return "",errors.New("IA_GUST_XML_READ")}
 pin:=chimeSHA(original);gamePin:=chimeFileHash(game);if gamePin==""{return "",errors.New("IA_GUST_GAME_HASH")}
 rec:=map[string]any{"schema":"ia-gust-install-v1","motor":26,"revision":gustRevision,"game":filepath.Base(game),"launcher_sha256":chimeSHA(gustLauncherBytes),"game_sha256":gamePin,"original_sha256":pin,"opus":pins}
 expected,e:=json.Marshal(rec);if e!=nil{return "",e}
 pp:=filepath.Join(root,gustEntry);rp:=filepath.Join(root,gustReceipt);installed,upgrade:=false,false;oldSHA,oldRev:="",""
 if _,x:=os.Lstat(pp);x==nil{
  if !chimeRegular(pp){return "",errors.New("IA_GUST_ENTRADA_AJENA")}
  got:=chimeFileHash(pp);if got==rec["launcher_sha256"]{installed=true}else if got==gustV01SHA{upgrade=true;oldSHA=gustV01SHA;oldRev="gust-v0.1"}else if got==gustV02SHA{upgrade=true;oldSHA=gustV02SHA;oldRev="gust-v0.2"}else{return "",errors.New("IA_GUST_ENTRADA_AJENA")}
 }else if !os.IsNotExist(x){return "",x}
 oldRec:=map[string]any{};for k,v:=range rec{oldRec[k]=v};oldRec["revision"]=oldRev;oldRec["launcher_sha256"]=oldSHA
 previous,e:=json.Marshal(oldRec);if e!=nil{return "",e}
 if _,x:=os.Lstat(rp);x==nil{
  if !chimeRegular(rp){return "",errors.New("IA_GUST_RECIBO_AJENO")}
  got:=chimeFileHash(rp);if (installed&&got!=chimeSHA(expected))||(upgrade&&got!=chimeSHA(previous))||(!installed&&!upgrade){return "",errors.New("IA_GUST_RECIBO_AJENO_O_RECURSO_CAMBIADO")}
 }else if !os.IsNotExist(x)||installed||upgrade{return "",errors.New("IA_GUST_RECIBO_INCOMPLETO")}
 backup:=filepath.Join(side,"original-message.xml.e")
 if _,x:=os.Lstat(backup);x==nil{
  if !chimeRegular(backup)||chimeFileHash(backup)!=pin{return "",errors.New("IA_GUST_RESPALDO_AJENO")}
 }else if !os.IsNotExist(x)||installed||upgrade{return "",errors.New("IA_GUST_RESPALDO_INCOMPLETO")}else{if e=cnEscribe(backup,original);e!=nil{return "",e}}
 self,e:=os.Executable();if e!=nil{return "",e};pkg,e:=readPackage(self);if e!=nil{return "",e};defer pkg.Close()
 if e=chimeInstallEngine(side,pkg);e!=nil{return "",e}
 if !installed{
  if e=kiriClosed(game);e!=nil||chimeFileHash(msg)!=pin{return "",errors.New("IA_GUST_JUEGO_ABIERTO_O_CAMBIO")}
  if upgrade{
   old,e:=os.ReadFile(pp);if e!=nil||chimeSHA(old)!=oldSHA||chimeFileHash(rp)!=chimeSHA(previous){return "",errors.New("IA_GUST_ANTERIOR_HASH")}
   oldEntry:=filepath.Join(side,"GustEngine-"+oldSHA[:16]+".bak")
   if _,x:=os.Lstat(oldEntry);x==nil{if !chimeRegular(oldEntry)||chimeFileHash(oldEntry)!=oldSHA{return "",errors.New("IA_GUST_RESPALDO_AJENO")}}else if os.IsNotExist(x){if e=cnEscribe(oldEntry,old);e!=nil{return "",e}}else{return "",x}
   if e=chimeAtomic(pp,gustLauncherBytes);e!=nil{return "",errors.New("IA_GUST_CIERRA_PREPARACION_ANTERIOR_Y_REINTENTA")}
   if e=chimeAtomic(rp,expected);e!=nil{_ = chimeAtomic(pp,old);return "",e}
  }else{
   if e=cnEscribe(pp,gustLauncherBytes);e!=nil{return "",e}
   if e=cnEscribe(rp,expected);e!=nil{if chimeFileHash(pp)==rec["launcher_sha256"]{os.Remove(pp)};return "",e}
  }
 }
 probeKernel32.NewProc("ReleaseMutex").Call(ph);probeKernel32.NewProc("CloseHandle").Call(ph);ph=0
 cmd:=exec.Command(pp,"--prepare");cmd.Dir=root;cmd.SysProcAttr=&syscall.SysProcAttr{HideWindow:true,CreationFlags:0x08000000}
 if cmd.Start()==nil{_ = cmd.Process.Release()}
 return pp,nil
}
func gustReport(game string)string{
 r,e:=gustProbe(game);if e!=nil{return "\r\n[IA_GUST] "+iaSafeInstallCode(e.Error())}
 s:="\r\n[IA_GUST] "+gustSummary(r)
 side,e:=gustSide(filepath.Dir(game),false);if e!=nil{return s}
 for _,name:=range []string{"diagnostico-prep.json","diagnostico.json"}{
  b,e:=godotRead(filepath.Join(side,name),1<<20);if e==nil{var r map[string]any;if json.Unmarshal(b,&r)==nil&&r["revision"]==gustRevision{s+="\r\n[IA_GUST] "+string(b)}}
 };return s
}
func gustStart(ui *iaUI){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 q:="Cierra el juego. Se instalará Gust Engine IA.exe y OPUS local. El perfil FT verificado prepara los textos iniciales durante 15 segundos antes de abrir; usa las consultas nativas de mensajes y actualiza las traducciones durante la partida. Otros perfiles usan recursos preparados al iniciar. F10 muestra cobertura. Shift abre el original. Sin cuadros externos ni edición de imágenes. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(q))),uintptr(unsafe.Pointer(iaUTF16("Servidor · GUST ENGINE"))),0x24|0x100);if yes!=6{return}
 game:=ui.nexasFile;ui.busy=true;ui.nexasOutput="";iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Verificando perfil FT y OPUS local...")
 go func(){
  result,out:="IA_GUST_INSTALACION_FALLO",""
  defer func(){if recover()!=nil{result="IA_GUST_INSTALACION_FALLO";out=""};ui.mu.Lock();ui.nexasResult=result;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)}()
  var e error;out,e=gustInstall(game);if e==nil{result="IA_GUST_ENTRADA_LISTA"}else{result=iaSafeInstallCode(e.Error())}
 }()
}
