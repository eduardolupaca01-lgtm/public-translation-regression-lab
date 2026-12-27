//go:build windows

package main
import (
 "bytes"
 _ "embed"
 "debug/pe"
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
//go:embed gamemaker25.bin
var gamemakerLauncherBytes []byte
const pgEntry="Game Maker IA.exe"
const pgReceipt=".ia-gamemaker-install-v1"
const pgRevision="gamemaker-v0.3"
type pgInfo struct{Format string; Bytes int64}
func pgProbe(game string)(pgInfo,error){
 var r pgInfo
 game,e:=filepath.Abs(game);if e!=nil{return r,e}
 root:=filepath.Dir(game);data:=filepath.Join(root,"Resources","data")
 for _,d:=range []string{root,filepath.Join(root,"Resources"),data}{if !kiriSafeDir(d){return r,errors.New("IA_GAME_MAKER_DIRECTORIO")}}
 for _,p:=range []string{game,filepath.Join(root,"libcocos2d.dll"),filepath.Join(data,"project.json"),filepath.Join(data,"info.json")}{if !chimeRegular(p){return r,errors.New("IA_GAME_MAKER_RECURSOS")}}
 if !strings.EqualFold(filepath.Ext(game),".exe")||strings.HasSuffix(strings.ToLower(filepath.Base(game))," ia.exe"){return r,errors.New("IA_GAME_MAKER_EXE")}
 f,e:=pe.Open(game);if e!=nil{return r,errors.New("IA_GAME_MAKER_PE")};machine:=f.Machine;f.Close()
 if machine!=pe.IMAGE_FILE_MACHINE_I386{return r,errors.New("IA_GAME_MAKER_ABI_X86_REQUERIDA")}
 h,e:=os.Open(game);if e!=nil{return r,e};raw,e:=io.ReadAll(io.LimitReader(h,(64<<20)+1));h.Close()
 if e!=nil||len(raw)>64<<20||!bytes.Contains(raw,[]byte("?getText@TextData@data@agtk@@QAEPBDPBD@Z\x00")){return r,errors.New("IA_GAME_MAKER_TEXTDATA_NO_VERIFICADO")}
 project:=filepath.Join(data,"project.json");s,e:=os.Stat(project);if e!=nil||s.Size()>512<<20||s.Size()<4{return r,errors.New("IA_GAME_MAKER_PROJECT_SIZE")}
 h,e=os.Open(project);if e!=nil{return r,e};buf:=make([]byte,4096);n,e:=h.Read(buf);h.Close();if n<4{return r,errors.New("IA_GAME_MAKER_PROJECT_HEADER")}
 b:=bytes.TrimSpace(bytes.TrimPrefix(buf[:n],[]byte{0xef,0xbb,0xbf}))
 if bytes.HasPrefix(b,[]byte("enc")){r.Format="enc"}else if bytes.HasPrefix(b,[]byte("{")){r.Format="JSON"}else{return r,errors.New("IA_GAME_MAKER_FORMATO")}
 r.Bytes=s.Size();return r,nil
}
func pgSummary(r pgInfo)string{return fmt.Sprintf("Game Maker · Pixel Game Maker MV x86, TextData nativo · %s · %.1f MiB. V0.3. Letras compatibles y reflujo de dialogos. OPUS local, originales intactos.",r.Format,float64(r.Bytes)/(1024*1024))}
func pgSide(root string,create bool)(string,error){
 for _,n:=range []string{"IA Traductora",".local","GAMEMAKER"}{
  root=filepath.Join(root,n);if create{if e:=os.Mkdir(root,0700);e!=nil&&!os.IsExist(e){return "",e}}
  if !kiriSafeDir(root){return "",errors.New("IA_GAME_MAKER_SIDE")}
 };return root,nil
}
func pgInstall(game string)(string,error){
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 game,e:=filepath.Abs(game);if e!=nil{return "",e};root:=filepath.Dir(game)
 name,_:=syscall.UTF16PtrFromString("Local\\IAGameMaker-"+chimeSHA([]byte(strings.ToLower(root))))
 h,_,e:=probeKernel32.NewProc("CreateMutexW").Call(0,1,uintptr(unsafe.Pointer(name)));if h==0{return "",e};defer probeKernel32.NewProc("CloseHandle").Call(h)
 if e==syscall.Errno(183){return "",errors.New("IA_GAME_MAKER_SESION_ACTIVA")};defer probeKernel32.NewProc("ReleaseMutex").Call(h)
 if _,e=pgProbe(game);e!=nil{return "",e};if e=kiriClosed(game);e!=nil{return "",errors.New("IA_GAME_MAKER_JUEGO_ABIERTO")}
 if len(gamemakerLauncherBytes)<1024||string(gamemakerLauncherBytes[:2])!="MZ"{return "",errors.New("IA_GAME_MAKER_BUILD")}
 pins,e:=chimePayloadPins();if e!=nil{return "",e}
 rec:=map[string]any{"schema":"ia-gamemaker-install-v1","motor":25,"revision":pgRevision,"game":filepath.Base(game),"launcher_sha256":chimeSHA(gamemakerLauncherBytes),"opus":pins}
 for k,p:=range map[string]string{"game_sha256":game,"cocos_sha256":filepath.Join(root,"libcocos2d.dll"),"project_sha256":filepath.Join(root,"Resources","data","project.json"),"info_sha256":filepath.Join(root,"Resources","data","info.json")}{
  v:=chimeFileHash(p);if v==""{return "",errors.New("IA_GAME_MAKER_HASH")};rec[k]=v
 }
 expected,e:=json.Marshal(rec);if e!=nil{return "",e};pp:=filepath.Join(root,pgEntry);rp:=filepath.Join(root,pgReceipt);installed,upgrade:=false,false;priorSHA:="";priorRevision:=""
 if _,x:=os.Lstat(pp);x==nil{
  if !chimeRegular(pp){return "",errors.New("IA_GAME_MAKER_ENTRADA_AJENA")}
  got:=chimeFileHash(pp);if got==rec["launcher_sha256"]{installed=true}else if got==pgV01SHA{upgrade=true;priorSHA=pgV01SHA;priorRevision="gamemaker-v0.1"}else if got==pgV02SHA{upgrade=true;priorSHA=pgV02SHA;priorRevision="gamemaker-v0.2"}else{return "",errors.New("IA_GAME_MAKER_ENTRADA_AJENA")}
 }else if !os.IsNotExist(x){return "",x}
 oldRec:=map[string]any{};for k,v:=range rec{oldRec[k]=v};oldRec["revision"]=priorRevision;oldRec["launcher_sha256"]=priorSHA
 previous,e:=json.Marshal(oldRec);if e!=nil{return "",e}
 if _,x:=os.Lstat(rp);x==nil{
  if !chimeRegular(rp){return "",errors.New("IA_GAME_MAKER_RECIBO_AJENO")}
  got:=chimeFileHash(rp);if (installed&&got!=chimeSHA(expected))||(upgrade&&got!=chimeSHA(previous))||(!installed&&!upgrade){return "",errors.New("IA_GAME_MAKER_RECIBO_AJENO")}
 }else if !os.IsNotExist(x)||installed||upgrade{return "",errors.New("IA_GAME_MAKER_RECIBO_INCOMPLETO")}
 side,e:=pgSide(root,true);if e!=nil{return "",e}
 self,e:=os.Executable();if e!=nil{return "",e};pkg,e:=readPackage(self);if e!=nil{return "",e};defer pkg.Close()
 if e=chimeInstallEngine(side,pkg);e!=nil{return "",e}
 if !installed{
  if e=kiriClosed(game);e!=nil{return "",errors.New("IA_GAME_MAKER_JUEGO_ABIERTO")}
  if upgrade{
   old,e:=os.ReadFile(pp);if e!=nil||chimeSHA(old)!=priorSHA||chimeFileHash(rp)!=chimeSHA(previous){return "",errors.New("IA_GAME_MAKER_ANTERIOR_HASH")}
   backup:=filepath.Join(side,"GameMaker-"+priorSHA[:16]+".bak")
   if _,x:=os.Lstat(backup);x==nil{if !chimeRegular(backup)||chimeFileHash(backup)!=priorSHA{return "",errors.New("IA_GAME_MAKER_RESPALDO_AJENO")}}else if os.IsNotExist(x){if e=cnEscribe(backup,old);e!=nil{return "",e}}else{return "",x}
   if e=chimeAtomic(pp,gamemakerLauncherBytes);e!=nil{return "",e}
   if e=chimeAtomic(rp,expected);e!=nil{_ = chimeAtomic(pp,old);return "",e}
  }else{
   if e=cnEscribe(pp,gamemakerLauncherBytes);e!=nil{return "",e}
   if e=cnEscribe(rp,expected);e!=nil{if chimeFileHash(pp)==rec["launcher_sha256"]{os.Remove(pp)};return "",e}
  }
 }
 // Prefetch is an independent, single-instance process. Never wait for OPUS
 // in the server UI or in the game. Closing the server leaves preparation on.
 cmd:=exec.Command(pp,"--prepare");cmd.Dir=root;cmd.SysProcAttr=&syscall.SysProcAttr{HideWindow:true,CreationFlags:0x08000000}
 if cmd.Start()==nil{_ = cmd.Process.Release()}
 return pp,nil
}
func pgReport(game string)string{
 r,e:=pgProbe(game);if e!=nil{return "\r\n[IA_GAME_MAKER] "+iaSafeInstallCode(e.Error())}
 s:="\r\n[IA_GAME_MAKER] "+pgSummary(r)
 side,e:=pgSide(filepath.Dir(game),false);if e!=nil{return s}
 for _,name:=range []string{"diagnostico-prep.json","diagnostico.json"}{
  b,e:=godotRead(filepath.Join(side,name),65536);if e==nil{var r map[string]any;if json.Unmarshal(b,&r)==nil&&r["revision"]==pgRevision{s+="\r\n[IA_GAME_MAKER] "+string(b)}}
 };return s
}
func pgStart(ui *iaUI){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 q:="Cierra el juego. Se instalará Game Maker IA.exe, OPUS local y un puente de texto nativo para Pixel Game Maker MV x86. Los originales no se modifican. La preparación se realiza en segundo plano. F10 muestra conexión y reemplazos. Shift abre el original sin puente. Si falta traducción, se conserva el texto original. V0.3 conserva letras aunque la fuente no admita tildes y ajusta saltos al ancho del cuadro; conserva memoria anterior. No edita imágenes. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(q))),uintptr(unsafe.Pointer(iaUTF16("Servidor · GAME MAKER"))),0x24|0x100);if yes!=6{return}
 game:=ui.nexasFile;ui.busy=true;ui.nexasOutput="";iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Verificando perfil y OPUS local...")
 go func(){
  result,out:="IA_GAME_MAKER_INSTALACION_FALLO",""
  defer func(){if recover()!=nil{result="IA_GAME_MAKER_INSTALACION_FALLO";out=""};ui.mu.Lock();ui.nexasResult=result;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)}()
  var e error;out,e=pgInstall(game);if e==nil{result="IA_GAME_MAKER_ENTRADA_LISTA"}else{result=iaSafeInstallCode(e.Error())}
 }()
}
