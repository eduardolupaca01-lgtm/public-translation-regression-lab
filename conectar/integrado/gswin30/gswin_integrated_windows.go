//go:build windows

package main
import (
 "bytes"
 "crypto/sha256"
 "io"
 "encoding/hex"
 _ "embed"
 "debug/pe"
 "encoding/json"
 "errors"
 "fmt"
 "os"
 "path/filepath"
 "runtime"
 "strings"
 "syscall"
 "unsafe"
)
//go:embed gswin30.bin
var gswinLauncherBytes []byte
const gswinRevision="gswin-native-v01"
const gswinReceipt=".ia-gswin-install-v1"
const gswinEXE="d8a2ea1fdbede6d60a774deb94cbf12debde522f76fbe6404d619215e3115374"
const gswinData="37702ea7a1e615df01bae1af4184dcde6dfd129701493bed6e89488fe4292ab6"
const gswinEntry="GsWin IA.exe"
const gswinDataRel="System.dat"
type gswinInfo struct{Format string;Bytes int64}
func gswinSummary(p gswinInfo)string{return fmt.Sprintf("GSWIN V0.1 · x86 · %s · System.dat %d bytes · perfil exacto · texto nativo, OPUS local, F10",p.Format,p.Bytes)}
func gswinHash(path string,size int64)(string,error){
 f,e:=os.Open(path);if e!=nil{return "",e};defer f.Close()
 h:=sha256.New();n,e:=io.Copy(h,io.LimitReader(f,size+1));if e!=nil||n!=size{return "",errors.New("IA_GSWIN_TAMANO_CAMBIADO")}
 return hex.EncodeToString(h.Sum(nil)),nil
}
func gswinProbe(game string)(gswinInfo,error){
 p,e:=gswinProbeExpected(game,gswinEXE,gswinData,1372672,332658);if e!=nil{return p,e}
 root:=filepath.Dir(game)
 for _,a:=range []struct{name,pin string;size int64}{{"nozokibeya1.dat","a0cbffb2a1a599d56a2c7224838021acd6dbbbffacf8aeba32082121d4c7589d",12976774},{"nozokibeya2.dat","46566ad7c6400fa1ce69c28692876e1226a3633eeda764efdae0384caa07dd43",9579215}}{
  f:=filepath.Join(root,a.name);if !chimeRegular(f){return gswinInfo{},errors.New("IA_GSWIN_GLYPH_FALTA")}
  if h,e:=gswinHash(f,a.size);e!=nil||h!=a.pin{return gswinInfo{},errors.New("IA_GSWIN_GLYPH_NO_VERIFICADA")}
 }
 return p,nil
}
// Separate path verification from pinned version checks for neutral regression fixtures.
func gswinProbeExpected(game,exePin,dataPin string,exeSize,dataSize int64)(gswinInfo,error){
 var out gswinInfo
 game,e:=filepath.Abs(game);if e!=nil{return out,errors.New("IA_GSWIN_RUTA_EXE")};root:=filepath.Dir(game)
 if !kiriSafeDir(root){return out,errors.New("IA_GSWIN_CARPETA_INVALIDA")}
 if !chimeRegular(game)||!strings.EqualFold(filepath.Ext(game),".exe")||strings.HasSuffix(strings.ToLower(filepath.Base(game))," ia.exe"){return out,errors.New("IA_GSWIN_EXE_INVALIDO")}
 f,e:=pe.Open(game);if e!=nil{return out,errors.New("IA_GSWIN_EXE_PE")};machine:=f.Machine;f.Close()
 if machine!=pe.IMAGE_FILE_MACHINE_I386{return out,errors.New("IA_GSWIN_ARQUITECTURA_NO_X86")}
 if gs,ge:=os.Stat(game);ge!=nil||gs.Size()!=exeSize{return out,errors.New("IA_GSWIN_EXE_VERSION_NO_VERIFICADA")}
 if h,e:=gswinHash(game,exeSize);e!=nil||h!=exePin{return out,errors.New("IA_GSWIN_EXE_HASH_NO_VERIFICADO")}
 data:=filepath.Join(root,filepath.FromSlash(gswinDataRel))
 if !chimeRegular(data){return out,errors.New("IA_GSWIN_SYSTEM_DAT_FALTA_O_INVALIDO")}
 st,e:=os.Stat(data);if e!=nil||st.Size()!=dataSize{return out,errors.New("IA_GSWIN_DATA_TAMANO_NO_VERIFICADO")}
 if h,e:=gswinHash(data,dataSize);e!=nil||h!=dataPin{return out,errors.New("IA_GSWIN_DATA_HASH_NO_VERIFICADO")}
 return gswinInfo{Format:"SCW5-X86",Bytes:st.Size()},nil
}
func gswinSide(game string,create bool)(string,error){
 p:=filepath.Dir(game);for _,n:=range []string{"IA Traductora",".local","GSWIN"}{p=filepath.Join(p,n);if create{if e:=os.Mkdir(p,0700);e!=nil&&!os.IsExist(e){return "",e}};if !kiriSafeDir(p){return "",errors.New("IA_GSWIN_RUTA")}}
 return p,nil
}
func gswinInstall(game string)(string,error){
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 game,e:=filepath.Abs(game);if e!=nil{return "",e};root:=filepath.Dir(game)
 mn,_:=syscall.UTF16PtrFromString("Local\\IAGsWinInstall-"+chimeSHA([]byte(strings.ToLower(root))))
 h,_,err:=probeKernel32.NewProc("CreateMutexW").Call(0,1,uintptr(unsafe.Pointer(mn)));if h==0{return "",err};defer probeKernel32.NewProc("CloseHandle").Call(h)
 if err==syscall.Errno(183){return "",errors.New("IA_GSWIN_INSTALACION_ACTIVA")};defer probeKernel32.NewProc("ReleaseMutex").Call(h)
 if _,e=gswinProbe(game);e!=nil{return "",e};if e=kiriClosed(game);e!=nil{return "",errors.New("IA_GSWIN_JUEGO_ABIERTO")}
 w:=gswinLauncherBytes;if len(w)<1024||!bytes.HasPrefix(w,[]byte("MZ")){return "",errors.New("IA_GSWIN_BUILD")}
 entry:=filepath.Join(root,gswinEntry);mark:=filepath.Join(root,gswinReceipt)
 pins,e:=chimePayloadPins();if e!=nil{return "",e}
 rec:=map[string]any{"schema":"ia-gswin-native-v1","revision":gswinRevision,"motor":30,"game":filepath.Base(game),"launcher_sha256":chimeSHA(w),"game_sha256":gswinEXE,"data_sha256":gswinData,"data_rel":gswinDataRel,"opus":pins}
 raw,e:=json.Marshal(rec);if e!=nil{return "",e};installed:=false
 if _,e=os.Lstat(entry);e==nil{if !chimeRegular(entry)||!chimeRegular(mark)||chimeFileHash(entry)!=chimeSHA(w)||chimeFileHash(mark)!=chimeSHA(raw){return "",errors.New("IA_GSWIN_ENTRADA_AJENA")};installed=true}else if !os.IsNotExist(e){return "",e}else if _,e=os.Lstat(mark);!os.IsNotExist(e){return "",errors.New("IA_GSWIN_RECIBO_AJENO")}
 side,e:=gswinSide(game,true);if e!=nil{return "",e};self,e:=os.Executable();if e!=nil{return "",e};pkg,e:=readPackage(self);if e!=nil{return "",e};defer pkg.Close()
 if e=chimeInstallEngine(side,pkg);e!=nil{return "",e}
 if !installed{if e=kiriClosed(game);e!=nil{return "",errors.New("IA_GSWIN_JUEGO_ABIERTO")};if e=cnEscribe(entry,w);e!=nil{return "",e};if e=cnEscribe(mark,raw);e!=nil{if chimeFileHash(entry)==chimeSHA(w){_ = os.Remove(entry)};return "",e}}
 return entry,nil
}
func gswinReport(game string)string{
 p,e:=gswinProbe(game);if e!=nil{return "\r\n[IA_GSWIN] "+iaSafeInstallCode(e.Error())};s:="\r\n[IA_GSWIN] "+gswinSummary(p)
 side,e:=gswinSide(game,false);if e!=nil{return s};b,e:=godotRead(filepath.Join(side,"status.json"),65536);if e==nil{var r map[string]any;if json.Unmarshal(b,&r)==nil&&r["revision"]==gswinRevision{s+=fmt.Sprintf("\r\n[IA_GSWIN_STATUS] %s",b)}};return s
}

func gswinStart(ui *iaUI){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 q:="Cierra el juego. Se instalará GsWin IA.exe con OPUS local, traducción en el texto nativo SCW5 y menús Win32 y F10. El EXE original, System.dat, imágenes y partidas se conservan. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(q))),uintptr(unsafe.Pointer(iaUTF16("Servidor · GSWIN"))),0x24|0x100);if yes!=6{return}
 game:=ui.nexasFile;ui.busy=true;iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Verificando perfil GSWIN x86 y OPUS local...")
 go func(){
 result,out:="IA_GSWIN_FALLO",""
 defer func(){if recover()!=nil{result="IA_GSWIN_FALLO";out=""};ui.mu.Lock();ui.nexasResult=result;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)}()
 var e error;out,e=gswinInstall(game);if e==nil{result="IA_GSWIN_ENTRADA_LISTA"}else{result=iaSafeInstallCode(e.Error())}
 }()
}
