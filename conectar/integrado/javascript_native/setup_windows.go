//go:build windows

package main

import (
 "bytes"
 "debug/pe"
 "encoding/binary"
 "fmt"
 "hash/crc32"
 "io"
 "os"
 "os/exec"
 "path/filepath"
 "regexp"
 "strings"
 "time"
 "unicode"
 "unsafe"
)

// A distribution executable is not a renderer. Verify its NSIS/7z envelope
// without running it, then locate and verify the original unpacked Electron app.
// The user may launch the normal package explicitly if it is not installed.
var jsSetupName = regexp.MustCompile(`(?i)^(.+?)[ ._-]+setup[ ._-]+v?[0-9]+(?:[._-][0-9a-z]+)*\.exe$`)
var js7zMagic = []byte{0x37,0x7a,0xbc,0xaf,0x27,0x1c}
func jsSetupProbe(game string)(string,error){
 fail:=fmt.Errorf("IA_JAVASCRIPT_PAQUETE_NO_VERIFICADO")
 m:=jsSetupName.FindStringSubmatch(filepath.Base(game))
 if len(m)!=2||!nativeFamilyRegular(game)||!kiriSafeDir(filepath.Dir(game)){return "",fail}
 p,e:=pe.Open(game);if e!=nil{return "",fail};machine:=p.Machine;p.Close()
 if machine!=pe.IMAGE_FILE_MACHINE_I386&&machine!=pe.IMAGE_FILE_MACHINE_AMD64{return "",fail}
 f,e:=os.Open(game);if e!=nil{return "",fail};defer f.Close()
 st,e:=f.Stat();if e!=nil||st.Size()<1<<20||st.Size()>int64(8)<<30{return "",fail}
 head:=make([]byte,jsSetupMinInt64(st.Size(),4<<20));if _,e=io.ReadFull(f,head);e!=nil{return "",fail}
 if !bytes.Contains(head,[]byte("NullsoftInst")){return "",fail}
 count:=0
 for start:=0;start<len(head);{
  n:=bytes.Index(head[start:],js7zMagic);if n<0{break};i:=start+n;start=i+6
  if i+32>len(head){continue};h:=head[i:i+32]
  if h[6]!=0||crc32.ChecksumIEEE(h[12:32])!=binary.LittleEndian.Uint32(h[8:12]){continue}
  o,z:=binary.LittleEndian.Uint64(h[12:20]),binary.LittleEndian.Uint64(h[20:28])
  left:=uint64(st.Size()-int64(i)-32)
  if z==0||z>16<<20||o>left||z>left-o{continue}
  next:=make([]byte,int(z));if _,e=f.ReadAt(next,int64(i)+32+int64(o));e!=nil{continue}
  if crc32.ChecksumIEEE(next)==binary.LittleEndian.Uint32(h[28:32]){count++}
 }
 if count!=1{return "",fail};return strings.TrimSpace(m[1]),nil
}
func jsSetupMinInt64(x,y int64)int{if x<y{return int(x)};return int(y)}
func jsSetupKey(s string)string{return strings.Map(func(r rune)rune{if unicode.IsLetter(r)||unicode.IsDigit(r){return unicode.ToLower(r)};return -1},s)}
func jsSetupLocate(packageEXE,title string)(string,error){
 base:=filepath.Dir(packageEXE);key:=jsSetupKey(title);if len(key)<3{return "",fmt.Errorf("IA_JAVASCRIPT_PAQUETE_NOMBRE")}
 roots:=[]string{base,filepath.Dir(base)}
 for _,v:=range []string{"LOCALAPPDATA","ProgramFiles","ProgramFiles(x86)"}{
  if b:=os.Getenv(v);b!=""{roots=append(roots,b);if v=="LOCALAPPDATA"{roots=append(roots,filepath.Join(b,"Programs"))}}
 }
 if b:=os.Getenv("APPDATA");b!=""{roots=append(roots,b)}
 found:=map[string]string{};checked:=map[string]bool{}
 check:=func(dir string){
  if !kiriSafeDir(dir){return};entries,e:=os.ReadDir(dir);if e!=nil||len(entries)>4096{return}
  for _,x:=range entries{if x.IsDir()||!strings.EqualFold(filepath.Ext(x.Name()),".exe")||jsSetupKey(strings.TrimSuffix(x.Name(),filepath.Ext(x.Name())))!=key{continue}
   p:=filepath.Join(dir,x.Name());k:=strings.ToLower(p);if checked[k]{continue};checked[k]=true
   if _,e:=jsTypedProbe(p);e==nil{found[k]=p}
  }
 }
 for _,root:=range roots{
  if !kiriSafeDir(root){continue};check(root)
  rows,e:=os.ReadDir(root);if e!=nil||len(rows)>4096{continue}
  for _,row:=range rows{if !row.IsDir(){continue};n:=jsSetupKey(row.Name());if n==key||strings.HasPrefix(n,key+"v")||strings.HasPrefix(n,key+"setup")||strings.HasPrefix(n,key+"1"){check(filepath.Join(root,row.Name()))}}
 }
 if len(found)!=1{if len(found)>1{return "",fmt.Errorf("IA_JAVASCRIPT_PAQUETE_VARIAS_INSTALACIONES")};return "",fmt.Errorf("IA_JAVASCRIPT_PAQUETE_FALTA_APP")}
 for _,p:=range found{return p,nil};panic("unreachable")
}
func jsSetupReport(game string)string{
 t,e:=jsSetupProbe(game);if e!=nil{return ""}
 p,e:=jsSetupLocate(game,t);if e!=nil{return "\r\n[IA_JAVASCRIPT_PAQUETE] NSIS/7z verificado. "+iaSafeInstallCode(e.Error())}
 return "\r\n[IA_JAVASCRIPT_PAQUETE] Aplicación Electron original localizada: "+filepath.Base(p)+jsTypedReport(p)
}
func jsSetupStart(ui *iaUI,title string){
 if !ui.nexasActive||ui.nexasFile==""||ui.busy{return}
 game:=ui.nexasFile
 if p,e:=jsSetupLocate(game,title);e==nil{ui.nexasFile=p;jsTypedStart(ui);return}else if e.Error()=="IA_JAVASCRIPT_PAQUETE_VARIAS_INSTALACIONES"{iaSet(ui.nexasStatus,"Hay varias instalaciones. Selecciona el EXE original de la instalación que deseas traducir.");return}
 q:="Este ejecutable contiene una aplicación empaquetada. No se ha localizado un EXE Electron instalado. ¿Abrir el paquete original para instalarlo o prepararlo normalmente? Cierra el juego al terminar; Servidor buscará su aplicación real y añadirá la IA sin duplicarla ni modificar el paquete."
 yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,uintptr(unsafe.Pointer(iaUTF16(q))),uintptr(unsafe.Pointer(iaUTF16("Servidor · JAVASCRIPT"))),0x24|0x100);if yes!=6{return}
 ui.busy=true;iaRefreshNEXAS(ui);iaSet(ui.nexasStatus,"Abriendo el paquete original. Completa su instalación y cierra el juego...")
 go func(){
  result,out:="IA_JAVASCRIPT_PAQUETE_FALLO",""
  defer func(){if recover()!=nil{result="IA_JAVASCRIPT_PAQUETE_FALLO";out=""};ui.mu.Lock();ui.nexasResult=result;ui.nexasPendingOutput=out;ui.mu.Unlock();iaPostMessage.Call(ui.hwnd,iaWMNEXASDone,0,0)}()
  if again,e:=jsSetupProbe(game);e!=nil||again!=title{result="IA_JAVASCRIPT_PAQUETE_CAMBIADO";return}
  cmd:=exec.Command(game);cmd.Dir=filepath.Dir(game)
  if e:=cmd.Run();e!=nil{result="IA_JAVASCRIPT_PAQUETE_NO_ABIERTO";return}
  // Normal setup may hand off to a short-lived helper. Do not start the
  // renderer automatically, modify its original files, or reinstall it.
  var app string;var e error
  for i:=0;i<20;i++{app,e=jsSetupLocate(game,title);if e==nil{break};if e.Error()=="IA_JAVASCRIPT_PAQUETE_VARIAS_INSTALACIONES"{break};time.Sleep(time.Second)}
  if e!=nil{result=iaSafeInstallCode(e.Error());return}
  out,e=jsTypedInstall(app);if e==nil{result="IA_NATIVA_INSTALADA"}else{result=iaSafeInstallCode(e.Error())}
 }()
}
