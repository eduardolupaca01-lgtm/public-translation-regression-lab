//go:build windows

package main

import (
 "bytes"
 "compress/zlib"
 "unicode/utf16"
 _ "embed"
 "encoding/binary"
 "encoding/json"
 "errors"
 "fmt"
 "io"
 "os"
 "path/filepath"
 "runtime"
 "strings"
 "syscall"
 "unsafe"
)

//go:embed kirikiri24.bin
var kirikiriLauncherBytes []byte
const kiriEntry="KiriKiri IA.exe"
const kiriReceipt=".ia-kirikiri-install-v1"
const kiriRevision="kirikiri-v0.17"
const kiriV03SHA="22bb034f2b7974e0ef115a4dc8845f30cb409295cf55d81a05955a7ecc235a84"
const kiriV02SHA="feaa6097f7ed949375c6996238d3e5d91b490ab5dfffcdd2a080150f40b128d4"
const kiriV01SHA="8cea77abd67516e879487996f26ba15b6fe51f2dfd15ec049cbfd384371eac72"

type kiriInfo struct {Family string; XP3, Signed, Loose int; ScriptReadable, ScriptProtected, IndexUnknown int}
func kiriSafeDir(path string)bool{
 st,e:=os.Lstat(path);if e!=nil||!st.IsDir()||st.Mode()&os.ModeSymlink!=0{return false}
 ptr,e:=syscall.UTF16PtrFromString(path);if e!=nil{return false}
 a,e:=syscall.GetFileAttributes(ptr);return e==nil&&a&0x400==0
}
func kiriProbe(game string)(kiriInfo,error){
 var out kiriInfo
 game,e:=filepath.Abs(game);if e!=nil{return out,e}
 root:=filepath.Dir(game);if !kiriSafeDir(root)||!chimeRegular(game)||!strings.EqualFold(filepath.Ext(game),".exe")||strings.HasSuffix(strings.ToLower(filepath.Base(game))," ia.exe"){return out,errors.New("IA_KIRIKIRI_EXE")}
 f,e:=os.Open(game);if e!=nil{return out,e}
 raw,e:=io.ReadAll(io.LimitReader(f,(64<<20)+1));f.Close()
 if e!=nil||len(raw)<64||len(raw)>64<<20||string(raw[:2])!="MZ"{return out,errors.New("IA_KIRIKIRI_PE")}
 pos:=int(binary.LittleEndian.Uint32(raw[60:64]));if pos<0||pos>len(raw)-24||string(raw[pos:pos+4])!="PE\x00\x00"{return out,errors.New("IA_KIRIKIRI_PE")}
 machine:=binary.LittleEndian.Uint16(raw[pos+4:pos+6]);if machine!=0x14c&&machine!=0x8664{return out,errors.New("IA_KIRIKIRI_ARCH")}
 b:=bytes.ToLower(raw)
 contains:=func(s string)bool{
  if bytes.Contains(b,[]byte(s)){return true}
  u:=make([]byte,2*len(s));for i:=range s{u[i*2]=s[i]};return bytes.Contains(b,u)
 }
 if contains("kirikiri z"){out.Family="KiriKiri Z"}else if contains("kirikiri")||contains("tvp(kirikiri)"){out.Family="KiriKiri 2/familia"}else{return out,errors.New("IA_KIRIKIRI_MARCADOR")}
 entries,e:=os.ReadDir(root);if e!=nil{return out,e}
 for _,x:=range entries{
  n:=strings.ToLower(x.Name());if strings.HasSuffix(n,".sig"){out.Signed++}
  if strings.HasSuffix(n,".xp3")&&!x.IsDir(){
   p:=filepath.Join(root,x.Name());if !chimeRegular(p){continue}
   h,e:=os.Open(p);if e!=nil{continue};buf:=make([]byte,11);_,e=io.ReadFull(h,buf);h.Close()
   if e==nil&&bytes.Equal(buf,[]byte{'X','P','3',13,10,32,10,26,139,103,1}){out.XP3++;a,b,ok:=kiriScriptIndex(p);out.ScriptReadable+=a;out.ScriptProtected+=b;if !ok{out.IndexUnknown++}}
  }
 }
 for _,d:=range []string{root,filepath.Join(root,"data"),filepath.Join(root,"data","scenario"),filepath.Join(root,"scenario")}{
  if !kiriSafeDir(d){continue};es,_:=os.ReadDir(d);for _,v:=range es{if !v.IsDir()&&strings.EqualFold(filepath.Ext(v.Name()),".ks"){out.Loose++}}
 }
 if out.XP3==0&&out.Loose==0{return out,errors.New("IA_KIRIKIRI_RECURSOS_NO_VERIFICADOS")}
 return out,nil
}
func kiriSummary(p kiriInfo)string{suffix:="";if p.ScriptProtected>0{suffix=fmt.Sprintf(" · scripts XP3 marcados=%d (se verifica texto e integridad durante el arranque)",p.ScriptProtected)};if p.IndexUnknown>0{suffix+=fmt.Sprintf(" · índices sin verificar=%d",p.IndexUnknown)};return fmt.Sprintf("%s · XP3=%d · KS sueltos=%d · firmas raíz=%d. V0.17. Reemplazo nativo en KAG y analizadores compatibles. F10 muestra el diagnóstico. Originales intactos.",p.Family,p.XP3,p.Loose,p.Signed)+suffix}

func kiriClosed(game string)error{
 h,_,e:=probeKernel32.NewProc("CreateToolhelp32Snapshot").Call(2,0)
 if h==^uintptr(0){return e};defer probeKernel32.NewProc("CloseHandle").Call(h)
 var p probeProcessEntry;p.Size=uint32(unsafe.Sizeof(p))
 ok,_,e:=probeKernel32.NewProc("Process32FirstW").Call(h,uintptr(unsafe.Pointer(&p)));if ok==0{return e}
 for {
  if strings.EqualFold(syscall.UTF16ToString(p.Exe[:]),filepath.Base(game)){return errors.New("IA_KIRIKIRI_JUEGO_ABIERTO")}
  p.Size=uint32(unsafe.Sizeof(p));ok,_,e=probeKernel32.NewProc("Process32NextW").Call(h,uintptr(unsafe.Pointer(&p)))
  if ok==0{if e==syscall.Errno(18){return nil};return e}
 }
}
func kiriSide(root string,create bool)(string,error){
 for _,n:=range []string{"IA Traductora",".local","KIRIKIRI"}{
  root=filepath.Join(root,n)
  if create{if e:=os.Mkdir(root,0700);e!=nil&&!os.IsExist(e){return "",e}}
  if !kiriSafeDir(root){return "",errors.New("IA_KIRIKIRI_SIDE")}
 }
 return root,nil
}
func kiriInstall(game string)(string,error){
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 game,e:=filepath.Abs(game);if e!=nil{return "",e};root:=filepath.Dir(game)
 name,_:=syscall.UTF16PtrFromString("Local\\IAKirikiri-"+chimeSHA([]byte(strings.ToLower(root))))
 h,_,e:=probeKernel32.NewProc("CreateMutexW").Call(0,1,uintptr(unsafe.Pointer(name)));if h==0{return "",e};defer probeKernel32.NewProc("CloseHandle").Call(h)
 if e==syscall.Errno(183){return "",errors.New("IA_KIRIKIRI_SESION_ACTIVA")};defer probeKernel32.NewProc("ReleaseMutex").Call(h)
 if _,e=kiriProbe(game);e!=nil{return "",e};if e=kiriClosed(game);e!=nil{return "",e}
 pin:=chimeFileHash(game);if pin==""{return "",errors.New("IA_KIRIKIRI_GAME_HASH")}
 if len(kirikiriLauncherBytes)<1024||string(kirikiriLauncherBytes[:2])!="MZ"{return "",errors.New("IA_KIRIKIRI_BUILD")}
 pp:=filepath.Join(root,kiriEntry);rp:=filepath.Join(root,kiriReceipt)
 pins,e:=chimePayloadPins();if e!=nil{return "",e}
 expected,e:=json.Marshal(map[string]any{"schema":"ia-kirikiri-install-v1","motor":24,"revision":kiriRevision,"game":filepath.Base(game),"game_sha256":pin,"launcher_sha256":chimeSHA(kirikiriLauncherBytes),"opus":pins});if e!=nil{return "",e}
 installed:=false;upgrade:=false;priorHash:="";priorRev:=""
 var oldLauncher,oldReceipt []byte
 if _,x:=os.Lstat(pp);x==nil{
  if !chimeRegular(pp){return "",errors.New("IA_KIRIKIRI_ENTRADA_AJENA")}
  h:=chimeFileHash(pp)
  if h==chimeSHA(kirikiriLauncherBytes){installed=true}else if h==kiriV01SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.1"}else if h==kiriV02SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.2"}else if h==kiriV03SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.3"}else if h==kiriV04SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.4"}else if h==kiriV05SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.5"}else if h==kiriV06SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.6"}else if h==kiriV07SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.7"}else if h==kiriV08SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.8"}else if h==kiriV09SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.9"}else if h==kiriV10SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.10"}else if h==kiriV11SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.11"}else if h==kiriV12SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.12"}else if h==kiriV13SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.13"}else if h==kiriV14SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.14"}else if h==kiriV15SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.15"}else if h==kiriV16SHA{upgrade=true;priorHash=h;priorRev="kirikiri-v0.16"}else{return "",errors.New("IA_KIRIKIRI_ENTRADA_AJENA")}
 }else if !os.IsNotExist(x){return "",x}
 if _,x:=os.Lstat(rp);x==nil{
  if !chimeRegular(rp){return "",errors.New("IA_KIRIKIRI_RECIBO_AJENO")}
  if installed{if chimeFileHash(rp)!=chimeSHA(expected){return "",errors.New("IA_KIRIKIRI_RECIBO_AJENO")}}else if upgrade{
   oldExpected,err:=json.Marshal(map[string]any{"schema":"ia-kirikiri-install-v1","motor":24,"revision":priorRev,"game":filepath.Base(game),"game_sha256":pin,"launcher_sha256":priorHash,"opus":pins})
   if err!=nil||chimeFileHash(rp)!=chimeSHA(oldExpected){return "",errors.New("IA_KIRIKIRI_RECIBO_ANTERIOR_AJENO")}
   oldLauncher,e=os.ReadFile(pp);if e!=nil||chimeSHA(oldLauncher)!=priorHash{return "",errors.New("IA_KIRIKIRI_ANTERIOR_HASH")}
   oldReceipt,e=os.ReadFile(rp);if e!=nil||chimeSHA(oldReceipt)!=chimeSHA(oldExpected){return "",errors.New("IA_KIRIKIRI_RECIBO_ANTERIOR_HASH")}
  }else{return "",errors.New("IA_KIRIKIRI_RECIBO_AJENO")}
 }else if !os.IsNotExist(x)||installed||upgrade{return "",errors.New("IA_KIRIKIRI_RECIBO_INCOMPLETO")}
 side,e:=kiriSide(root,true);if e!=nil{return "",e}
 self,e:=os.Executable();if e!=nil{return "",e};pkg,e:=readPackage(self);if e!=nil{return "",e};defer pkg.Close()
 if e=chimeInstallEngine(side,pkg);e!=nil{return "",e}
 if installed{return pp,nil}
 if e=kiriClosed(game);e!=nil{return "",e}
 if upgrade{
  backup:=filepath.Join(side,"KiriKiri-"+priorHash[:16]+".bak")
  if _,x:=os.Lstat(backup);x==nil{if !chimeRegular(backup)||chimeFileHash(backup)!=priorHash{return "",errors.New("IA_KIRIKIRI_RESPALDO_AJENO")}}else if os.IsNotExist(x){if e=cnEscribe(backup,oldLauncher);e!=nil{return "",e}}else{return "",x}
  if chimeFileHash(pp)!=priorHash||chimeFileHash(rp)!=chimeSHA(oldReceipt){return "",errors.New("IA_KIRIKIRI_CAMBIO_DURANTE_ACTUALIZACION")}
  if e=chimeAtomic(pp,kirikiriLauncherBytes);e!=nil{return "",e}
  if e=chimeAtomic(rp,expected);e!=nil{_ = chimeAtomic(pp,oldLauncher);return "",e}
 }else{
  if e=cnEscribe(pp,kirikiriLauncherBytes);e!=nil{return "",e}
  if e=cnEscribe(rp,expected);e!=nil{if chimeFileHash(pp)==chimeSHA(kirikiriLauncherBytes){os.Remove(pp)};return "",e}
 }
 return pp,nil
}
func kiriReport(game string)string{
 p,e:=kiriProbe(game);if e!=nil{return "\r\n[IA_KIRIKIRI] "+iaSafeInstallCode(e.Error())}
 s:="\r\n[IA_KIRIKIRI] "+kiriSummary(p)
 side,e:=kiriSide(filepath.Dir(game),false);if e!=nil{return s}
 b,e:=godotRead(filepath.Join(side,"diagnostico.json"),65536);if e==nil{
  var r map[string]any;if json.Unmarshal(b,&r)==nil&&r["revision"]==kiriRevision{s+="\r\n[IA_KIRIKIRI_SESION] "+string(b)}
 }
 return s
}
func kiriStart(ui *iaUI){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 q:="Cierra el juego. Se instalará KiriKiri IA.exe con OPUS local. V0.17 abre el original sin esperar OPUS ni crear copia. El juego muestra las traducciones en su propia interfaz. Si el juego no admite la conexión, se mantiene el original. F10 muestra el estado y los reemplazos. Compatibilidad japonesa por proceso para programas ANSI x86, usando Locale Emulator local (sin cambiar Windows). Detecta juegos antiguos incluso con nombre latino. Ctrl al abrir usa el idioma del sistema. Mantén Shift al abrir para iniciar sin puente. No se alteran EXE, XP3 ni firmas. Las copias y partidas anteriores se conservan. Prueba primero una partida nueva. ¿Continuar?"
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(q))),uintptr(unsafe.Pointer(iaUTF16("Servidor · KIRIKIRI"))),0x24|0x100)
 if yes!=6{return}
 game:=ui.nexasFile;ui.busy=true;ui.nexasOutput="";iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Verificando perfil y OPUS local...")
 go func(){
  result,out:="IA_KIRIKIRI_INSTALACION_FALLO",""
  defer func(){if recover()!=nil{result="IA_KIRIKIRI_INSTALACION_FALLO";out=""};ui.mu.Lock();ui.nexasResult=result;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)}()
  var e error;out,e=kiriInstall(game);if e==nil{result="IA_KIRIKIRI_ENTRADA_LISTA"}else{result=iaSafeInstallCode(e.Error())}
 }()
}


// Inspect only the public XP3 directory, not the protected payloads.
// Unknown formats leave the existing KiriKiri runtime and originals intact.
func kiriScriptIndex(path string)(int,int,bool){
 f,e:=os.Open(path);if e!=nil{return 0,0,false};defer f.Close();st,e:=f.Stat();if e!=nil{return 0,0,false}
 var first [19]byte;if _,e=io.ReadFull(f,first[:]);e!=nil{return 0,0,false};u:=binary.LittleEndian;off:=u.Uint64(first[11:]);size:=uint64(st.Size());seen:=map[uint64]bool{};total:=0;clear,protected:=0,0
 chunks:=func(data []byte,visit func(string,[]byte)bool)bool{for len(data)>0{if len(data)<12{return false};n:=u.Uint64(data[4:12]);if n>uint64(len(data)-12){return false};if !visit(string(data[:4]),data[12:12+int(n)]){return false};data=data[12+int(n):]};return true}
 for{
  if off<19||off>=size||seen[off]||len(seen)>=64{return clear,protected,false};seen[off]=true
  if _,e=f.Seek(int64(off),io.SeekStart);e!=nil{return clear,protected,false}
  var h [9]byte;if _,e=io.ReadFull(f,h[:]);e!=nil{return clear,protected,false};flag,n:=h[0],u.Uint64(h[1:]);if flag&127>1||n>64<<20{return clear,protected,false}
  raw:=n
  if flag&1!=0{var b [8]byte;if _,e=io.ReadFull(f,b[:]);e!=nil{return clear,protected,false};raw=u.Uint64(b[:]);if raw>64<<20{return clear,protected,false}}
  if raw>uint64((64<<20)-total){return clear,protected,false}
  b:=make([]byte,int(n));if _,e=io.ReadFull(f,b);e!=nil{return clear,protected,false}
  if flag&1!=0{z,e:=zlib.NewReader(bytes.NewReader(b));if e!=nil{return clear,protected,false};b,e=io.ReadAll(io.LimitReader(z,int64(raw)+1));z.Close();if e!=nil||uint64(len(b))!=raw{return clear,protected,false}}
  total+=len(b)
  if !chunks(b,func(tag string,v []byte)bool{if tag!="File"{return true};return chunks(v,func(kind string,x []byte)bool{if kind!="info"{return true};if len(x)<22{return false};n:=int(u.Uint16(x[20:]));if n>4096||22+n*2>len(x){return false};name:=make([]uint16,n);for i:=range name{name[i]=u.Uint16(x[22+i*2:])};ext:=strings.ToLower(filepath.Ext(string(utf16.Decode(name))));if ext==".ks"||ext==".tjs"||ext==".scn"{if u.Uint32(x)!=0{protected++}else{clear++}};return true})}){return clear,protected,false}
  if flag&128==0{break};var x [8]byte;if _,e=io.ReadFull(f,x[:]);e!=nil{return clear,protected,false};off=u.Uint64(x[:])
 }
 return clear,protected,true
}
