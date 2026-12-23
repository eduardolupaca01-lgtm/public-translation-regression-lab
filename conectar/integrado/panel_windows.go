package main

import (
 "archive/zip"
 "bytes"
 "crypto/sha256"
 "context"
 _ "embed"
 "encoding/binary"
 "encoding/json"
 "errors"
 "fmt"
 "io"
 "os"
 "os/exec"
 "syscall"
 "path/filepath"
 "strings"
 "time"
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
func cnOpenNew(p string,mode os.FileMode)(*os.File,error){
 var err error
 for i:=0;i<9;i++{
  var f *os.File
  f,err=os.OpenFile(p,os.O_WRONLY|os.O_CREATE|os.O_EXCL,mode)
  if err==nil{return f,nil}
  var code syscall.Errno
  if !errors.As(err,&code)||(code!=5&&code!=32&&code!=33&&code!=170)||cnExists(p){return nil,err}
  if i<8{time.Sleep(time.Duration(120+80*i)*time.Millisecond)}
 }
 return nil,err
}
func cnEscribe(p string,data []byte)error{
 f,e:=cnOpenNew(p,0700);if e!=nil{return e}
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
 }else if i>=17{x.Perfil="lectura2";x.Aux=hash(lecturaIA)}
 data:=cnBytes(x)
 if _,e:=os.Lstat(dst);e==nil{
  if cnHuella(dst)!=hash(data){return "IA_ENTRADA_EXISTENTE_CONSERVADA"}

 }else{

  if cnEscribe(dst,data)!=nil{return "IA_ENTRADA_NO_CREADA"}
 }
 return "IA_ENTRADA_LISTA · "+filepath.Base(dst)
}
// Java and JavaScript are distinct runtimes, sharing slot 20 only.
func cnJavaDetect(game string)bool{
 root:=filepath.Dir(game);paths:=[]string{game}
 for _,sub:=range []string{"","app","lib","libs","jars","resources","bin","app/lib","resources/app"}{
  dir:=filepath.Join(root,filepath.FromSlash(sub))
  if !godotDir(dir){continue}
  entries,e:=os.ReadDir(dir);if e!=nil{continue}
  for n,d:=range entries{if n>=1500{break};if !d.IsDir()&&strings.EqualFold(filepath.Ext(d.Name()),".jar"){
   p:=filepath.Join(dir,d.Name());if ordinary(p)&&vxaceCloneOrdinaryPath(p){paths=append(paths,p)}
  }}
 }
 main,glyph:=false,false
 for _,p:=range paths{
  z,e:=zip.OpenReader(p);if e!=nil{continue}
  if len(z.File)>200000{z.Close();continue}
  for _,f:=range z.File{
   if f.Name=="META-INF/MANIFEST.MF"&&f.UncompressedSize64<=65536{
    r,e:=f.Open();if e==nil{b,e:=io.ReadAll(io.LimitReader(r,65537));r.Close();if e==nil&&bytes.Contains(bytes.ToLower(b),[]byte("main-class:")){main=true}}
   }
   if f.Name=="com/badlogic/gdx/graphics/g2d/GlyphLayout.class"&&f.UncompressedSize64>4&&f.UncompressedSize64<=4<<20{
    r,e:=f.Open();if e==nil{var m [4]byte;_,e=io.ReadFull(r,m[:]);r.Close();if e==nil&&m==([4]byte{0xca,0xfe,0xba,0xbe}){glyph=true}}
   }
  }
  z.Close()
  if main&&glyph{return true}
 }
 return false
}
// A distribution can omit the ASCII marker or expose UTF-16 resources.
// A missing marker is only accepted with independent loose-format headers.
func cnWolfMarker(buf []byte)bool{
 low:=bytes.ToLower(buf)
 if bytes.Contains(low,[]byte("wolf rpg editor"))||bytes.Contains(buf,[]byte("WOLF\x00")){return true}
 for _,word:=range []string{"wolf rpg editor","wolf rpg"}{
  var wide []byte
  for _,c:=range []byte(word){wide=append(wide,c,0)}
  if bytes.Contains(low,wide){return true}
 }
 return false
}
func cnWolfHeader(path string,kind int)bool{
 if !ordinary(path)||!vxaceCloneOrdinaryPath(path){return false}
 f,e:=os.Open(path);if e!=nil{return false};defer f.Close()
 b:=make([]byte,25);n,e:=io.ReadFull(f,b);if e!=nil&&e!=io.ErrUnexpectedEOF{return false}
 b=b[:n]
 if kind==1{
  if len(b)<11{return false}
  if bytes.Equal(b[:11],[]byte("\x00W\x00\x00OL\x00FC\x00\x8f")){return true}
  return bytes.Equal(b[:10],[]byte("\x00W\x00\x00OLUFC\x00"))&&(b[10]==144||b[10]==145||b[10]==147||b[10]==201||b[10]==204)
 }
 if kind==2{
  if len(b)<25||!bytes.Equal(b[:16],[]byte("\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00WOLFM\x00")){return false}
  fmt:=binary.LittleEndian.Uint32(b[16:20]);version:=binary.LittleEndian.Uint32(b[20:24]);mode:=b[24]
  return (fmt==0||fmt==85)&&version==100&&(mode==101||mode==102)||fmt==85&&((version==101&&mode==103)||(version==103&&mode==105))
 }
 if kind==3{return len(b)>=11&&bytes.Equal(b[:6],[]byte("\x00W\x00\x00OL"))&&bytes.Equal(b[7:10],[]byte("FM\x00"))&&(b[10]==193||b[10]==194||b[10]==196)}
 return false
}
func cnWolfLooseEvidence(root string)(common,db,maps int){
 if cnWolfHeader(filepath.Join(root,"Data","BasicData","CommonEvent.dat"),1){common=1}
 for _,name:=range []string{"DataBase","CDataBase","SysDatabase"}{
  base:=filepath.Join(root,"Data","BasicData",name)
  if cnWolfHeader(base+".dat",3)&&ordinary(base+".project")&&vxaceCloneOrdinaryPath(base+".project"){db++}
 }
 if godotDir(filepath.Join(root,"Data","MapData")){
  files,_:=filepath.Glob(filepath.Join(root,"Data","MapData","*.mps"))
  for i,p:=range files{if i>=2048{break};if cnWolfHeader(p,2){maps++}}
 }
 return
}
// Alternate extension is only a detection signal. It is never passed to an
// archive importer or renamed, and does not authorize a private game copy.
const cnWolfAlternateNotice = "WOLF · paquetes DX8 .data reconocidos; recursos jugables no verificados"
func cnWolfDX8Header(path string)bool{
 if !ordinary(path)||!vxaceCloneOrdinaryPath(path){return false}
 f,e:=os.Open(path);if e!=nil{return false};defer f.Close()
 info,e:=f.Stat();if e!=nil||info.Size()<=64{return false}
 var b [64]byte
 if _,e=io.ReadFull(f,b[:]);e!=nil||string(b[:2])!="DX"||binary.LittleEndian.Uint16(b[2:4])!=8{return false}
 start:=binary.LittleEndian.Uint64(b[8:16])
 table:=binary.LittleEndian.Uint64(b[16:24])
 return binary.LittleEndian.Uint32(b[4:8])>0&&start>=64&&start<table&&table<uint64(info.Size())
}
func cnWolfAlternateEvidence(root string)(present,headers int){
 for _,name:=range []string{"BasicData.data","MapData.data"}{
  path:=filepath.Join(root,"Data",name)
  if !ordinary(path)||!vxaceCloneOrdinaryPath(path){continue}
  present++
  if cnWolfDX8Header(path){headers++}
 }
 return
}
// The preview gate recognizes only the explicitly open, uncompressed-index
// format. The worker independently revalidates the full index and resources.
func cnWolfDX8OpenCandidate(root string)bool{
 for _,name:=range []string{"BasicData.data","MapData.data"}{
  p:=filepath.Join(root,"Data",name)
  if !cnWolfDX8Header(p){return false}
  f,e:=os.Open(p);if e!=nil{return false}
  var b [64]byte;_,e=io.ReadFull(f,b[:]);f.Close()
  if e!=nil||string(b[:4])!="DX\x08\x00"||binary.LittleEndian.Uint32(b[44:48])!=3||!bytes.Equal(b[49:],make([]byte,15)){return false}
 }
 return true
}
type cnDX8Report struct{
 Schema string `json:"schema"`
 State string `json:"dx8_preview_state"`
 Reason string `json:"dx8_preview_reason"`
 Presentation bool `json:"presentation_verified"`
 Preview *struct{
  Profile string `json:"profile"`
  Packages int `json:"packages"`
  Indexed int `json:"indexed_files"`
  Resources int `json:"verified_resources"`
  Slots int `json:"candidate_slots"`
  ReadBytes int64 `json:"read_bytes"`
  Presentation bool `json:"presentation_verified"`
  SourceModified bool `json:"source_modified"`
 } `json:"dx8_preview"`
}
func cnWolfPreviewReport(game string)(cnDX8Report,error){
 var report cnDX8Report
 home:=filepath.Dir(game)
 if !cnWolfAlternateOnly(home)||!cnWolfExecutableMarker(game)||!cnWolfDX8OpenCandidate(home){return report,fmt.Errorf("DX8_PERFIL_NO_ABIERTO")}
 // Do not install or duplicate the game. A temporary copy of our own
 // embedded worker is sufficient; remove it after the read-only preflight.
 dir,e:=os.MkdirTemp("","ia-wolf-dx8-");if e!=nil{return report,fmt.Errorf("DX8_TEMPORAL")}
 defer os.RemoveAll(dir)
 workerDir:=filepath.Join(dir,"local","WOLF","engine")
 if e=os.MkdirAll(workerDir,0700);e!=nil{return report,fmt.Errorf("DX8_TEMPORAL")}
 worker:=filepath.Join(workerDir,"IATraductora.exe")
 if e=cnEscribe(worker,lecturaIA);e!=nil{return report,fmt.Errorf("DX8_LECTOR")}
 abs,e:=filepath.Abs(home);if e!=nil{return report,fmt.Errorf("DX8_RUTA")}
 ctx,cancel:=context.WithTimeout(context.Background(),15*time.Second);defer cancel()
 cmd:=exec.CommandContext(ctx,worker,"--wolf-dx8-preview",abs)
 cmd.Dir=workerDir
 cmd.SysProcAttr=&syscall.SysProcAttr{HideWindow:true,CreationFlags:0x08000000}
 if e=cmd.Run();e!=nil{if ctx.Err()!=nil{return report,fmt.Errorf("DX8_TIEMPO")};return report,fmt.Errorf("DX8_LECTOR")}
 b,e:=godotRead(filepath.Join(workerDir,"wolf-dx8-preview.json"),8192)
 if e!=nil||json.Unmarshal(b,&report)!=nil||report.Schema!="ia-wolf-dx8-preview-v1"||report.Presentation{return cnDX8Report{},fmt.Errorf("DX8_INFORME")}
 if report.State=="unsupported"&&report.Preview==nil&&strings.HasPrefix(report.Reason,"DX8_")&&len(report.Reason)<=64&&strings.IndexFunc(report.Reason,func(r rune)bool{return !(r>='A'&&r<='Z'||r>='0'&&r<='9'||r=='_')})<0{return report,nil}
 p:=report.Preview
 if report.State!="resources_verified"||report.Reason!=""||p==nil||p.Profile!="DX8_open_stored"||p.Packages!=2||p.Indexed<1||p.Indexed>40000||p.Resources<2||p.Resources>p.Indexed||p.Slots<1||p.ReadBytes<1||p.ReadBytes>160<<20||p.Presentation||p.SourceModified{return cnDX8Report{},fmt.Errorf("DX8_INFORME")}
 return report,nil
}
func cnWolfAlternateOnly(root string)bool{
 _,headers:=cnWolfAlternateEvidence(root);if headers!=2{return false}
 for _,n:=range []string{"Data.wolf","Data/BasicData.wolf","Data/MapData.wolf"}{if ordinary(filepath.Join(root,n)){return false}}
 common,_,maps:=cnWolfLooseEvidence(root)
 return common==0||maps==0
}
// Marker-only candidates must never authorize installation. Reuse the same
// PE bounds checks as the profile detector before reporting engine evidence.
func cnWolfExecutableMarker(game string)bool{
 if !strings.EqualFold(filepath.Ext(game),".exe")||strings.HasSuffix(strings.ToLower(game),"ia.exe")||!ordinary(game)||!vxaceCloneOrdinaryPath(game){return false}
 f,e:=os.Open(game);if e!=nil{return false};defer f.Close()
 b,e:=io.ReadAll(io.LimitReader(f,32<<20));if e!=nil||len(b)<128||string(b[:2])!="MZ"{return false}
 n:=int64(binary.LittleEndian.Uint32(b[60:64]));if n<64||n+24>int64(len(b))||string(b[n:n+4])!="PE\x00\x00"||binary.LittleEndian.Uint16(b[n+22:n+24])&0x2000!=0{return false}
 return cnWolfMarker(b)
}
func cnWolfRejectedDiagnostic(game string)string{
 root:=filepath.Dir(game);common,db,maps:=cnWolfLooseEvidence(root)
 packed:=0
 for _,n:=range []string{"Data.wolf","Data/BasicData.wolf","Data/MapData.wolf"}{if ordinary(filepath.Join(root,n)){packed++}}
 marker:=cnWolfExecutableMarker(game)
 present,headers:=cnWolfAlternateEvidence(root)
 return fmt.Sprintf("WOLF: marcador EXE=%t | cabeceras CommonEvent=%d | BD=%d | mapas=%d | paquetes=%d | paquetes .data presentes=%d | cabeceras DX8=%d | DX8 .data sin recursos verificados=%t. Se requieren evidencias de formato compatibles.",marker,common,db,maps,packed,present,headers,cnWolfAlternateOnly(root))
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
  if !cnWolfMarker(buf){
   common,db,maps:=cnWolfLooseEvidence(root)
   if common>0&&(db>0||maps>0)||db>0&&maps>0{return "WOLF · formato de recursos verificado; candidato sin marcador EXE"}
   return ""
  }
  if file("Data.wolf")||file("Data/BasicData.wolf")||file("Data/MapData.wolf"){return "WOLF · paquete cerrado; se intentará importar una copia de recursos"}
  if cnWolfAlternateOnly(root){return cnWolfAlternateNotice}
  common,db,maps:=cnWolfLooseEvidence(root)
  if common>0{return "WOLF · datos sueltos"}
  if db>0{return "WOLF · base de datos suelta"}
  if maps>0{return "WOLF · mapas sueltos"}
 case 18:
  if !file("data/bakinengine.dll")||!file("data/common.dll"){return ""}
  if !file("data/data.rbpack"){if file("data/bakinplayer.exe")&&file("data/bakinplayer.exe.config"){return "Bakin · candidato CLR · se verificará el contrato"};return ""}
  p,e:=os.Open(filepath.Join(root,"data","data.rbpack"));if e!=nil{return ""};defer p.Close()
  var b [8]byte
  if _,e=io.ReadFull(p,b[:]);e==nil&&string(b[:6])=="BKNPAK"{return "Bakin · BKNPAK · se comprobará el contrato del reproductor"}
 case 19:
  if cnJavaDetect(game){return "Java · JVM/libGDX · se comprobará el contrato del renderizador"}
  for _,n:=range []string{"tyrano/tyrano.js","www/tyrano/tyrano.js","www/js/rpg_core.js","www/js/rmmz_core.js","js/rpg_core.js","js/rmmz_core.js","ENGINE.js","data/ENGINE.js","www/data/ENGINE.js"}{if file(n){return ""}}
  if file("resources/app.asar")&&file("resources.pak"){return "JavaScript · Electron · candidato sin inspección del ASAR"}
  if file("nw.dll")&&(file("package.nw")||file("package.json")&&file("index.html")){return "JavaScript · NW.js"}
 }
 return ""
}
var cnSlug=map[int]string{17:"WOLF",18:"Bakin",19:"JavaScript"}
func cnSide(game string,i int)string{return filepath.Join(filepath.Dir(game),"IA Traductora",".local",cnSlug[i])}
func cnCode(i int)string{return "IA_"+strings.ToUpper(cnSlug[i])}
func cnRevision(i int)string{if i==17{return "nativo-v4.37"};return "nativo-v4.13"}
func cnDescription(i int)string{
 text:=map[int]string{17:"Copia jugable con mapas, eventos comunes y bases tipadas compatibles; prepara escenas iniciales durante la instalación y reutiliza la copia al abrir; memoria por huella de recursos, conserva nombres y comandos; aplica diálogos completos y ajusta líneas según geometría observada; lee guiones Text y catálogos; valida rutas multimedia antiguas y carpetas personalizadas; ofrece clasificación de texto dibujado, reintentos de ajuste y cobertura por recurso; previsualiza recursos DX8 .data abiertos en solo lectura, sin habilitar su instalación hasta verificar la presentación. V17: arranque normal sin esperar OPUS; validación acotada a 15 s, traducción de argumentos de presentación indirecta verificados, prioridad al idioma activo y a páginas de mapa, diagnóstico ligero de archivos no clasificados, clonación independiente multimedia sin duplicar bloques si el volumen lo permite. El trabajo de fondo evita competir con la primera ventana. La instalación inicial, restauración compacta y carga propia del juego son independientes; almacenamiento compacto opcional después de cerrar. Finaliza recursos estáticos al cerrar. Sondeo RAM de solo lectura, no sustitución nativa confirmada. Paquetes: importación privada experimental si el formato y los recursos se validan; no se presentan traducciones externas.",18:"Catálogo vivo, edición por huella o contrato CLR compatible y traducción previa a la presentación sin duplicar el juego; activación temporal y reversible.",19:"JavaScript: DOM NW.js y JSON externos compatibles en copia jugable. Java/libGDX: sustitución nativa GlyphLayout y Textra/TypingLabel con prioridad visible y memoria inmediata antes de presentar, sin copiar el juego. No modifica scripts, ASAR ni JAR."}
 return fmt.Sprintf("[%s] Motor %d · %s · %s. %s OPUS local, calidad JA y memoria por juego. F10 alterna el indicador y las estadísticas. Abre %s IA.exe.",cnCode(i),i+1,nombresIA[i],cnRevision(i),text[i],nombresIA[i])
}
func cnPreparar(game string,i int)error{
 exe:=filepath.Join(cnSide(game,i),"engine","IATraductora.exe")
 if cnHuella(exe)!=hash(lecturaIA){return fmt.Errorf("IA_TRABAJADOR_INCOMPLETO")}
 cmd:=exec.Command(exe,"--preparar",filepath.Base(game),cnHuella(game),nombresIA[i])
 cmd.Dir=filepath.Dir(exe);cmd.SysProcAttr=&syscall.SysProcAttr{HideWindow:true}
 if cmd.Run()!=nil{return fmt.Errorf("IA_REVISAR_PREPARACION")}
 if i==17{
  var w map[string]any
  if b,e:=godotRead(filepath.Join(cnSide(game,i),"worker.json"),65536);e==nil&&json.Unmarshal(b,&w)==nil&&w["state"]=="unsupported"{return fmt.Errorf("IA_WOLF_SIN_SUSTITUCION_NATIVA")}
 }
 return nil
}
func cnRecord(x entradaIA)[]byte{
 b,_:=json.Marshal(map[string]any{"schema":"ia-lectura-install-v2","revision":"lectura-v2","motor":x.Motor,"game_exe":x.Juego,"game_sha256":x.Huella,"launcher_sha256":hash(cnBytes(x)),"worker_sha256":x.Aux});return b
}
func cnReceipt(game string,i int)string{return filepath.Join(filepath.Dir(game),".ia-"+strings.ToLower(cnSlug[i])+"-install-v2")}
func cnExists(p string)bool{_,e:=os.Lstat(p);return !os.IsNotExist(e)}
func cnLegacy(path,game string,i int,sha string)bool{
 b,e:=godotRead(path,12<<20);if e!=nil||len(b)<1024||string(b[len(b)-8:])!="IAGAME02"{return false}
 z:=int(binary.LittleEndian.Uint32(b[len(b)-12:]));if z<1||z>8192||z>len(b)-12{return false}
 var old entradaIA
 if json.Unmarshal(b[len(b)-12-z:len(b)-12],&old)!=nil||old.Perfil!="lectura"||old.Juego!=filepath.Base(game)||old.Motor!=nombresIA[i]||old.Huella!=sha{return false}
 return old.Aux=="ef654194519269498535496a873ae221cb191834489d1b299026e6899cd31456"&&cnHuella(filepath.Join(filepath.Dir(game),"IA Traductora "+old.Motor,"Lectura.exe"))==old.Aux
}
// La actualización conserva todos los recursos de la revisión previa.
// Nunca adopta un juego actualizado, otro motor ni un lanzador ajeno.
func cnPrevious(path,side,receipt string,x entradaIA)bool{
 if !godotDir(side)||!godotDir(filepath.Join(side,"engine")){return false}
 b,e:=godotRead(receipt,4096);if e!=nil{return false}
 var rec map[string]string
 if json.Unmarshal(b,&rec)!=nil{return false}
 old:=x;old.Aux=rec["worker_sha256"]
 if len(old.Aux)!=64||old.Aux==x.Aux||!bytes.Equal(b,cnRecord(old)){return false}
 if cnHuella(path)!=hash(cnBytes(old))||cnHuella(filepath.Join(side,"engine","IATraductora.exe"))!=old.Aux{return false}
 return true
}
// Publicación sin sobreescritura y con reintentos breves ante bloqueos transitorios del sistema.
func cnMoveOnce(from,to string)error{
 a,e:=syscall.UTF16PtrFromString(from);if e!=nil{return e}
 b,e:=syscall.UTF16PtrFromString(to);if e!=nil{return e}
 return syscall.MoveFile(a,b)
}
func cnMoveRetryWith(from,to string,move func(string,string)error,pause func(time.Duration))error{
 var err error
 for i:=0;i<9;i++{
  if _,e:=os.Lstat(to);!os.IsNotExist(e){return fmt.Errorf("IA_DESTINO_EXISTENTE")}
  if err=move(from,to);err==nil{return nil}
  var code syscall.Errno
  if !errors.As(err,&code)||(code!=5&&code!=32&&code!=33&&code!=170){return err}
  if i<8{pause(time.Duration(120+80*i)*time.Millisecond)}
 }
 return err
}
func cnMove(from,to string)error{return cnMoveRetryWith(from,to,cnMoveOnce,time.Sleep)}
func cnPublishError(err error)error{
 var code syscall.Errno
 if errors.As(err,&code){return fmt.Errorf("IA_PUBLICAR_FALLO_WIN_%d",uint32(code))}
 return fmt.Errorf("IA_PUBLICAR_FALLO_DESTINO")
}
func cnUpgrade(stage,side,path,receipt string,x entradaIA)error{
 if !cnPrevious(path,side,receipt,x){return fmt.Errorf("IA_INSTALACION_DISTINTA_CONSERVADA")}
 sha:=cnHuella(path);if len(sha)!=64{return fmt.Errorf("IA_ENTRADA_NO_VERIFICADA")}
 backup:=filepath.Join(filepath.Dir(side),"anterior-"+filepath.Base(side)+"-"+sha[:12])
 if cnExists(backup){return fmt.Errorf("IA_RESPALDO_ANTERIOR_EXISTENTE")}
 if cnMove(side,backup)!=nil{return fmt.Errorf("IA_CIERRA_EL_JUEGO")}
 oldEntry:=filepath.Join(backup,"lanzador-previo.bak");oldReceipt:=filepath.Join(backup,"recibo-previo.bak")
 restore:=func()error{
  if !cnExists(receipt){if cnMove(oldReceipt,receipt)!=nil{return fmt.Errorf("IA_REVISAR_RESPALDO_RECIBO")}}
  if !cnExists(path){if cnMove(oldEntry,path)!=nil{return fmt.Errorf("IA_REVISAR_RESPALDO_ENTRADA")}}
  if cnMove(backup,side)!=nil{return fmt.Errorf("IA_REVISAR_RESPALDO_MOTOR")}
  return fmt.Errorf("IA_ACTUALIZACION_CANCELADA")
 }
 if cnExists(oldEntry)||cnExists(oldReceipt)||cnMove(path,oldEntry)!=nil||cnMove(receipt,oldReceipt)!=nil{return restore()}
 if cnMove(stage,side)!=nil{return restore()}
 migrated:=[]string{}
 rollbackData:=func()bool{for j:=len(migrated)-1;j>=0;j--{n:=migrated[j];if cnMove(filepath.Join(side,n),filepath.Join(backup,n))!=nil{return false}};return true}
 if x.Motor=="WOLF RPG"{
  copyDir:=filepath.Join(backup,"juego")
  if godotDir(copyDir)&&ordinary(filepath.Join(copyDir,".ia-copia-3"))&&cnHuella(filepath.Join(copyDir,x.Juego))==x.Huella{
   marker,e:=os.ReadFile(filepath.Join(copyDir,".ia-copia-3"));if e==nil&&string(marker)==x.Huella{
    if cnMove(copyDir,filepath.Join(side,"juego"))==nil{migrated=append(migrated,"juego")}
   }
  }
  names:=[]string{"memoria-3-"+x.Huella+".sqlite","memoria-3-"+x.Huella+".sqlite-wal","memoria-3-"+x.Huella+".sqlite-shm","wolf-layout.txt","wolf-preparation.txt","wolf-storage.txt"}
  if entries,e:=os.ReadDir(backup);e==nil{for _,entry:=range entries{n:=entry.Name();if strings.HasPrefix(n,"memoria-3-")&&strings.HasSuffix(n,".sqlite")&&len(n)==len("memoria-3-")+64+len(".sqlite")&&ordinary(filepath.Join(backup,n)){valid:=true;for _,ch:=range n[len("memoria-3-"):len("memoria-3-")+64]{if !strings.ContainsRune("0123456789abcdef",ch){valid=false;break}};if valid{names=append(names,n)}}}}
  for _,n:=range names{
   old:=filepath.Join(backup,n)
   if ordinary(old)&&!cnExists(filepath.Join(side,n))&&cnMove(old,filepath.Join(side,n))==nil{migrated=append(migrated,n)}
  }
 }
 if cnEscribe(receipt,cnRecord(x))==nil{
  if cnEscribe(path,cnBytes(x))==nil{return nil}
  if os.Remove(receipt)!=nil{return fmt.Errorf("IA_REVISAR_RESPALDO")}
 }
 if !rollbackData(){return fmt.Errorf("IA_REVISAR_RESPALDO_DATOS")}
 if cnMove(side,stage)!=nil{return fmt.Errorf("IA_REVISAR_RESPALDO")}
 return restore()
}
// WOLF, Bakin y JavaScript publican directamente en el destino final. Un marcador verificado permite
// reanudar una instalación interrumpida sin adoptar ni sobrescribir archivos ajenos.
func cnDirect(game,side,path,receipt string,x entradaIA,pkg *packageReader,i int,resume,upgrade,legacy bool)error{
 marker:=filepath.Join(side,".ia-instalando-"+strings.ToLower(cnSlug[i]))
 backup:=filepath.Join(side,".actualizando-"+strings.ToLower(cnSlug[i]))
 if upgrade{
  if !cnPrevious(path,side,receipt,x){return fmt.Errorf("IA_INSTALACION_DISTINTA_CONSERVADA")}
  if cnExists(backup){return fmt.Errorf("IA_RESPALDO_ANTERIOR_EXISTENTE")}
  if e:=os.Mkdir(backup,0700);e!=nil{return cnPublishError(e)}
  original:=[]string{filepath.Join(side,"engine","IATraductora.exe"),path,receipt}
  saved:=[]string{filepath.Join(backup,"trabajador.bak"),filepath.Join(backup,"lanzador.bak"),filepath.Join(backup,"recibo.bak")}
  moved:=0
  rollback:=func()bool{ok:=true;for j:=moved-1;j>=0;j--{if cnMove(saved[j],original[j])!=nil{ok=false}};if ok{os.Remove(backup)};return ok}
  for j:=range original{if e:=cnMove(original[j],saved[j]);e!=nil{if !rollback(){return fmt.Errorf("IA_REVISAR_RESPALDO")};return cnPublishError(e)};moved++}
  if e:=cnEscribe(marker,cnRecord(x));e!=nil{if !rollback(){return fmt.Errorf("IA_REVISAR_RESPALDO")};return cnPublishError(e)}
  resume=true
 }
 if !resume{
  if e:=os.Mkdir(side,0700);e!=nil{return cnPublishError(e)}
  if e:=cnEscribe(marker,cnRecord(x));e!=nil{os.Remove(side);return cnPublishError(e)}
 }
 if !godotDir(side)||cnHuella(marker)!=hash(cnRecord(x)){return fmt.Errorf("IA_MARCADOR_NO_VERIFICADO")}
 work:=filepath.Join(side,"engine")
 if !cnExists(work){if e:=os.Mkdir(work,0700);e!=nil{return cnPublishError(e)}}
 if !godotDir(work){return fmt.Errorf("IA_RUTA_NO_VALIDA")}
 count:=0
 for name,expected:=range pkg.manifest.Files{
  if !strings.HasPrefix(name,"models/opus_en_es/")&&!strings.HasPrefix(name,"models/opus_ja_es/"){continue}
  if !safeFile(name)||pkg.files[name]==nil{return fmt.Errorf("IA_MODELO_RUTA")}
  dst:=filepath.Join(work,filepath.FromSlash(name))
  // Valida los tres directorios antes de crear un archivo, sin seguir enlaces.
  for _,d:=range []string{filepath.Join(work,"models"),filepath.Dir(dst)}{
   if !cnExists(d){if e:=os.MkdirAll(d,0700);e!=nil{return cnPublishError(e)}}
   if !godotDir(d){return fmt.Errorf("IA_RUTA_NO_VALIDA")}
  }
  if cnExists(dst){if cnHuella(dst)!=expected{return fmt.Errorf("IA_MODELO_EXISTENTE_NO_VERIFICADO")};count++;continue}
  r,e:=pkg.files[name].Open();if e!=nil{return e}
  w,e:=cnOpenNew(dst,0600);if e!=nil{r.Close();return cnPublishError(e)}
  _,e=io.Copy(w,r);r.Close();ce:=w.Close()
  if e!=nil||ce!=nil||cnHuella(dst)!=expected{os.Remove(dst);return fmt.Errorf("IA_MODELO_HUELLA")}
  count++
 }
 if count==0||!ordinary(filepath.Join(work,"models","opus_ja_es","model.bin"))||!ordinary(filepath.Join(work,"models","opus_en_es","model.bin")){return fmt.Errorf("IA_MODELOS_INCOMPLETOS")}
 worker:=filepath.Join(work,"IATraductora.exe")
 ensure:=func(p string,b []byte)error{
  if cnExists(p){if cnHuella(p)==hash(b){return nil};return fmt.Errorf("IA_ARCHIVO_EXISTENTE_NO_VERIFICADO")}
  if e:=cnEscribe(p,b);e!=nil{return cnPublishError(e)};return nil
 }
 if e:=ensure(worker,lecturaIA);e!=nil{return e}
 if cnHuella(game)!=x.Huella{return fmt.Errorf("IA_JUEGO_CAMBIADO")}
 if legacy{
  if !cnLegacy(path,game,i,x.Huella){return fmt.Errorf("IA_ENTRADA_EXISTENTE_CONSERVADA")}
  if e:=cnMove(path,filepath.Join(side,"entrada-v1.bak"));e!=nil{return cnPublishError(e)}
 }
 // El lanzador se publica último; no se ofrece un inicio con el trabajador incompleto.
 if e:=ensure(receipt,cnRecord(x));e!=nil{return e}
 if e:=ensure(path,cnBytes(x));e!=nil{return e}
 if cnHuella(worker)!=x.Aux||cnHuella(receipt)!=hash(cnRecord(x))||cnHuella(path)!=hash(cnBytes(x)){return fmt.Errorf("IA_VERIFICAR_INSTALACION")}
 if godotDir(backup){
  b,e:=godotRead(filepath.Join(backup,"recibo.bak"),4096)
  var rec map[string]string
  if e==nil&&json.Unmarshal(b,&rec)==nil{
   old:=x;old.Aux=rec["worker_sha256"]
   if len(old.Aux)==64&&old.Aux!=x.Aux&&bytes.Equal(b,cnRecord(old))&&cnHuella(filepath.Join(backup,"trabajador.bak"))==old.Aux&&cnHuella(filepath.Join(backup,"lanzador.bak"))==hash(cnBytes(old)){
    for _,f:=range []string{"trabajador.bak","lanzador.bak","recibo.bak"}{os.Remove(filepath.Join(backup,f))}
    os.Remove(backup)
   }
  }
 }
 os.Remove(marker)
 return nil
}
func cnInstala(game string,i int,pkg *packageReader)(string,error){
 info:=cnDetecta(game,i)
 if info==""{if i==17&&cnWolfExecutableMarker(game){return "",fmt.Errorf("IA_WOLF_RECURSOS_NO_VERIFICADOS")};return "",fmt.Errorf("IA_PERFIL_NO_VALIDO")}
 if i==17&&info==cnWolfAlternateNotice{return "",fmt.Errorf("IA_WOLF_PAQUETE_ALTERNATIVO_SIN_RECURSOS")}
 if i<17||i>19||!godotFile(game){return "",fmt.Errorf("IA_JUEGO_INVALIDO")}
 side:=cnSide(game,i);parent:=filepath.Dir(side)
 x:=entradaIA{Motor:nombresIA[i],Perfil:"lectura2",Aux:hash(lecturaIA),Huella:cnHuella(game),Juego:filepath.Base(game)}
 if x.Huella==""{return "",fmt.Errorf("IA_ORIGINAL_NO_VERIFICADO")}
 path:=filepath.Join(filepath.Dir(game),x.Motor+" IA.exe");receipt:=cnReceipt(game,i)
 for _,d:=range []string{filepath.Dir(parent),parent}{
  if !cnExists(d){if os.Mkdir(d,0700)!=nil{return "",fmt.Errorf("IA_CARPETA_DENEGADA")}}
  if !godotDir(d){return "",fmt.Errorf("IA_RUTA_NO_VALIDA")}
 }
 upgrade:=false
 pending:=godotDir(side)&&cnHuella(filepath.Join(side,".ia-instalando-"+strings.ToLower(cnSlug[i])))==hash(cnRecord(x))&&(!cnExists(receipt)||cnHuella(receipt)==hash(cnRecord(x)))
 if !pending&&(cnExists(side)||cnExists(receipt)){
  if godotDir(side)&&cnHuella(receipt)==hash(cnRecord(x))&&cnHuella(path)==hash(cnBytes(x))&&cnHuella(filepath.Join(side,"engine","IATraductora.exe"))==x.Aux{
   for name,expected:=range pkg.manifest.Files{
    if strings.HasPrefix(name,"models/opus_")&&cnHuella(filepath.Join(side,"engine",filepath.FromSlash(name)))!=expected{return "",fmt.Errorf("IA_MODELO_INCOMPLETO")}
   }
   return path,nil
  }
  if !cnPrevious(path,side,receipt,x){return "",fmt.Errorf("IA_INSTALACION_DISTINTA_CONSERVADA")};upgrade=true
 }
 old:=cnExists(path)&&!upgrade&&!(pending&&cnHuella(path)==hash(cnBytes(x)));if old&&!cnLegacy(path,game,i,x.Huella){return "",fmt.Errorf("IA_ENTRADA_EXISTENTE_CONSERVADA")}
 if i==17||i==18||i==19{if e:=cnDirect(game,side,path,receipt,x,pkg,i,pending,upgrade,old);e!=nil{return "",e};return path,nil}
 stage,e:=os.MkdirTemp(parent,".instalar-"+cnSlug[i]+"-");if e!=nil{return "",e};defer os.RemoveAll(stage)
 work:=filepath.Join(stage,"engine");if e=os.Mkdir(work,0700);e!=nil{return "",e}
 if e=cnEscribe(filepath.Join(work,"IATraductora.exe"),lecturaIA);e!=nil{return "",e}
 count:=0
 for name,expected:=range pkg.manifest.Files{
  if !strings.HasPrefix(name,"models/opus_en_es/")&&!strings.HasPrefix(name,"models/opus_ja_es/"){continue}
  if !safeFile(name)||pkg.files[name]==nil{return "",fmt.Errorf("IA_MODELO_RUTA")}
  dst:=filepath.Join(work,filepath.FromSlash(name));if e=os.MkdirAll(filepath.Dir(dst),0700);e!=nil{return "",e}
  r,err:=pkg.files[name].Open();if err!=nil{return "",err}
  w,err:=os.OpenFile(dst,os.O_CREATE|os.O_EXCL|os.O_WRONLY,0600);if err!=nil{r.Close();return "",err}
  _,err=io.Copy(w,r);r.Close();closeErr:=w.Close()
  if err!=nil||closeErr!=nil||cnHuella(dst)!=expected{return "",fmt.Errorf("IA_MODELO_HUELLA")};count++
 }
 if count==0||!ordinary(filepath.Join(work,"models","opus_ja_es","model.bin"))||!ordinary(filepath.Join(work,"models","opus_en_es","model.bin")){return "",fmt.Errorf("IA_MODELOS_INCOMPLETOS")}
 if cnHuella(game)!=x.Huella{return "",fmt.Errorf("IA_JUEGO_CAMBIADO")}
 if upgrade{if e=cnUpgrade(stage,side,path,receipt,x);e!=nil{return "",e};return path,nil}
 if e=cnMove(stage,side);e!=nil{return "",cnPublishError(e)}
 previous:=filepath.Join(side,"entrada-v1.bak")
 if old{
  if !cnLegacy(path,game,i,x.Huella)||cnMove(path,previous)!=nil{cnMove(side,stage);return "",fmt.Errorf("IA_CIERRA_JUEGO_PARA_ACTUALIZAR")}
 }
 restore:=func(){
  if old && (cnExists(path)||cnMove(previous,path)!=nil){return}
  cnMove(side,stage)
 }
 if e=cnEscribe(receipt,cnRecord(x));e!=nil{restore();return "",fmt.Errorf("IA_RECIBO_NO_CREADO")}
 if e=cnEscribe(path,cnBytes(x));e!=nil{os.Remove(receipt);restore();return "",fmt.Errorf("IA_ENTRADA_NO_CREADA")}
 return path,nil
}
type cnTab struct{file,output,log,status string}
func cnCambia(ui *iaUI,to int){
 if ui.cnPage>=16{ui.cnTab[ui.cnPage-16]=cnTab{ui.nexasFile,ui.nexasOutput,ui.nexasLogText,ui.cnTab[ui.cnPage-16].status}}
 ui.cnPage=to
 if to<16{return}
 tab:=ui.cnTab[to-16];label:="NeXAS 1.05"
 if to==16&&tab.log==""{tab.log="[IA_NEXAS] Motor 17 · perfil 1.05 PAC3/BIN · OPUS local y F10.";tab.status="Motor 17 · NEXAS"}
 if to>16{label=nombresIA[to];if tab.log==""{tab.log=cnDescription(to);tab.status=fmt.Sprintf("Motor %d · %s · experimental",to+1,label)}}
 ui.nexasFile=tab.file;ui.nexasOutput=tab.output;ui.nexasLogText=tab.log;ui.cnTab[to-16]=tab
 iaSet(ui.nexasInfo,"1. Selecciona el EXE del juego "+label+":");iaSet(ui.nexasInput,tab.file);iaSet(ui.nexasLogs,tab.log);iaSet(ui.nexasStatus,tab.status)
}
func cnSelect(ui *iaUI){
 if ui.busy||!ui.nexasActive{return}
 p,e:=iaChooseFile(ui.hwnd,iaExeFilterUTF16(),"Selecciona el EXE de "+nombresIA[ui.cnPage]);if e!=nil||p==""{return}
 ui.nexasOutput="";ui.nexasFile="";ui.nexasLogText=cnDescription(ui.cnPage);iaSet(ui.nexasInput,p);defer iaRefreshNEXAS(ui)
 info:=cnDetecta(p,ui.cnPage)
 if info==""{
  if ui.cnPage==17&&cnWolfExecutableMarker(p){
   iaNEXASLog(ui,"[IA_WOLF_MOTOR_CANDIDATO] Marcador WOLF detectado en el ejecutable; falta comprobar el formato de recursos.")
   iaNEXASLog(ui,"[IA_WOLF_RECURSOS_NO_VERIFICADOS] No se instaló ni duplicó el juego. Se conserva el original.")
   iaNEXASLog(ui,"[IA_WOLF_DETECCION] "+cnWolfRejectedDiagnostic(p))
   iaSet(ui.nexasStatus,"Marcador WOLF detectado; recursos no verificados.");return
  }
  iaNEXASLog(ui,"[IA_PERFIL_NO_RECONOCIDO] Se conserva el juego original. Revisa el motor y copia el diagnóstico.");if ui.cnPage==17{iaNEXASLog(ui,"[IA_WOLF_DETECCION] "+cnWolfRejectedDiagnostic(p))};iaSet(ui.nexasStatus,"No se reconoció un perfil compatible.");return
 }
 if ui.cnPage==17&&info==cnWolfAlternateNotice{
  iaNEXASLog(ui,"[IA_WOLF_DETECTADO] "+info+" | juego="+filepath.Base(p))
  if !cnWolfDX8OpenCandidate(filepath.Dir(p)){
   iaNEXASLog(ui,"[IA_WOLF_DX8_PERFIL_NO_ABIERTO] La cabecera no corresponde a la variante DX8 abierta verificada. No se leyó el índice ni el contenido.")
  }else{
   iaSet(ui.nexasStatus,"Verificando recursos DX8 abiertos (solo lectura)…")
   report,e:=cnWolfPreviewReport(p)
   if e!=nil{iaNEXASLog(ui,"[IA_WOLF_DX8_REVISION] "+e.Error())}else{
    b,_:=json.Marshal(report)
    iaNEXASLog(ui,"[IA_WOLF_DX8_PREVIEW] "+string(b))
   }
  }
  iaNEXASLog(ui,"[IA_WOLF_PAQUETE_ALTERNATIVO_SIN_RECURSOS] No se instaló ni duplicó el juego. La lectura de recursos por el motor en partida sigue sin verificar.")
  iaSet(ui.nexasStatus,"Motor reconocido; instalación DX8 aún no habilitada.");return
 }
 ui.nexasFile=p;iaNEXASLog(ui,"["+cnCode(ui.cnPage)+"_DETECTADO] "+info+" | juego="+filepath.Base(p));iaSet(ui.nexasStatus,"Juego reconocido. Cierra el juego antes de instalar.")
}
func cnReport(ui *iaUI)string{
 s:=ui.nexasLogText;if ui.nexasFile==""{return s}
 game,i:=ui.nexasFile,ui.cnPage;name:=nombresIA[i];code:=cnCode(i);side:=cnSide(game,i)
 line:=func(k,data string){s+="\r\n["+code+"_"+k+"] "+data}
 x:=entradaIA{Motor:name,Perfil:"lectura2",Aux:hash(lecturaIA),Huella:cnHuella(game),Juego:filepath.Base(game)}
 path:=filepath.Join(filepath.Dir(game),name+" IA.exe")
 if !cnExists(cnReceipt(game,i)){
  if cnLegacy(path,game,i,x.Huella){line("V1","Cierra el juego e instala la revisión nativa. La carpeta anterior quedará conservada.")}else{line("SIN_INSTALAR","Falta el recibo de instalación.")}
  return s
 }
 if x.Huella==""||cnHuella(cnReceipt(game,i))!=hash(cnRecord(x))||cnHuella(path)!=hash(cnBytes(x)){line("VERIFICAR","La revisión, el EXE del juego o el lanzador difieren del recibo. Usa una copia limpia.");return s}
 if !godotDir(side)||cnHuella(filepath.Join(side,"engine","IATraductora.exe"))!=x.Aux{line("ERROR","Motor local incompleto o alterado.");return s}
 for _,lang:=range []string{"en","ja"}{for _,f:=range []string{"model.bin","source.spm","target.spm","config.json"}{
  if !godotFile(filepath.Join(side,"engine","models","opus_"+lang+"_es",f)){line("ERROR","Falta "+lang+" "+f);return s}
 }}
 line("INSTALADO","perfil="+cnSlug[i]+" | revisión="+cnRevision(i)+" | copia="+x.Huella[:12]+" | entrada="+filepath.Base(path)+" | OPUS en/ja | sin caja añadida")
 if cnExists(filepath.Join(side,"entrada-v1.bak")){line("ACTUALIZADO","Se conservan el lanzador v1 como entrada-v1.bak y la carpeta anterior.")}
 records:=map[string]map[string]any{}
 missing:=false
 for _,k:=range []string{"live","opus","worker","session"}{
  var data map[string]any
  b,e:=godotRead(filepath.Join(side,k+".json"),65536)
  if e!=nil||json.Unmarshal(b,&data)!=nil||data["motor"]!=float64(i+1)||data["revision"]!=cnRevision(i)||data["game_sha"]!=x.Huella[:12]{missing=true;continue}
  records[k]=data
  line(map[string]string{"session":"SESION","worker":"WORKER","live":"LIVE","opus":"OPUS"}[k],string(b))
 }
 if i==17{
  var launch map[string]any
  if b,e:=godotRead(filepath.Join(side,"launch.json"),8192);e==nil&&json.Unmarshal(b,&launch)==nil&&launch["revision"]==cnRevision(i)&&launch["game_sha"]==x.Huella[:12]{line("ARRANQUE",string(b))}
 }
 l,o,w,session:=records["live"],records["opus"],records["worker"],records["session"]
 switch{
 case missing:line("PENDIENTE","Faltan informes de esta sesión. Abre "+name+" IA.exe.")
 case session["state"]=="error"||w["state"]=="error":line("FALLO",fmt.Sprint("Revisar preparación. ",w["reason"]))
 case i==17&&session["state"]=="preparing":line("PREPARANDO",fmt.Sprint("Sesión activa: textos pendientes=",w["pending"],". No es necesario volver a abrir el lanzador."))
 case w["state"]=="unsupported":line("INCOMPATIBLE",fmt.Sprint("Herramienta instalada, pero juego SIN TRADUCCIÓN. Sin sustitución segura. ",w["reason"]," ",w["archive_error"]))
 case session["state"]=="prepared":line("PREPARADO","Instalación lista para probar. La presentación en partida sigue sin verificar.")
 case l["native_replacements"]!=float64(0):line("NATIVO","El adaptador confirmó sustituciones de texto en el motor. Comprueba su presentación y ajuste dentro del juego.")
 case i==18&&w["dictionary_mode"]==true:
  if l["dic_written"]==true{line("DICCIONARIO",fmt.Sprint("Glosario inicial=",l["dic_entries"]," | catálogo vivo=",w["catalog_status"]," | scripts=",w["catalog_scripts"],". Verifica los diálogos y las opciones en el juego."))}else{line("SIN_DICCIONARIO",fmt.Sprint("No se confirmó la entrega. ",w["reason"]))}
 case i==19&&w["engine_family"]=="Java/libGDX"&&l["connected"]!=true:line("SIN_PUENTE",fmt.Sprint("La JVM no confirmó el renderizador Java/libGDX. Causa: ",w["reason"]))
 case i==18&&l["connected"]!=true:line("SIN_PUENTE",fmt.Sprint("El reproductor no confirmó el complemento C# de Bakin. Se conserva el texto original. Causa: ",w["reason"]))
 case l["resource_replacements"]!=float64(0):line("RECURSOS","Se verificaron textos en la copia privada. Falta comprobar la lectura de esos recursos por el juego.")
 default:line("PENDIENTE","Todavía no hay sustituciones confirmadas.")
 }
 if i==17&&w["archive_probe"]=="wolf-probe-v20.zip"{line("MUESTRA","Diagnóstico local, no publicado: IA Traductora/.local/WOLF/wolf-probe-v20.zip. Compártelo solo si autorizas la revisión de sus recursos textuales.")}
 if i==17{line("ALMACENAMIENTO","Opcional: crea wolf-storage.txt con compact en IA Traductora/.local/WOLF para liberar medios idénticos al cerrar; keep conserva la copia. Se restauran antes de abrir, nunca se enlazan al original.")}
 if i==17&&w["coverage_report"]=="wolf-coverage-v1.json"{line("COBERTURA","Informe local sin texto del juego: IA Traductora/.local/WOLF/wolf-coverage-v1.json. Incluye rutas representadas por hashes, campos sin clasificar y rechazos.")}
 if !missing{
  line("RESUMEN",fmt.Sprint("En motor=",l["native_replacements"]," | opciones en motor=",l["native_choices"]," | en recursos=",l["resource_replacements"]," | OPUS=",o["translated"]," | memoria=",o["cached"]," | pendientes=",w["pending"]))
 }
 return s
}
func cnStart(ui *iaUI){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 question:="Con el juego cerrado se conservará la instalación anterior. WOLF y JavaScript/NW.js pueden requerir una copia jugable. Java/libGDX usa el juego original. Las nuevas partidas locales de la copia quedan en IA Traductora/.local dentro del perfil. No se modifican los datos originales. ¿Continuar?"
 if ui.cnPage==18 {question="Cierra el juego. Se instalará el traductor sin duplicar el juego compatible. El gestor del reproductor leerá los diálogos y opciones durante la partida; su configuración se restaura. Se conservan partidas y archivos únicos. ¿Continuar?"}
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(question))),uintptr(unsafe.Pointer(iaUTF16("Servidor · "+nombresIA[ui.cnPage]))),0x24|0x100);if yes!=6{return}
 game,i:=ui.nexasFile,ui.cnPage;if i==18{ui.nexasLogText=cnDescription(i)+"\r\n["+cnCode(i)+"_DETECTADO] "+cnDetecta(game,i)+" | juego="+filepath.Base(game);iaSet(ui.nexasLogs,ui.nexasLogText)};ui.busy=true;iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Verificando y extrayendo OPUS local…")
 go func(){
  r,out:="IA_NATIVA_FALLO",""
  defer func(){if recover()!=nil{r="IA_NATIVA_FALLO";out=""};ui.mu.Lock();ui.nexasResult=r;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)}()
  exe,e:=os.Executable();if e!=nil{return}
  pkg,e:=readPackage(exe);if e!=nil{r="IA_VERIFICAR_PAQUETE";return};defer pkg.Close()
  out,e=cnInstala(game,i,pkg);if e==nil{e=cnPreparar(game,i)};if e==nil{r="IA_NATIVA_INSTALADA"}else{r=iaSafeInstallCode(e.Error())}
 }()
}



