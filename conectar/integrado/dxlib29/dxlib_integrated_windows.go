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
//go:embed dxlib29.bin
var dxlibLauncherBytes []byte
const dxlibRevision="dxlib-native-v02"
const dxlibReceipt=".ia-dxlib-install-v2"
const dxlibEXE="be283dd3f349b63f7e944bafa92898f9fc02b4fc58de229b41e282532fef8d4f"
const dxlibData="79a71cb9039c4577b02572771b761948bdd21dd69843a625cdab5e944adda3fe"
const dxlibEntry="DxLib IA.exe"
const dxlibDataRel="data/data.dxa"
type dxlibInfo struct{Format string;Bytes int64}
func dxlibSummary(p dxlibInfo)string{return fmt.Sprintf("DXLIB V0.2 · x86 · %s · data/data.dxa %d bytes · perfil exacto · texto nativo, OPUS local, F10",p.Format,p.Bytes)}
func dxlibHash(path string,size int64)(string,error){
 f,e:=os.Open(path);if e!=nil{return "",e};defer f.Close()
 h:=sha256.New();n,e:=io.Copy(h,io.LimitReader(f,size+1));if e!=nil||n!=size{return "",errors.New("IA_DXLIB_TAMANO_CAMBIADO")}
 return hex.EncodeToString(h.Sum(nil)),nil
}
func dxlibProbe(game string)(dxlibInfo,error){
 return dxlibProbeExpected(game,dxlibEXE,dxlibData,3974656,89269996)
}
// Separate path verification from pinned version checks for neutral regression fixtures.
func dxlibProbeExpected(game,exePin,dataPin string,exeSize,dataSize int64)(dxlibInfo,error){
 var out dxlibInfo
 game,e:=filepath.Abs(game);if e!=nil{return out,errors.New("IA_DXLIB_RUTA_EXE")};root:=filepath.Dir(game)
 if !kiriSafeDir(root){return out,errors.New("IA_DXLIB_CARPETA_INVALIDA")}
 if !chimeRegular(game)||!strings.EqualFold(filepath.Ext(game),".exe")||strings.HasSuffix(strings.ToLower(filepath.Base(game))," ia.exe"){return out,errors.New("IA_DXLIB_EXE_INVALIDO")}
 f,e:=pe.Open(game);if e!=nil{return out,errors.New("IA_DXLIB_EXE_PE")};machine:=f.Machine;f.Close()
 if machine!=pe.IMAGE_FILE_MACHINE_I386{return out,errors.New("IA_DXLIB_ARQUITECTURA_NO_X86")}
 if gs,ge:=os.Stat(game);ge!=nil||gs.Size()!=exeSize{return out,errors.New("IA_DXLIB_EXE_VERSION_NO_VERIFICADA")}
 if h,e:=dxlibHash(game,exeSize);e!=nil||h!=exePin{return out,errors.New("IA_DXLIB_EXE_HASH_NO_VERIFICADO")}
 // The real game archive is nested in data/data.dxa; a sibling data.dxa is not a substitute.
 dataDir:=filepath.Join(root,"data")
 if !kiriSafeDir(dataDir){return out,errors.New("IA_DXLIB_CARPETA_DATA_FALTA_O_INVALIDA")}
 data:=filepath.Join(root,filepath.FromSlash(dxlibDataRel))
 if !chimeRegular(data){return out,errors.New("IA_DXLIB_DATA_DXA_FALTA_O_INVALIDO")}
 st,e:=os.Stat(data);if e!=nil||st.Size()!=dataSize{return out,errors.New("IA_DXLIB_DATA_TAMANO_NO_VERIFICADO")}
 if h,e:=dxlibHash(data,dataSize);e!=nil||h!=dataPin{return out,errors.New("IA_DXLIB_DATA_HASH_NO_VERIFICADO")}
 return dxlibInfo{Format:"DXA-V4-X86",Bytes:st.Size()},nil
}
func dxlibSide(game string,create bool)(string,error){
 p:=filepath.Dir(game);for _,n:=range []string{"IA Traductora",".local","DXLIB"}{p=filepath.Join(p,n);if create{if e:=os.Mkdir(p,0700);e!=nil&&!os.IsExist(e){return "",e}};if !kiriSafeDir(p){return "",errors.New("IA_DXLIB_RUTA")}}
 return p,nil
}
func dxlibInstall(game string)(string,error){
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 game,e:=filepath.Abs(game);if e!=nil{return "",e};root:=filepath.Dir(game)
 mn,_:=syscall.UTF16PtrFromString("Local\\IADxLibInstall-"+chimeSHA([]byte(strings.ToLower(root))))
 h,_,err:=probeKernel32.NewProc("CreateMutexW").Call(0,1,uintptr(unsafe.Pointer(mn)));if h==0{return "",err};defer probeKernel32.NewProc("CloseHandle").Call(h)
 if err==syscall.Errno(183){return "",errors.New("IA_DXLIB_INSTALACION_ACTIVA")};defer probeKernel32.NewProc("ReleaseMutex").Call(h)
 if _,e=dxlibProbe(game);e!=nil{return "",e};if e=kiriClosed(game);e!=nil{return "",errors.New("IA_DXLIB_JUEGO_ABIERTO")}
 w:=dxlibLauncherBytes;if len(w)<1024||!bytes.HasPrefix(w,[]byte("MZ")){return "",errors.New("IA_DXLIB_BUILD")}
 entry:=filepath.Join(root,dxlibEntry);mark:=filepath.Join(root,dxlibReceipt)
 pins,e:=chimePayloadPins();if e!=nil{return "",e}
 rec:=map[string]any{"schema":"ia-dxlib-native-v2","revision":dxlibRevision,"motor":29,"game":filepath.Base(game),"launcher_sha256":chimeSHA(w),"game_sha256":dxlibEXE,"data_sha256":dxlibData,"data_rel":dxlibDataRel,"opus":pins}
 raw,e:=json.Marshal(rec);if e!=nil{return "",e};installed:=false
 if _,e=os.Lstat(entry);e==nil{if !chimeRegular(entry)||!chimeRegular(mark)||chimeFileHash(entry)!=chimeSHA(w)||chimeFileHash(mark)!=chimeSHA(raw){return "",errors.New("IA_DXLIB_ENTRADA_AJENA")};installed=true}else if !os.IsNotExist(e){return "",e}else if _,e=os.Lstat(mark);!os.IsNotExist(e){return "",errors.New("IA_DXLIB_RECIBO_AJENO")}
 side,e:=dxlibSide(game,true);if e!=nil{return "",e};self,e:=os.Executable();if e!=nil{return "",e};pkg,e:=readPackage(self);if e!=nil{return "",e};defer pkg.Close()
 if e=chimeInstallEngine(side,pkg);e!=nil{return "",e}
 if !installed{if e=kiriClosed(game);e!=nil{return "",errors.New("IA_DXLIB_JUEGO_ABIERTO")};if e=cnEscribe(entry,w);e!=nil{return "",e};if e=cnEscribe(mark,raw);e!=nil{if chimeFileHash(entry)==chimeSHA(w){_ = os.Remove(entry)};return "",e}}
 return entry,nil
}
func dxlibReport(game string)string{
 p,e:=dxlibProbe(game);if e!=nil{return "\r\n[IA_DXLIB] "+iaSafeInstallCode(e.Error())};s:="\r\n[IA_DXLIB] "+dxlibSummary(p)
 side,e:=dxlibSide(game,false);if e!=nil{return s};b,e:=godotRead(filepath.Join(side,"status.json"),65536);if e==nil{var r map[string]any;if json.Unmarshal(b,&r)==nil&&r["revision"]==dxlibRevision{s+=fmt.Sprintf("\r\n[IA_DXLIB_STATUS] %s",b)}};return s
}

func dxlibStart(ui *iaUI){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 q:="Cierra el juego. Se instalará DxLib IA.exe con OPUS local, traducción en el propio renderizado y F10. El EXE original, data.dxa, imágenes y partidas se conservan. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(q))),uintptr(unsafe.Pointer(iaUTF16("Servidor · DXLIB"))),0x24|0x100);if yes!=6{return}
 game:=ui.nexasFile;ui.busy=true;iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Verificando perfil DXLIB x86 y OPUS local...")
 go func(){
 result,out:="IA_DXLIB_FALLO",""
 defer func(){if recover()!=nil{result="IA_DXLIB_FALLO";out=""};ui.mu.Lock();ui.nexasResult=result;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)}()
 var e error;out,e=dxlibInstall(game);if e==nil{result="IA_DXLIB_ENTRADA_LISTA"}else{result=iaSafeInstallCode(e.Error())}
 }()
}
