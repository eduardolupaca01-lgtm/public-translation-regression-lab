//go:build windows

package main

import (
 "bytes"
 _ "embed"
 "encoding/json"
 "debug/pe"
 "encoding/binary"
 "io"
 "path"
 "strconv"
 "fmt"
 "os"
 "path/filepath"
 "regexp"
 "strings"
 "unsafe"
)

//go:embed javascript_native.bin
var jsNativeWorker []byte
const jsNativeRevision="electron-family-v2.1"
const jsNativeEntry="JavaScript IA.exe"
const jsNativeReceipt=".ia-javascript-install-v2"
type jsTypedPlan struct{scene string; scenes, dialogs int; kind string}
var jsTypedScene=regexp.MustCompile(`^v[0-9_]+\.json$`)
func jsTypedProbe(game string)(jsTypedPlan,error){
 var out jsTypedPlan
 fail:=fmt.Errorf("IA_JAVASCRIPT_ELECTRON_NO_VERIFICADO")
 if strings.HasSuffix(strings.ToLower(filepath.Base(game))," ia.exe"){return out,fail}
 // Electron packaged resources use their own validated PE and ASAR route.
 // Keep the old loose Electron probe unchanged.
 if jsPixiCandidate(game){return jsPixiProbe(game)}
 if tyranoNativePE(game)!=nil{return out,fail}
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
  out=jsTypedPlan{n,len(scenes),count,"loose-typed"}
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
 scenePath:=filepath.Join(root,"resources","app",filepath.FromSlash(p.scene));if p.kind=="electron-pixi-asar"{scenePath=filepath.Join(root,"resources","app.asar")}
 rec:=map[string]any{"schema":"ia-javascript-native-v1","revision":jsNativeRevision,"motor":20,"game":filepath.Base(game),"scene":p.scene,"kind":p.kind,"launcher_sha256":chimeSHA(jsNativeWorker),"game_sha256":nativeFamilyHash(game),"scene_sha256":nativeFamilyHash(scenePath),"opus":pins}
 if rec["game_sha256"]==""{return "",fmt.Errorf("IA_JAVASCRIPT_EXE_HASH")}
 if rec["scene_sha256"]==""{return "",fmt.Errorf("IA_JAVASCRIPT_CATALOGO_HASH")}
 expected,e:=json.Marshal(rec);if e!=nil{return "",e}
 installed:=false;upgrade:=false
 var oldLauncher,oldReceipt []byte
 if _,e=os.Lstat(entry);e==nil{
  if !chimeRegular(entry)||!chimeRegular(marker){return "",fmt.Errorf("IA_JAVASCRIPT_INSTALACION_ANTERIOR_CONSERVADA")}
  prior:=chimeFileHash(entry)
  if prior==rec["launcher_sha256"]&&chimeFileHash(marker)==chimeSHA(expected){installed=true
  }else if prior==jsFamilyV2SHA{
   rec["revision"]="electron-family-v2";rec["launcher_sha256"]=prior
   oldExpected,err:=json.Marshal(rec);rec["revision"]=jsNativeRevision;rec["launcher_sha256"]=chimeSHA(jsNativeWorker)
   if err!=nil||chimeFileHash(marker)!=chimeSHA(oldExpected){return "",fmt.Errorf("IA_JAVASCRIPT_RECIBO_ANTERIOR_AJENO")}
   oldLauncher,e=os.ReadFile(entry);if e!=nil||chimeSHA(oldLauncher)!=prior{return "",fmt.Errorf("IA_JAVASCRIPT_HASH_ANTERIOR")}
   oldReceipt,e=os.ReadFile(marker);if e!=nil||chimeSHA(oldReceipt)!=chimeSHA(oldExpected){return "",fmt.Errorf("IA_JAVASCRIPT_HASH_ANTERIOR")}
   upgrade=true
  }else{return "",fmt.Errorf("IA_JAVASCRIPT_INSTALACION_ANTERIOR_CONSERVADA")}
 }else if !os.IsNotExist(e){return "",e}else if _,err:=os.Lstat(marker);!os.IsNotExist(err){return "",fmt.Errorf("IA_JAVASCRIPT_RECIBO_EXISTENTE")}
 side,e:=jsTypedSide(game,true);if e!=nil{return "",e}
 self,e:=os.Executable();if e!=nil{return "",e};pkg,e:=readPackage(self);if e!=nil{return "",e};defer pkg.Close()
 if e=chimeInstallEngine(side,pkg);e!=nil{return "",e}
 if !installed {
  if e=kiriClosed(game);e!=nil{return "",fmt.Errorf("IA_JAVASCRIPT_JUEGO_ABIERTO")}
  if upgrade{
   backup:=filepath.Join(side,"JavaScript-"+jsFamilyV2SHA[:16]+".bak")
   if _,x:=os.Lstat(backup);os.IsNotExist(x){if e=cnEscribe(backup,oldLauncher);e!=nil{return "",e}}else if x!=nil||!chimeRegular(backup)||chimeFileHash(backup)!=jsFamilyV2SHA{return "",fmt.Errorf("IA_JAVASCRIPT_RESPALDO_AJENO")}
   if chimeFileHash(entry)!=jsFamilyV2SHA||chimeFileHash(marker)!=chimeSHA(oldReceipt){return "",fmt.Errorf("IA_JAVASCRIPT_CAMBIO_DURANTE_ACTUALIZACION")}
   if e=chimeAtomic(entry,jsNativeWorker);e!=nil{return "",e}
   if e=chimeAtomic(marker,expected);e!=nil{_ = chimeAtomic(entry,oldLauncher);return "",e}
  }else{
   if e=cnEscribe(entry,jsNativeWorker);e!=nil{return "",e}
   if e=cnEscribe(marker,expected);e!=nil{if chimeFileHash(entry)==rec["launcher_sha256"]{_ = os.Remove(entry)};return "",e}
  }
 }
 return entry,nil
}
func jsTypedSummary(p jsTypedPlan)string{if p.kind=="electron-pixi-asar"{return fmt.Sprintf("Electron/PixiJS · ASAR verificado · %d scripts locales · texto nativo canvas · EXE original sin copia",p.scenes)};return fmt.Sprintf("Electron nativo · JSON de escenas verificado · %d escenas · %d diálogos · EXE original · sin WebView2 ni copia",p.scenes,p.dialogs)}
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


type jsAsarEntry struct{Files map[string]jsAsarEntry `json:"files"`; Offset string `json:"offset"`; Size int64 `json:"size"`; Unpacked bool `json:"unpacked"`; Link string `json:"link"`}
type jsAsarFile struct{off,size int64}
func jsPixiCandidate(game string)bool{
 return nativeFamilyRegular(filepath.Join(filepath.Dir(game),"resources","app.asar"))
}
func jsPixiProbe(game string)(jsTypedPlan,error){
 var out jsTypedPlan;root:=filepath.Join(filepath.Dir(game),"resources");archive:=filepath.Join(root,"app.asar")
 if !kiriSafeDir(filepath.Dir(game))||!kiriSafeDir(root)||!nativeFamilyRegular(game)||!strings.EqualFold(filepath.Ext(game),".exe")||!nativeFamilyRegular(archive)||!nativeFamilyRegular(filepath.Join(filepath.Dir(game),"resources.pak"))||!nativeFamilyRegular(filepath.Join(filepath.Dir(game),"icudtl.dat")){return out,fmt.Errorf("IA_JAVASCRIPT_ASAR_RECURSOS")}
 pef,e:=pe.Open(game);if e!=nil{return out,fmt.Errorf("IA_JAVASCRIPT_ASAR_EXE")};machine:=pef.Machine;pef.Close()
 if machine!=pe.IMAGE_FILE_MACHINE_AMD64&&machine!=pe.IMAGE_FILE_MACHINE_I386{return out,fmt.Errorf("IA_JAVASCRIPT_ASAR_EXE")}
 f,e:=os.Open(archive);if e!=nil{return out,fmt.Errorf("IA_JAVASCRIPT_ASAR_FORMATO")};defer f.Close();st,e:=f.Stat();if e!=nil{return out,fmt.Errorf("IA_JAVASCRIPT_ASAR_FORMATO")}
 var h [16]byte;if _,e=io.ReadFull(f,h[:]);e!=nil{return out,fmt.Errorf("IA_JAVASCRIPT_ASAR_FORMATO")}
 u:=binary.LittleEndian.Uint32;outer,header,inner,n:=u(h[:4]),int64(u(h[4:8])),int64(u(h[8:12])),int64(u(h[12:16]))
 if outer!=4||header!=inner+4||header<8||header>16<<20||n<2||n>header-8||8+header>st.Size(){return out,fmt.Errorf("IA_JAVASCRIPT_ASAR_FORMATO")}
 buf:=make([]byte,int(n));if _,e=io.ReadFull(f,buf);e!=nil{return out,fmt.Errorf("IA_JAVASCRIPT_ASAR_FORMATO")};var tree jsAsarEntry;if json.Unmarshal(buf,&tree)!=nil{return out,fmt.Errorf("IA_JAVASCRIPT_ASAR_FORMATO")}
 base:=8+header;files:=map[string]jsAsarFile{};valid:=true;visited:=0
 var walk func(string,map[string]jsAsarEntry,int)
 walk=func(prefix string,rows map[string]jsAsarEntry,d int){if d>32{valid=false;return};for k,v:=range rows{visited++;if visited>50000||k==""||k=="."||k==".."||strings.ContainsAny(k,"/\\:\x00"){valid=false;return};name:=prefix+k;if v.Files!=nil{walk(name+"/",v.Files,d+1);continue};if v.Unpacked||v.Link!=""{continue};o,e:=strconv.ParseInt(v.Offset,10,64);if e!=nil||o<0||v.Size<0||o>st.Size()-base||v.Size>st.Size()-base-o{valid=false;return};files[name]=jsAsarFile{base+o,v.Size}}}
 walk("",tree.Files,0);if !valid||len(files)==0{return out,fmt.Errorf("IA_JAVASCRIPT_ASAR_FORMATO")}
 read:=func(n string,limit int64)[]byte{v,ok:=files[n];if !ok||v.size<=0||v.size>limit{return nil};b:=make([]byte,int(v.size));if _,e=f.ReadAt(b,v.off);e!=nil{return nil};return b}
 var pkg struct{Main string `json:"main"`};if json.Unmarshal(read("package.json",1<<20),&pkg)!=nil{return out,fmt.Errorf("IA_JAVASCRIPT_ASAR_FORMATO")}
 entry:=path.Clean(pkg.Main);if entry=="."||strings.HasPrefix(entry,"../")||strings.HasPrefix(entry,"/")||strings.ContainsAny(entry,"\\:"){return out,fmt.Errorf("IA_JAVASCRIPT_ASAR_FORMATO")}
 main:=read(entry,2<<20);if !bytes.Contains(main,[]byte("BrowserWindow"))||!bytes.Contains(main,[]byte("electron")){return out,fmt.Errorf("IA_JAVASCRIPT_ASAR_FORMATO")}
 // Require a renderer HTML served by the Electron entry and a local Pixi script.
 scriptRe:=regexp.MustCompile(`(?i)<script[^>]+src\s*=\s*["']([^"']+)["']`)
 pages:=0;scriptCount:=0
 for name:=range files{if strings.HasSuffix(strings.ToLower(name),".js"){scriptCount++};if !strings.HasSuffix(strings.ToLower(name),".html"){continue};if path.Dir(name)!=path.Dir(entry)&&path.Dir(entry)!="."{continue};if !bytes.Contains(main,[]byte(path.Base(name))){continue};html:=read(name,2<<20)
  for _,m:=range scriptRe.FindAllSubmatch(html,-1){src:=string(m[1]);if strings.ContainsAny(src,"?&#:\\")||strings.HasPrefix(src,"/"){continue};n:=path.Clean(path.Join(path.Dir(name),src));if strings.HasPrefix(n,"../"){continue};lib:=read(n,8<<20);if bytes.Contains(bytes.ToLower(lib),[]byte("pixijs"))&&(bytes.Contains(lib,[]byte("PIXI.Text"))||bytes.Contains(lib,[]byte("BitmapText"))){pages++;break}}
 }
 if pages==0{return out,fmt.Errorf("IA_JAVASCRIPT_ASAR_PIXI_NO_VERIFICADO")}
 return jsTypedPlan{"app.asar",scriptCount,0,"electron-pixi-asar"},nil
}
