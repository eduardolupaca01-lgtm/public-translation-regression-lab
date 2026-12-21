package unityra

import (
 "archive/zip"
 "bytes"
 "debug/pe"
 "encoding/binary"
 "errors"
 "io"
 "os"
 "path/filepath"
 "strings"
)

// Read only PE import/export metadata. Never execute the selected file, recurse
// through native DLLs, rewrite the EXE, or install two proxies simultaneously.
func peDirectory(f *pe.File,index int)(pe.DataDirectory,uint64){
 switch h:=f.OptionalHeader.(type){
 case *pe.OptionalHeader32:if uint32(index)<h.NumberOfRvaAndSizes{return h.DataDirectory[index],uint64(h.ImageBase)}
 case *pe.OptionalHeader64:if uint32(index)<h.NumberOfRvaAndSizes{return h.DataDirectory[index],h.ImageBase}
 }
 return pe.DataDirectory{},0
}
func peRange(r io.ReaderAt,f *pe.File,rva uint32,n uint32)([]byte,error){
 if n==0||n>65536{return nil,errors.New("PE_METADATA_LIMIT")}
 for _,s:=range f.Sections{
  if rva<s.VirtualAddress{continue}
  rel:=uint64(rva)-uint64(s.VirtualAddress)
  if rel+uint64(n)>uint64(s.Size){continue}
  b:=make([]byte,n);_,e:=r.ReadAt(b,int64(uint64(s.Offset)+rel));return b,e
 }
 return nil,errors.New("PE_METADATA_RANGE")
}
func peString(r io.ReaderAt,f *pe.File,rva uint32)(string,error){
 var b []byte
 for i:=uint32(0);i<260;i++{
  if uint64(rva)+uint64(i)>0xffffffff{return "",errors.New("PE_METADATA_RANGE")}
  v,e:=peRange(r,f,rva+i,1);if e!=nil{return "",e}
  if v[0]==0{if len(b)==0{return "",errors.New("PE_METADATA_STRING")};return string(b),nil}
  if v[0]<32||v[0]>126{return "",errors.New("PE_METADATA_STRING")}
  b=append(b,v[0])
 }
 return "",errors.New("PE_METADATA_STRING")
}
func importedProxyNames(file string)(map[string]bool,error){
 st,e:=safeStat(file);if e!=nil||!st.Mode().IsRegular(){return nil,errors.New("PE_METADATA_FILE")}
 r,e:=os.Open(file);if e!=nil{return nil,e};defer r.Close()
 now,e:=r.Stat();if e!=nil||!os.SameFile(st,now){return nil,errors.New("PE_METADATA_CHANGED")}
 f,e:=pe.NewFile(r);if e!=nil{return nil,e}
 found:=map[string]bool{}
 for _,index:=range []int{1,13}{
  d,base:=peDirectory(f,index)
  if d.VirtualAddress==0&&d.Size==0{continue}
  step:=uint32(20);if index==13{step=32}
  if d.VirtualAddress==0||d.Size<step||d.Size>65536{return nil,errors.New("PE_IMPORT_DIRECTORY")}
  terminated:=false
  for at:=uint32(0);at+step<=d.Size;at+=step{
   if uint64(d.VirtualAddress)+uint64(at)>0xffffffff{return nil,errors.New("PE_METADATA_RANGE")}
   b,e:=peRange(r,f,d.VirtualAddress+at,step);if e!=nil{return nil,e}
   if bytes.Equal(b,make([]byte,step)){terminated=true;break}
   offset:=12;if index==13{offset=4}
   name:=binary.LittleEndian.Uint32(b[offset:])
   if index==13&&binary.LittleEndian.Uint32(b)&1==0{
    if uint64(name)<base||uint64(name)-base>0xffffffff{return nil,errors.New("PE_DELAY_IMPORT")}
    name=uint32(uint64(name)-base)
   }
   dll,e:=peString(r,f,name);if e!=nil{return nil,e}
   low:=strings.ToLower(dll);if low=="winhttp.dll"||low=="version.dll"{found[low]=true}
  }
  if !terminated{return nil,errors.New("PE_IMPORT_TERMINATOR")}
 }
 return found,nil
}
func versionProxyExports(raw []byte)bool{
 r:=bytes.NewReader(raw);f,e:=pe.NewFile(r);if e!=nil{return false}
 d,_:=peDirectory(f,0);if d.VirtualAddress==0{return false}
 b,e:=peRange(r,f,d.VirtualAddress,40);if e!=nil{return false}
 count:=binary.LittleEndian.Uint32(b[24:]);names:=binary.LittleEndian.Uint32(b[32:])
 if count==0||count>4096{return false}
 table,e:=peRange(r,f,names,count*4);if e!=nil{return false}
 seen:=map[string]bool{}
 for i:=uint32(0);i<count;i++{
  name,e:=peString(r,f,binary.LittleEndian.Uint32(table[4*i:]));if e!=nil{return false}
  seen[name]=true
 }
 return seen["GetFileVersionInfoW"]&&seen["GetFileVersionInfoSizeW"]&&seen["VerQueryValueW"]
}
func activationName(a *AdapterPackage)string{
 if a==nil{return ""}
 for _,v:=range a.files{if v.Name=="winhttp.dll"||v.Name=="version.dll"{return v.Name}}
 return ""
}
func chooseActivation(exe string)string{
 found:=map[string]bool{}
 for _,p:=range []string{exe,filepath.Join(filepath.Dir(exe),"UnityPlayer.dll")}{
  if p!=exe&&!isRegular(p){continue}
  names,e:=importedProxyNames(p);if e!=nil{return "winhttp.dll"} // unknown is not permission to guess
  for name:=range names{found[name]=true}
 }
 // Prefer the early VERSION import on 32-bit players when present. In
 // particular WinHTTP can already be loaded from System32 at startup.
 // The x64 default stays unchanged.
 if found["version.dll"]&&(!found["winhttp.dll"]||architecture(exe)=="x86"){return "version.dll"}
 return "winhttp.dll"
}
func bindActivation(exe string,a *AdapterPackage)(*AdapterPackage,error){
 if a==nil{return nil,errors.New("ADAPTER_NOT_AVAILABLE")}
 if a.pin.Backend!="Mono"{return a,nil}
 want:="winhttp.dll"
 stage:=stagePath(filepath.Dir(exe))
 if _,e:=os.Lstat(stage);e==nil{
  receipt,e:=readReceipt(stage);if e!=nil{return nil,e}
  count:=0
  for _,v:=range receipt.Files{if v.Name=="winhttp.dll"||v.Name=="version.dll"{want=v.Name;count++}}
  if count!=1{return nil,errors.New("ACTIVATION_RECEIPT_INVALID")}
 }else if os.IsNotExist(e){want=chooseActivation(exe)}else{return nil,e}
 return bindActivationName(a,want)
}
func bindActivationName(a *AdapterPackage,want string)(*AdapterPackage,error){
 current:=activationName(a);if want==current{return a,nil}
 if current!="winhttp.dll"{return nil,errors.New("ACTIVATION_SOURCE_INVALID")}
 raw,e:=a.read(current);if e!=nil{return nil,e}
 if want!="version.dll"||!versionProxyExports(raw){return nil,errors.New("ACTIVATION_PROXY_UNSUPPORTED")}
 // Same pinned bytes, exact recorded filename change; no new DLL or signature bypass.
 b:=*a;b.files=append([]adapterFile(nil),a.files...)
 b.entries=make(map[string]*zip.File,len(a.entries))
 for k,v:=range a.entries{b.entries[k]=v}
 b.entries[want]=b.entries[current];delete(b.entries,current)
 count:=0
 for i:=range b.files{if b.files[i].Name==current{b.files[i].Name=want;count++}}
 if count!=1||b.files[len(b.files)-1].Name!=want{return nil,errors.New("ACTIVATION_ORDER_INVALID")}
 return &b,nil
}
func ActivationSummary(exe string,a *AdapterPackage)string{
 b,e:=bindActivation(exe,a);if e!=nil{return "[UNITY_RA_ACTIVATION_UNAVAILABLE] "+SafeDeploymentError(e)}
 return "[UNITY_RA_ACTIVATION_PROXY] "+activationName(b)
}
