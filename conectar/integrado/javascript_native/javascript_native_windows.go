//go:build windows

package main

import (
 "bytes"
 _ "embed"
 "encoding/json"
 "fmt"
 "os"
 "path/filepath"
 "regexp"
 "strings"
 "unsafe"
)

//go:embed javascript_native.bin
var jsNativeWorker []byte
const jsNativeRevision="electron-typed-v1"
const jsNativeEntry="JavaScript IA.exe"
const jsNativeReceipt=".ia-javascript-install-v2"
type jsTypedPlan struct{scene string; scenes, dialogs int}
var jsTypedScene=regexp.MustCompile(`^v[0-9_]+\.json$`)
func jsTypedProbe(game string)(jsTypedPlan,error){
 var out jsTypedPlan
 fail:=fmt.Errorf("IA_JAVASCRIPT_ELECTRON_NO_VERIFICADO")
 if strings.HasSuffix(strings.ToLower(filepath.Base(game))," ia.exe")||tyranoNativePE(game)!=nil{return out,fail}
 root:=filepath.Join(filepath.Dir(game),"resources","app")
 for _,p:=range []string{filepath.Dir(root),root,filepath.Join(root,"static"),filepath.Join(root,"static","json")}{if !kiriSafeDir(p){return out,fail}}
 read:=func(n string,max int64)([]byte,error){p:=filepath.Join(root,filepath.FromSlash(n));if !chimeRegular(p){return nil,fail};s,e:=os.Stat(p);if e!=nil||s.Size()<1||s.Size()>max{return nil,fail};return os.ReadFile(p)}
 manifest,e:=read("package.json",1<<20);if e!=nil{return out,fail}
 var m struct{Main string `json:"main"`;Name string `json:"name"`}
 if json.Unmarshal(manifest,&m)!=nil||m.Main!="main.js"||m.Name==""{return out,fail}
 main,e:=read("main.js",1<<20);if e!=nil||!bytes.Contains(main,[]byte("BrowserWindow"))||!bytes.Contains(main,[]byte("electron"))||!bytes.Contains(main,[]byte("wrka.html")){return out,fail}
 html,e:=read("wrka.html",2<<20);if e!=nil||!bytes.Contains(html,[]byte(`class="dialog"`))||!bytes.Contains(html,[]byte(`class="choices"`)){return out,fail}
 for _,n:=range []string{"onlineoffline.html","index.html","preload.js"}{if _,e=read(n,2<<20);e!=nil{return out,fail}}
 files,e:=os.ReadDir(filepath.Join(root,"static","json"));if e!=nil||len(files)>1000{return out,fail}
 for _,f:=range files{
  if f.IsDir()||!jsTypedScene.MatchString(f.Name()){continue}
  n:="static/json/"+f.Name()
  raw,e:=read(n,16<<20);if e!=nil{continue}
  var scenes map[string]struct{Dialog []struct{ID *int `json:"id"`;Text *string `json:"text"`} `json:"dialog"`}
  if json.Unmarshal(raw,&scenes)!=nil||len(scenes)==0||len(scenes)>20000{continue}
  count:=0;valid:=true
  for _,s:=range scenes{if s.Dialog==nil{valid=false;break};for _,d:=range s.Dialog{if d.ID==nil||d.Text==nil{valid=false;break};count++}}
  if !valid||count==0||count>100000{continue}
  if out.scene!=""{return jsTypedPlan{},fmt.Errorf("IA_JAVASCRIPT_CATALOGOS_AMBIGUOS")}
  out=jsTypedPlan{n,len(scenes),count}
 }
 if out.scene==""{return out,fail}
 return out,nil
}
func jsTypedSide(game string,create bool)(string,error){
 p:=filepath.Dir(game)
 for _,n:=range []string{"IA Traductora",".local","JAVASCRIPT-NATIVE"}{p=filepath.Join(p,n);if create{if e:=os.Mkdir(p,0700);e!=nil&&!os.IsExist(e){return "",e}};if !kiriSafeDir(p){return "",fmt.Errorf("IA_JAVASCRIPT_DESTINO_INVALIDO")}}
 return p,nil
}
func jsTypedInstall(game string)(string,error){
 p,e:=jsTypedProbe(game);if e!=nil{return "",e}
 if e=kiriClosed(game);e!=nil{return "",fmt.Errorf("IA_JAVASCRIPT_JUEGO_ABIERTO")}
 if len(jsNativeWorker)<1024||!bytes.HasPrefix(jsNativeWorker,[]byte("MZ")){return "",fmt.Errorf("IA_JAVASCRIPT_WORKER_FALTA")}
 root:=filepath.Dir(game);entry:=filepath.Join(root,jsNativeEntry);marker:=filepath.Join(root,jsNativeReceipt)
 pins,e:=chimePayloadPins();if e!=nil{return "",e}
 rec:=map[string]any{"schema":"ia-javascript-native-v1","revision":jsNativeRevision,"motor":20,"game":filepath.Base(game),"scene":p.scene,"launcher_sha256":chimeSHA(jsNativeWorker),"game_sha256":chimeFileHash(game),"scene_sha256":chimeFileHash(filepath.Join(root,"resources","app",filepath.FromSlash(p.scene))),"opus":pins}
 if rec["game_sha256"]==""||rec["scene_sha256"]==""{return "",fmt.Errorf("IA_JAVASCRIPT_HASH")}
 expected,e:=json.Marshal(rec);if e!=nil{return "",e}
 installed:=false
 if _,e=os.Lstat(entry);e==nil{
  if !chimeRegular(entry)||!chimeRegular(marker)||chimeFileHash(entry)!=rec["launcher_sha256"]||chimeFileHash(marker)!=chimeSHA(expected){return "",fmt.Errorf("IA_JAVASCRIPT_INSTALACION_ANTERIOR_CONSERVADA")}
  installed=true
 }else if !os.IsNotExist(e){return "",e}else if _,err:=os.Lstat(marker);!os.IsNotExist(err){return "",fmt.Errorf("IA_JAVASCRIPT_RECIBO_EXISTENTE")}
 side,e:=jsTypedSide(game,true);if e!=nil{return "",e}
 self,e:=os.Executable();if e!=nil{return "",e};pkg,e:=readPackage(self);if e!=nil{return "",e};defer pkg.Close()
 if e=chimeInstallEngine(side,pkg);e!=nil{return "",e}
 if !installed {
  if e=kiriClosed(game);e!=nil{return "",fmt.Errorf("IA_JAVASCRIPT_JUEGO_ABIERTO")}
  if e=cnEscribe(entry,jsNativeWorker);e!=nil{return "",e}
  if e=cnEscribe(marker,expected);e!=nil{if chimeFileHash(entry)==rec["launcher_sha256"]{_ = os.Remove(entry)};return "",e}
 }
 return entry,nil
}
func jsTypedSummary(p jsTypedPlan)string{return fmt.Sprintf("Electron nativo · JSON de escenas verificado · %d escenas · %d diálogos · EXE original · sin WebView2 ni copia",p.scenes,p.dialogs)}
func jsTypedReport(game string)string{
 p,e:=jsTypedProbe(game);if e!=nil{return "\r\n[IA_JAVASCRIPT] "+iaSafeInstallCode(e.Error())}
 s:="\r\n[IA_JAVASCRIPT] "+jsTypedSummary(p)
 side,e:=jsTypedSide(game,false);if e!=nil{return s}
 if b,e:=godotRead(filepath.Join(side,"status.json"),65536);e==nil&&json.Valid(b){s+="\r\n[IA_JAVASCRIPT_NATIVE] "+string(b)}
 return s
}
func jsTypedStart(ui *iaUI){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 q:="Cierra el juego. Se instalará JavaScript IA.exe, OPUS local y el perfil Electron nativo. Abre el ejecutable original y traduce los textos de su interfaz; conserva partidas, animaciones y archivos del juego. No crea copia ni usa WebView2. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(q))),uintptr(unsafe.Pointer(iaUTF16("Servidor · JAVASCRIPT"))),0x24|0x100);if yes!=6{return}
 game:=ui.nexasFile;ui.busy=true;iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Verificando Electron y OPUS local...")
 go func(){
  result,out:="IA_JAVASCRIPT_FALLO",""
  defer func(){if recover()!=nil{result="IA_JAVASCRIPT_FALLO";out=""};ui.mu.Lock();ui.nexasResult=result;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)}()
  var e error;out,e=jsTypedInstall(game);if e==nil{result="IA_NATIVA_INSTALADA"}else{result=iaSafeInstallCode(e.Error())}
 }()
}
