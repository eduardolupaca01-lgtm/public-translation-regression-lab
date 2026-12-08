package main

// A game copy may have any folder or launcher basename. Read only PE
// headers and bounded launcher bytes; never start a selected executable.
// A complete hybrid resource profile is still mandatory in hybridTarget.
import (
 "bytes"
 "encoding/binary"
 "os"
 "path/filepath"
 "strings"
)

func hybridPEMachine(file string,wantDLL bool)(uint16,bool){
 if !ordinary(file)||!vxaceCloneOrdinaryPath(file){return 0,false}
 f,e:=os.Open(file);if e!=nil{return 0,false};defer f.Close()
 st,e:=f.Stat();if e!=nil||!st.Mode().IsRegular()||st.Size()<512{return 0,false}
 var dos [64]byte
 if _,e=f.ReadAt(dos[:],0);e!=nil||string(dos[:2])!="MZ"{return 0,false}
 at:=int64(binary.LittleEndian.Uint32(dos[60:]))
 if at<64||at>1<<20||at+24>st.Size(){return 0,false}
 var header [24]byte
 if _,e=f.ReadAt(header[:],at);e!=nil||string(header[:4])!="PE\x00\x00"{return 0,false}
 machine:=binary.LittleEndian.Uint16(header[4:6])
 sections:=int64(binary.LittleEndian.Uint16(header[6:8]))
 optSize:=int64(binary.LittleEndian.Uint16(header[20:22]))
 flags:=binary.LittleEndian.Uint16(header[22:24])
 if sections<1||sections>96||optSize<96||optSize>4096||at+24+optSize+sections*40>st.Size()||
    flags&0x0002==0||(flags&0x2000!=0)!=wantDLL{return 0,false}
 var opt [64]byte
 if _,e=f.ReadAt(opt[:],at+24);e!=nil{return 0,false}
 magic:=binary.LittleEndian.Uint16(opt[:2])
 switch machine{
 case 0x014c:if magic!=0x10b{return 0,false}
 case 0x8664:if magic!=0x20b||optSize<112{return 0,false}
 default:return 0,false
 }
 entry:=binary.LittleEndian.Uint32(opt[16:20])
 sizeOfImage:=binary.LittleEndian.Uint32(opt[56:60])
 if sizeOfImage==0||(!wantDLL&&(entry==0||entry>=sizeOfImage)){return 0,false}
 return machine,true
}
func hybridWideASCII(s string)[]byte{
 b:=make([]byte,0,2*len(s))
 for i:=0;i<len(s);i++{b=append(b,s[i],0)}
 return b
}
func hybridNWMarker(raw []byte)bool{
 // Chromium/NW launchers may load nw.dll dynamically rather than
 // through an import table. The loader's literal or its original PE
 // filename is evidence independent of the user's renamed EXE.
 for i,c:=range raw{if c>='A'&&c<='Z'{raw[i]=c+('a'-'A')}}
 if bytes.Contains(raw,[]byte("nw.dll\x00"))||bytes.Contains(raw,hybridWideASCII("nw.dll\x00")){return true}
 key:=hybridWideASCII("originalfilename\x00")
 value:=hybridWideASCII("nw.exe\x00")
 for {
  at:=bytes.Index(raw,key);if at<0{return false}
  tail:=raw[at+len(key):]
  // VS_VERSIONINFO String values are DWORD aligned.
  for padding:=0;padding<=2;padding+=2{
   if len(tail)>=padding&&bytes.Equal(tail[:padding],make([]byte,padding))&&bytes.HasPrefix(tail[padding:],value){return true}
  }
  raw=tail
 }
}
func hybridMainLauncher(exe,root string)bool{
 if !strings.EqualFold(filepath.Dir(exe),root)||!strings.EqualFold(filepath.Ext(exe),".exe"){return false}
 name:=strings.ToLower(filepath.Base(exe))
 switch name{
 case "crashpad_handler.exe","chrome_crashpad_handler.exe","notification_helper.exe","elevation_service.exe","chromedriver.exe","nacl64.exe","nacl32.exe","nacl_helper.exe","setup.exe","uninstall.exe","servidor.exe","iatraductora.exe","jugar-ia.exe":
  return false
 }
 if strings.HasPrefix(name,"unins")&&strings.HasSuffix(name,".exe"){return false}
 machine,ok:=hybridPEMachine(exe,false);if !ok{return false}
 runtime,ok:=hybridPEMachine(filepath.Join(root,"nw.dll"),true);if !ok||runtime!=machine{return false}
 raw,e:=hybridRead(exe,32<<20)
 return e==nil&&hybridNWMarker(raw)
}
