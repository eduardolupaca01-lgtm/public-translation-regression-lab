//go:build windows

package main
import (
 "bytes"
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
//go:embed gamemaker-studio25.bin
var gmStudioWorker []byte
const gmStudioRevision="gamemaker-studio-native-v2"
const gmStudioReceipt=".ia-gamemaker-studio-install-v2"
const gmStudioEXE="37151bae1a6be56d304a6faf4a3434141603705ecfe000806230b3af74593711"
const gmStudioData="638143e35ea58ed45843b5fdc03886297dbe105780d2ac2dfa35d2c582be220b"
func gmStudioCandidate(game string)bool{
 root:=filepath.Dir(game)
 // Pixel profiles always retain their old independent route.
 if chimeRegular(filepath.Join(root,"Resources","data","project.json")){return false}
 return chimeRegular(filepath.Join(root,"data.win"))
}
func gmStudioProbe(game string)(pgInfo,error){
 fail:=errors.New("IA_GM_STUDIO_PERFIL_NO_VERIFICADO")
 game,e:=filepath.Abs(game);if e!=nil{return pgInfo{},e};root:=filepath.Dir(game);data:=filepath.Join(root,"data.win")
 if !kiriSafeDir(root)||!chimeRegular(game)||!chimeRegular(data)||!strings.EqualFold(filepath.Ext(game),".exe")||strings.HasSuffix(strings.ToLower(filepath.Base(game))," ia.exe"){return pgInfo{},fail}
 f,e:=pe.Open(game);if e!=nil{return pgInfo{},fail};machine:=f.Machine;f.Close();if machine!=pe.IMAGE_FILE_MACHINE_AMD64{return pgInfo{},fail}
 st,e:=os.Stat(data);if e!=nil||st.Size()!=11749036{return pgInfo{},fail}
 if chimeFileHash(game)!=gmStudioEXE||chimeFileHash(data)!=gmStudioData{return pgInfo{},fail}
 return pgInfo{Format:"STUDIO-VM17",Bytes:st.Size()},nil
}
func gmStudioSide(game string,create bool)(string,error){
 p:=filepath.Dir(game);for _,n:=range []string{"IA Traductora",".local","GAMEMAKER-STUDIO"}{p=filepath.Join(p,n);if create{if e:=os.Mkdir(p,0700);e!=nil&&!os.IsExist(e){return "",e}};if !kiriSafeDir(p){return "",errors.New("IA_GM_STUDIO_RUTA")}}
 return p,nil
}
func gmStudioInstall(game string)(string,error){
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 game,e:=filepath.Abs(game);if e!=nil{return "",e};root:=filepath.Dir(game)
 mn,_:=syscall.UTF16PtrFromString("Local\\IAGMStudioInstall-"+chimeSHA([]byte(strings.ToLower(root))))
 h,_,err:=probeKernel32.NewProc("CreateMutexW").Call(0,1,uintptr(unsafe.Pointer(mn)));if h==0{return "",err};defer probeKernel32.NewProc("CloseHandle").Call(h)
 if err==syscall.Errno(183){return "",errors.New("IA_GM_STUDIO_INSTALACION_ACTIVA")};defer probeKernel32.NewProc("ReleaseMutex").Call(h)
 if _,e=gmStudioProbe(game);e!=nil{return "",e};if e=kiriClosed(game);e!=nil{return "",errors.New("IA_GAME_MAKER_JUEGO_ABIERTO")}
 w:=gmStudioWorker;if len(w)<1024||!bytes.HasPrefix(w,[]byte("MZ")){return "",errors.New("IA_GM_STUDIO_BUILD")}
 entry:=filepath.Join(root,pgEntry);mark:=filepath.Join(root,gmStudioReceipt)
 if _,e=os.Lstat(filepath.Join(root,pgReceipt));!os.IsNotExist(e){return "",errors.New("IA_GM_STUDIO_PIXEL_INSTALACION_CONSERVADA")}
 pins,e:=chimePayloadPins();if e!=nil{return "",e}
 rec:=map[string]any{"schema":"ia-gamemaker-studio-v2","revision":gmStudioRevision,"motor":25,"game":filepath.Base(game),"launcher_sha256":chimeSHA(w),"game_sha256":gmStudioEXE,"data_sha256":gmStudioData,"opus":pins}
 raw,e:=json.Marshal(rec);if e!=nil{return "",e};installed:=false
 if _,e=os.Lstat(entry);e==nil{if !chimeRegular(entry)||!chimeRegular(mark)||chimeFileHash(entry)!=chimeSHA(w)||chimeFileHash(mark)!=chimeSHA(raw){return "",errors.New("IA_GM_STUDIO_ENTRADA_AJENA")};installed=true}else if !os.IsNotExist(e){return "",e}else if _,e=os.Lstat(mark);!os.IsNotExist(e){return "",errors.New("IA_GM_STUDIO_RECIBO_AJENO")}
 side,e:=gmStudioSide(game,true);if e!=nil{return "",e};self,e:=os.Executable();if e!=nil{return "",e};pkg,e:=readPackage(self);if e!=nil{return "",e};defer pkg.Close()
 if e=chimeInstallEngine(side,pkg);e!=nil{return "",e}
 if !installed{if e=kiriClosed(game);e!=nil{return "",errors.New("IA_GAME_MAKER_JUEGO_ABIERTO")};if e=cnEscribe(entry,w);e!=nil{return "",e};if e=cnEscribe(mark,raw);e!=nil{if chimeFileHash(entry)==chimeSHA(w){_ = os.Remove(entry)};return "",e}}
 return entry,nil
}
func gmStudioReport(game string)string{
 p,e:=gmStudioProbe(game);if e!=nil{return "\r\n[IA_GM_STUDIO] "+iaSafeInstallCode(e.Error())};s:="\r\n[IA_GM_STUDIO] "+pgSummary(p)
 side,e:=gmStudioSide(game,false);if e!=nil{return s};b,e:=godotRead(filepath.Join(side,"status.json"),65536);if e==nil{var r map[string]any;if json.Unmarshal(b,&r)==nil&&r["revision"]==gmStudioRevision{s+=fmt.Sprintf("\r\n[IA_GM_STUDIO_STATUS] %s",b)}};return s
}
