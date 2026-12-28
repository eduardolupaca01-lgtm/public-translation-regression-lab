//go:build windows

package main
import (
 "bytes"
 _ "embed"
 "debug/pe"
 "crypto/sha256"
 "encoding/hex"
 "encoding/json"
 "encoding/binary"
 "io"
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
const gmStudioRevision="gamemaker-studio-family-v4"
const gmStudioReceipt=".ia-gamemaker-studio-install-v2"
const gmStudioEXE="37151bae1a6be56d304a6faf4a3434141603705ecfe000806230b3af74593711"
const gmStudioData="638143e35ea58ed45843b5fdc03886297dbe105780d2ac2dfa35d2c582be220b"
// Read only ordinary, non-reparse resources. Stream large inputs instead of
// using a size-limited helper intended for manifests and launchers.
func nativeFamilyRegular(p string)bool{
 st,e:=os.Lstat(p);if e!=nil||!st.Mode().IsRegular()||st.Size()<1||st.Size()>int64(16)<<30{return false}
 ptr,e:=syscall.UTF16PtrFromString(p);if e!=nil{return false}
 a,e:=syscall.GetFileAttributes(ptr);return e==nil&&a&0x400==0
}
func nativeFamilyHash(p string)string{
 if !nativeFamilyRegular(p){return ""}
 before,e:=os.Lstat(p);if e!=nil{return ""}
 f,e:=os.Open(p);if e!=nil{return ""};defer f.Close()
 st,e:=f.Stat();if e!=nil||!os.SameFile(before,st)||!st.Mode().IsRegular(){return ""}
 h:=sha256.New();n,e:=io.Copy(h,io.LimitReader(f,st.Size()+1));if e!=nil||n!=st.Size(){return ""}
 after,e:=os.Lstat(p);if e!=nil||!nativeFamilyRegular(p)||!os.SameFile(st,after)||after.Size()!=st.Size()||!after.ModTime().Equal(st.ModTime()){return ""}
 return hex.EncodeToString(h.Sum(nil))
}
func gmStudioCandidate(game string)bool{
 root:=filepath.Dir(game)
 // Pixel profiles always retain their old independent route.
 if chimeRegular(filepath.Join(root,"Resources","data","project.json")){return false}
 return nativeFamilyRegular(filepath.Join(root,"data.win"))
}
func gmStudioProbe(game string)(pgInfo,error){
 fail:=errors.New("IA_GM_STUDIO_PERFIL_NO_VERIFICADO")
 game,e:=filepath.Abs(game);if e!=nil{return pgInfo{},e};root:=filepath.Dir(game);data:=filepath.Join(root,"data.win")
 if !kiriSafeDir(root)||!nativeFamilyRegular(game)||!nativeFamilyRegular(data)||!strings.EqualFold(filepath.Ext(game),".exe")||strings.HasSuffix(strings.ToLower(filepath.Base(game))," ia.exe"){return pgInfo{},fail}
 f,e:=pe.Open(game);if e!=nil{return pgInfo{},fail};machine:=f.Machine;f.Close();if machine!=pe.IMAGE_FILE_MACHINE_AMD64{return pgInfo{},fail}
 st,e:=os.Stat(data);if e!=nil||!gmStudioForm(data,st.Size()){return pgInfo{},fail}
 if !gmStudioRenderFamily(game)&&!(st.Size()==11749036&&nativeFamilyHash(game)==gmStudioEXE&&nativeFamilyHash(data)==gmStudioData){return pgInfo{},fail}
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
 rec:=map[string]any{"schema":"ia-gamemaker-studio-v2","revision":gmStudioRevision,"motor":25,"game":filepath.Base(game),"launcher_sha256":chimeSHA(w),"game_sha256":nativeFamilyHash(game),"data_sha256":nativeFamilyHash(filepath.Join(root,"data.win")),"opus":pins}
 if rec["game_sha256"]==""{return "",errors.New("IA_GM_STUDIO_EXE_HASH")}
 if rec["data_sha256"]==""{return "",errors.New("IA_GM_STUDIO_DATA_HASH")}
 raw,e:=json.Marshal(rec);if e!=nil{return "",e};installed:=false
 upgrade:=false;var oldLauncher,oldReceipt []byte
 if _,e=os.Lstat(entry);e==nil{
  if !chimeRegular(entry)||!chimeRegular(mark){return "",errors.New("IA_GM_STUDIO_ENTRADA_AJENA")}
  prior:=chimeFileHash(entry)
  if prior==chimeSHA(w)&&chimeFileHash(mark)==chimeSHA(raw){installed=true
  }else if prior==gmStudioV3SHA{
   rec["revision"]="gamemaker-studio-family-v3";rec["launcher_sha256"]=prior
   expected,err:=json.Marshal(rec);rec["revision"]=gmStudioRevision;rec["launcher_sha256"]=chimeSHA(w)
   if err!=nil||chimeFileHash(mark)!=chimeSHA(expected){return "",errors.New("IA_GM_STUDIO_RECIBO_ANTERIOR_AJENO")}
   oldLauncher,e=os.ReadFile(entry);if e!=nil||chimeSHA(oldLauncher)!=prior{return "",errors.New("IA_GM_STUDIO_HASH_ANTERIOR")}
   oldReceipt,e=os.ReadFile(mark);if e!=nil||chimeSHA(oldReceipt)!=chimeSHA(expected){return "",errors.New("IA_GM_STUDIO_HASH_ANTERIOR")}
   upgrade=true
  }else{return "",errors.New("IA_GM_STUDIO_ENTRADA_AJENA")}
 }else if !os.IsNotExist(e){return "",e}else if _,e=os.Lstat(mark);!os.IsNotExist(e){return "",errors.New("IA_GM_STUDIO_RECIBO_AJENO")}
 side,e:=gmStudioSide(game,true);if e!=nil{return "",e};self,e:=os.Executable();if e!=nil{return "",e};pkg,e:=readPackage(self);if e!=nil{return "",e};defer pkg.Close()
 if e=chimeInstallEngine(side,pkg);e!=nil{return "",e}
 if !installed{
  if e=kiriClosed(game);e!=nil{return "",errors.New("IA_GAME_MAKER_JUEGO_ABIERTO")}
  if upgrade{
   backup:=filepath.Join(side,"GameMaker-Studio-"+gmStudioV3SHA[:16]+".bak")
   if _,x:=os.Lstat(backup);os.IsNotExist(x){if e=cnEscribe(backup,oldLauncher);e!=nil{return "",e}}else if x!=nil||!chimeRegular(backup)||chimeFileHash(backup)!=gmStudioV3SHA{return "",errors.New("IA_GM_STUDIO_RESPALDO_AJENO")}
   if chimeFileHash(entry)!=gmStudioV3SHA||chimeFileHash(mark)!=chimeSHA(oldReceipt){return "",errors.New("IA_GM_STUDIO_CAMBIO_DURANTE_ACTUALIZACION")}
   if e=chimeAtomic(entry,w);e!=nil{return "",e}
   if e=chimeAtomic(mark,raw);e!=nil{_ = chimeAtomic(entry,oldLauncher);return "",e}
  }else{
   if e=cnEscribe(entry,w);e!=nil{return "",e};if e=cnEscribe(mark,raw);e!=nil{if chimeFileHash(entry)==chimeSHA(w){_ = os.Remove(entry)};return "",e}
  }
 }
 return entry,nil
}
func gmStudioReport(game string)string{
 p,e:=gmStudioProbe(game);if e!=nil{return "\r\n[IA_GM_STUDIO] "+iaSafeInstallCode(e.Error())};s:="\r\n[IA_GM_STUDIO] "+pgSummary(p)
 side,e:=gmStudioSide(game,false);if e!=nil{return s};b,e:=godotRead(filepath.Join(side,"status.json"),65536);if e==nil{var r map[string]any;if json.Unmarshal(b,&r)==nil&&r["revision"]==gmStudioRevision{s+=fmt.Sprintf("\r\n[IA_GM_STUDIO_STATUS] %s",b)}};return s
}


// The native family is selected by the GameMaker runner's registration table,
// not the name, size or SHA256 of an individual game. Every render wrapper
// must resolve to one native function range and a unique YYGetString call.
var gmStudioRenderNames=[]string{"string_width","string_height","string_width_ext","string_height_ext","draw_text","draw_text_ext","draw_text_transformed","draw_text_ext_transformed","draw_text_color","draw_text_transformed_color","draw_text_ext_color","draw_text_ext_transformed_color"}
func gmStudioRenderFamily(game string)bool{
 f,e:=pe.Open(game);if e!=nil{return false};defer f.Close()
 if f.Machine!=pe.IMAGE_FILE_MACHINE_AMD64{return false}
 ts,rs,ps:=f.Section(".text"),f.Section(".rdata"),f.Section(".pdata")
 if ts==nil||rs==nil||ps==nil||ts.Size>32<<20||rs.Size>32<<20||ps.Size>8<<20{return false}
 t,e:=ts.Data();if e!=nil{return false};r,e:=rs.Data();if e!=nil{return false};pd,e:=ps.Data();if e!=nil{return false}
 sig:=[]byte{0x48,0x89,0x5c,0x24,0x20,0x57,0x48,0x83,0xec,0x20,0x48,0x63,0xfa,0x48,0x8b,0xdf}
 get:=bytes.Index(t,sig);if get<0||bytes.Count(t,sig)!=1{return false}
 tgt:=int64(ts.VirtualAddress)+int64(get)
 names:=map[int64]string{}
 for _,n:=range gmStudioRenderNames{key:=append([]byte(n),0);i:=bytes.Index(r,key);if i<0||bytes.Count(r,key)!=1||i==0||r[i-1]!=0{return false};names[int64(rs.VirtualAddress)+int64(i)]=n}
 ranges:=map[int64]int64{}
 for i:=0;i+12<=len(pd);i+=12{a:=int64(binary.LittleEndian.Uint32(pd[i:]));z:=int64(binary.LittleEndian.Uint32(pd[i+4:]));if a<z{ranges[a]=z}}
 rel:=func(i int,delta int)int64{return int64(ts.VirtualAddress)+int64(i+delta)+int64(int32(binary.LittleEndian.Uint32(t[i+delta-4:])))}
 seen:=map[string]bool{};sites:=map[int64]bool{};var register int64=-1
 for i:=0;i+19<=len(t);i++{
  if t[i]!=0x48||t[i+1]!=0x8d||t[i+2]!=0x15||t[i+7]!=0x48||t[i+8]!=0x8d||t[i+9]!=0x0d||t[i+14]!=0xe8{continue}
  n,ok:=names[rel(i,14)];if !ok{continue}
  if seen[n]{return false};seen[n]=true
  reg:=rel(i,19);if register<0{register=reg};if reg!=register||reg<int64(ts.VirtualAddress)||reg>=int64(ts.VirtualAddress)+int64(len(t)){return false}
  fn:=rel(i,7);a,z:=fn-int64(ts.VirtualAddress),ranges[fn]-int64(ts.VirtualAddress)
  if a<0||z<=a||z>int64(len(t))||z-a>4096{return false}
  count:=0;var hit int64
  for j:=int(a);j+5<=int(z);j++{if t[j]==0xe8&&rel(j,5)==tgt{count++;hit=int64(j)}}
  if count!=1||sites[hit]{return false};sites[hit]=true
 }
 return len(seen)==len(gmStudioRenderNames)&&len(sites)==12
}
func gmStudioForm(path string,size int64)bool{
 if size<16||size>int64(1)<<32{return false}
 f,e:=os.Open(path);if e!=nil{return false};defer f.Close()
 var hdr [8]byte;if _,e=io.ReadFull(f,hdr[:]);e!=nil||string(hdr[:4])!="FORM"||int64(binary.LittleEndian.Uint32(hdr[4:]))!=size-8{return false}
 seen:=map[string]bool{}
 for pos:=int64(8);pos<size;{
  if pos+8>size{return false};if _,e=f.ReadAt(hdr[:],pos);e!=nil{return false}
  tag:=string(hdr[:4]);n:=int64(binary.LittleEndian.Uint32(hdr[4:]));if seen[tag]||n>size-pos-8{return false};seen[tag]=true
  if tag=="GEN8"{var b [2]byte;if n<2{return false};if _,e=f.ReadAt(b[:],pos+8);e!=nil||b[1]!=17{return false}}
  if tag=="STRG"||tag=="CODE"||tag=="FONT"||tag=="OBJT"||tag=="ROOM"{var b [4]byte;if n<4{return false};if _,e=f.ReadAt(b[:],pos+8);e!=nil{return false};c:=int64(binary.LittleEndian.Uint32(b[:]));if c<1||c>200000||4+c*4>n{return false}}
  pos+=8+n
 }
 return seen["GEN8"]&&seen["STRG"]&&seen["CODE"]&&seen["FONT"]&&seen["OBJT"]&&seen["ROOM"]
}

