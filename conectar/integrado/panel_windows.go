package main

import (
 "bytes"
 "crypto/sha256"
 _ "embed"
 "encoding/binary"
 "encoding/json"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "strings"
 "unsafe"
)

//go:embed inicio.bin
var inicioIA []byte
//go:embed lectura.bin
var lecturaIA []byte
type entradaIA struct { Juego, Huella, Perfil, Aux, Puente, Ajustes, Motor, Pack string }
var nombresIA=map[int]string{0:"RenPy",1:"RPG",3:"Godot",4:"Unity",17:"WOLF RPG",18:"RPG Bakin",19:"JavaScript"}
func cnHuella(p string)string{
 if !ordinary(p)||!vxaceCloneOrdinaryPath(p){return ""}
 f,e:=os.Open(p);if e!=nil{return ""};defer f.Close()
 h:=sha256.New();if _,e=io.Copy(h,f);e!=nil{return ""};return fmt.Sprintf("%x",h.Sum(nil))
}
func cnBytes(x entradaIA)[]byte{
 b,_:=json.Marshal(x);var w bytes.Buffer;w.Write(inicioIA);w.Write(b)
 binary.Write(&w,binary.LittleEndian,uint32(len(b)));w.WriteString("IAGAME02")
 return w.Bytes()
}
func cnEscribe(p string,data []byte)error{
 f,e:=os.OpenFile(p,os.O_WRONLY|os.O_CREATE|os.O_EXCL,0700);if e!=nil{return e}
 _,e=f.Write(data);if err:=f.Close();e==nil{e=err}
 if e!=nil||cnHuella(p)!=hash(data){os.Remove(p);return fmt.Errorf("IA_VERIFICAR_ESCRITURA")};return nil
}
func cnEntrada(game string,i int,legacy,retirar bool)string{
 name:=nombresIA[i];base:=filepath.Base(game);dir:=filepath.Dir(game)
 if name==""||!strings.EqualFold(filepath.Ext(game),".exe")||strings.HasSuffix(strings.ToLower(base),"ia.exe")||strings.EqualFold(base,"servidor.exe"){return "IA_ENTRADA_REQUIERE_EXE_ORIGINAL"}
 x:=entradaIA{Juego:base,Perfil:"original",Motor:name,Huella:cnHuella(game)}
 if x.Huella==""{return "IA_ENTRADA_ORIGINAL_NO_VERIFICADO"}
 dst:=filepath.Join(dir,name+" IA.exe")
 if retirar{
  st,e:=os.Lstat(dst);if e!=nil{return "IA_ENTRADA_AUSENTE"}
  if !st.Mode().IsRegular()||st.Size()>int64(len(inicioIA)+8204)||st.Size()<=int64(len(inicioIA)+12){return "IA_ENTRADA_EXISTENTE_CONSERVADA"}
  b,e:=os.ReadFile(dst);var v entradaIA
  if e!=nil||len(b)<=len(inicioIA)+12||json.Unmarshal(b[len(inicioIA):len(b)-12],&v)!=nil||v.Motor!=name||v.Juego!=x.Juego||v.Huella!=x.Huella||!bytes.Equal(b,cnBytes(v)){return "IA_ENTRADA_EXISTENTE_CONSERVADA"}
  if os.Remove(dst)!=nil{return "IA_ENTRADA_NO_RETIRADA"};return "IA_ENTRADA_RETIRADA"
 }
 if i==0{
  if d,e:=detectRenpy(game);e==nil&&renpyNeedsLegacyStart(d){
   if _,e=renpyLaunchCommand(game);e!=nil{return "IA_RENPY_VERIFICAR_INICIO"}
   x.Perfil="classic";x.Pack,e=filepath.Rel(dir,d.gameDir());if e!=nil||!filepath.IsLocal(x.Pack){return "IA_RENPY_RUTA_NO_LOCAL"}
   x.Aux=hash(renpyClassicEntry);x.Puente=hash(renpyClassicStart);x.Ajustes=hash(renpyClassicClient)
  }
 }
 if legacy&&i==3{
  x.Perfil="legacy";x.Aux=cnHuella(filepath.Join(dir,godotSide,"engine","IATraductora.exe"));x.Puente=cnHuella(filepath.Join(dir,godotHook,"bridge.gd"));x.Ajustes=cnHuella(filepath.Join(dir,"override.cfg"))
  if x.Aux==""||x.Puente==""||x.Ajustes==""{return "IA_GODOT_REVISAR_LEGACY"}
 }else if i>=17{x.Perfil="lectura";x.Aux=hash(lecturaIA)}
 data:=cnBytes(x)
 if _,e:=os.Lstat(dst);e==nil{
  if cnHuella(dst)!=hash(data){return "IA_ENTRADA_EXISTENTE_CONSERVADA"}

 }else{

  if cnEscribe(dst,data)!=nil{return "IA_ENTRADA_NO_CREADA"}
 }
 return "IA_ENTRADA_LISTA · "+filepath.Base(dst)
}
func cnDetecta(game string,i int)string{
 if !strings.EqualFold(filepath.Ext(game),".exe")||strings.HasSuffix(strings.ToLower(game),"ia.exe")||!ordinary(game)||!vxaceCloneOrdinaryPath(game){return ""}
 f,e:=os.Open(game);if e!=nil{return ""};defer f.Close()
 buf,e:=io.ReadAll(io.LimitReader(f,32<<20));if e!=nil||len(buf)<128||string(buf[:2])!="MZ"{return ""}
 n:=int64(binary.LittleEndian.Uint32(buf[60:64]));if n<64||n+24>int64(len(buf))||string(buf[n:n+4])!="PE\x00\x00"||binary.LittleEndian.Uint16(buf[n+22:n+24])&0x2000!=0{return ""}
 root:=filepath.Dir(game)
 file:=func(n string)bool{return ordinary(filepath.Join(root,n))}
 switch i{
 case 17:
  if !bytes.Contains(bytes.ToLower(buf),[]byte("wolf rpg editor"))&&!bytes.Contains(buf,[]byte("WOLF\x00")){return ""}
  if file("Data.wolf")||file("Data/BasicData.wolf")&&file("Data/MapData.wolf"){return "WOLF · datos empaquetados"}
  if file("Data/BasicData/CommonEvent.dat"){return "WOLF · datos sueltos"}
 case 18:
  if !file("data/bakinengine.dll")||!file("data/data.rbpack"){return ""}
  p,e:=os.Open(filepath.Join(root,"data","data.rbpack"));if e!=nil{return ""};defer p.Close()
  var b [8]byte
  if _,e=io.ReadFull(p,b[:]);e==nil&&string(b[:])=="BKNPAK\x00\x01"{return "Bakin · BKNPAK 1 · archivos de datos intactos"}
 case 19:
  for _,n:=range []string{"tyrano/tyrano.js","www/tyrano/tyrano.js","www/js/rpg_core.js","www/js/rmmz_core.js","js/rpg_core.js","js/rmmz_core.js","ENGINE.js","data/ENGINE.js","www/data/ENGINE.js"}{if file(n){return ""}}
  if file("resources/app.asar")&&file("resources.pak"){return "JavaScript · Electron · candidato sin inspección del ASAR"}
  if file("nw.dll")&&(file("package.nw")||file("package.json")&&file("index.html")){return "JavaScript · NW.js"}
 }
 return ""
}
func cnInstala(game string,i int,pkg *packageReader)(string,error){
 if cnDetecta(game,i)==""{return "",fmt.Errorf("IA_PERFIL_NO_VALIDO")}
 side:=filepath.Join(filepath.Dir(game),"IA Traductora "+nombresIA[i])
 stage,e:=os.MkdirTemp(filepath.Dir(game),".instalar-");if e!=nil{return "",e};defer os.RemoveAll(stage)
 if e=cnEscribe(filepath.Join(stage,"Lectura.exe"),lecturaIA);e!=nil{return "",e}
 count:=0
 for name,expected:=range pkg.manifest.Files{
  if !strings.HasPrefix(name,"models/opus_en_es/")&&!strings.HasPrefix(name,"models/opus_ja_es/"){continue}
  if !safeFile(name)||pkg.files[name]==nil{return "",fmt.Errorf("IA_MODELO_RUTA")}
  dst:=filepath.Join(stage,filepath.FromSlash(name));if e=os.MkdirAll(filepath.Dir(dst),0700);e!=nil{return "",e}
  r,err:=pkg.files[name].Open();if err!=nil{return "",err}
  w,err:=os.OpenFile(dst,os.O_CREATE|os.O_EXCL|os.O_WRONLY,0600);if err!=nil{r.Close();return "",err}
  _,err=io.Copy(w,r);r.Close();closeErr:=w.Close()
  if err!=nil||closeErr!=nil||cnHuella(dst)!=expected{return "",fmt.Errorf("IA_MODELO_HUELLA")};count++
 }
 if count==0||!ordinary(filepath.Join(stage,"models","opus_ja_es","model.bin"))||!ordinary(filepath.Join(stage,"models","opus_en_es","model.bin")){return "",fmt.Errorf("IA_MODELOS_INCOMPLETOS")}
 if _,e=os.Lstat(side);!os.IsNotExist(e){return "",fmt.Errorf("IA_CARPETA_EXISTENTE_CONSERVADA")}
 if e=os.Rename(stage,side);e!=nil{return "",e}
 msg:=cnEntrada(game,i,false,false)
 if !strings.HasPrefix(msg,"IA_ENTRADA_LISTA"){os.Rename(side,stage);return "",fmt.Errorf("%s",msg)}
 return filepath.Join(filepath.Dir(game),nombresIA[i]+" IA.exe"),nil
}
type cnTab struct{file,output,log,status string}
func cnCambia(ui *iaUI,to int){
 if ui.cnPage>=16{ui.cnTab[ui.cnPage-16]=cnTab{ui.nexasFile,ui.nexasOutput,ui.nexasLogText,ui.cnTab[ui.cnPage-16].status}}
 ui.cnPage=to
 if to<16{return}
 tab:=ui.cnTab[to-16];label:="NeXAS 1.05"
 if to==16&&tab.log==""{tab.log="[IA_NEXAS] Motor 17 · perfil 1.05 PAC3/BIN · OPUS local y F10.";tab.status="Motor 17 · NEXAS"}
 if to>16{label=nombresIA[to];if tab.log==""{tab.log=fmt.Sprintf("[IA_%d] %s · piloto de lectura visual con OPUS local. F10 muestra el diagnóstico. No cambia comandos ni archivos del juego.",to+1,label);tab.status=fmt.Sprintf("Motor %d · %s · experimental",to+1,label)}}
 ui.nexasFile=tab.file;ui.nexasOutput=tab.output;ui.nexasLogText=tab.log;ui.cnTab[to-16]=tab
 iaSet(ui.nexasInfo,"1. Selecciona el EXE del juego "+label+":");iaSet(ui.nexasInput,tab.file);iaSet(ui.nexasLogs,tab.log);iaSet(ui.nexasStatus,tab.status)
}
func cnSelect(ui *iaUI){
 if ui.busy||!ui.nexasActive{return}
 p,e:=iaChooseFile(ui.hwnd,iaExeFilterUTF16(),"Selecciona el EXE de "+nombresIA[ui.cnPage]);if e!=nil||p==""{return}
 ui.nexasOutput="";ui.nexasFile="";ui.nexasLogText="";iaSet(ui.nexasInput,p);defer iaRefreshNEXAS(ui)
 info:=cnDetecta(p,ui.cnPage)
 if info==""{iaNEXASLog(ui,"[IA_PERFIL_NO_RECONOCIDO] Se conserva el juego original. Revisa el motor y copia el diagnóstico.");iaSet(ui.nexasStatus,"No se reconoció un perfil compatible.");return}
 ui.nexasFile=p;iaNEXASLog(ui,"[IA_DETECTADO] "+info);iaSet(ui.nexasStatus,"Juego reconocido. Cierra el juego antes de instalar.")
}
func cnReport(ui *iaUI)string{
 s:=ui.nexasLogText;if ui.nexasFile==""{return s}
 root:=filepath.Dir(ui.nexasFile);name:=nombresIA[ui.cnPage];side:=filepath.Join(root,"IA Traductora "+name)
 status:="No instalado o incompleto"
 if cnHuella(filepath.Join(side,"Lectura.exe"))==hash(lecturaIA)&&ordinary(filepath.Join(root,name+" IA.exe"))&&ordinary(filepath.Join(side,"models/opus_en_es/model.bin"))&&ordinary(filepath.Join(side,"models/opus_ja_es/model.bin")){status="Archivos detectados. Comprueba la lectura y OPUS en el juego con F10."}
 if b,e:=os.ReadFile(filepath.Join(side,"estado.txt"));e==nil&&len(b)<400&&strings.HasPrefix(string(b),"IA_LECTURA "){status+="\r\n"+string(b)}
 return s+"\r\n"+cnDetecta(ui.nexasFile,ui.cnPage)+" · "+status
}
func cnStart(ui *iaUI){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 question:="Instalar en una copia cerrada. La lectura experimental analiza la ventana del juego localmente y muestra una traducción superpuesta. No modifica textos ni scripts. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(question))),uintptr(unsafe.Pointer(iaUTF16("Servidor · "+nombresIA[ui.cnPage]))),0x24|0x100);if yes!=6{return}
 game,i:=ui.nexasFile,ui.cnPage;ui.busy=true;iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Verificando y extrayendo OPUS local…")
 go func(){
  r,out:="IA_LECTURA_FALLO",""
  defer func(){if recover()!=nil{r="IA_LECTURA_FALLO";out=""};ui.mu.Lock();ui.nexasResult=r;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)}()
  exe,e:=os.Executable();if e!=nil{return}
  pkg,e:=readPackage(exe);if e!=nil{r="IA_VERIFICAR_PAQUETE";return};defer pkg.Close()
  out,e=cnInstala(game,i,pkg);if e==nil{r="IA_LECTURA_INSTALADA"}else{r=iaSafeInstallCode(e.Error())}
 }()
}
