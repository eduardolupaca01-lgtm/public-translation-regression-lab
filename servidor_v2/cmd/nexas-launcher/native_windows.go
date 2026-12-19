//go:build windows && amd64
package main

import (
 "bytes"
 "encoding/binary"
 "errors"
 "fmt"
 "path/filepath"
 "strings"
 "syscall"
 "unsafe"
)
const (
 dbgContinue=0x00010002
 dbgNotHandled=0x80010001
)
type debugEvent struct{Code,PID,TID,_ uint32;Data [160]byte}
// WOW64_CONTEXT, documented x86 ABI, CONTEXT_CONTROL|CONTEXT_INTEGER.
type wowContext struct{
 Flags uint32
 Dr0,Dr1,Dr2,Dr3,Dr6,Dr7 uint32
 FloatSave [112]byte
 SegGs,SegFs,SegEs,SegDs uint32
 Edi,Esi,Ebx,Edx,Ecx,Eax uint32
 Ebp,Eip,SegCs,Eflags,Esp,SegSs uint32
 Extended [512]byte
}
type nativeDebug struct{
 pi syscall.ProcessInformation
 read memoryReader
 sites map[uintptr][]byte
 modules map[string]uintptr
 slots map[uint32]uintptr
 active map[uint32]bool
 wide uintptr
 attemptedWide bool
 applied int
 ready bool
 initialBP bool
}
func lastErr(msg string,err error)error{return fmt.Errorf("%s: %v",msg,err)}
func startNative(game,root string)(*nativeDebug,error){
 app:=syscall.StringToUTF16Ptr(game);cmd:=syscall.StringToUTF16Ptr("\""+game+"\"")
 var si syscall.StartupInfo;si.Cb=uint32(unsafe.Sizeof(si));var pi syscall.ProcessInformation
 if e:=syscall.CreateProcess(app,cmd,nil,nil,false,0x2,nil,syscall.StringToUTF16Ptr(root),&si,&pi);e!=nil{return nil,e}
 d:=&nativeDebug{pi:pi,sites:map[uintptr][]byte{},modules:map[string]uintptr{},slots:map[uint32]uintptr{},active:map[uint32]bool{}}
 d.read=processMemory(uintptr(pi.Process))
 // No orphaned breakpoint if the launcher is externally terminated.
 // Default DebugSetProcessKillOnExit(TRUE) is intentional for this owned child.
 return d,nil
}
func(d *nativeDebug)close(){syscall.CloseHandle(d.pi.Thread);syscall.CloseHandle(d.pi.Process)}
func(d *nativeDebug)write(addr uintptr,b []byte)bool{
 if len(b)==0||addr<0x10000||addr+uintptr(len(b))>0x100000000{return false}
 var done uintptr
 ok,_,_:=k32.NewProc("WriteProcessMemory").Call(uintptr(d.pi.Process),addr,uintptr(unsafe.Pointer(&b[0])),uintptr(len(b)),uintptr(unsafe.Pointer(&done)))
 return ok!=0&&done==uintptr(len(b))
}
func(d *nativeDebug)patch(addr uintptr,b []byte)bool{
 var old uint32
 proc:=uintptr(d.pi.Process)
 ok,_,_:=k32.NewProc("VirtualProtectEx").Call(proc,addr,uintptr(len(b)),0x40,uintptr(unsafe.Pointer(&old)));if ok==0{return false}
 success:=d.write(addr,b)
 k32.NewProc("FlushInstructionCache").Call(proc,addr,uintptr(len(b)))
 var restore uint32;ok,_,_ = k32.NewProc("VirtualProtectEx").Call(proc,addr,uintptr(len(b)),uintptr(old),uintptr(unsafe.Pointer(&restore)))
 return success&&ok!=0
}
func(d *nativeDebug)install(base uintptr)bool{
 if base!=0x400000||!attached(d.read){return false}
 for addr,sig:=range nativeSignatures{b,ok:=d.read(addr,len(sig));if !ok||!bytes.Equal(b,sig){return false}}
 for addr,sig:=range nativeSignatures{
  if !d.patch(addr,[]byte{0xcc}){d.patch(addr,sig[:1]);for addr,sig:=range d.sites{d.patch(addr,sig[:1])};d.sites=map[uintptr][]byte{};return false}
  d.sites[addr]=sig
 }
 d.ready=true;return true
}
func(d *nativeDebug)putString(tid uint32,raw []byte)(uintptr,bool){
 addr:=d.slots[tid]
 if addr==0{
  addr,_,_=k32.NewProc("VirtualAllocEx").Call(uintptr(d.pi.Process),0,4096,0x3000,4)
  if addr==0||addr>0xffffffff-4096{return 0,false};d.slots[tid]=addr
 }
 b,ok:=nativeString(uint32(addr),raw);if !ok||!d.write(addr,b){return 0,false};return addr,true
}
func(d *nativeDebug)context(tid uint32)(uintptr,wowContext,error){
 h,_,e:=k32.NewProc("OpenThread").Call(0x1a,0,uintptr(tid))
 c:=wowContext{Flags:0x10003};if h==0{return 0,c,lastErr("OpenThread",e)}
 ok,_,e:=k32.NewProc("Wow64GetThreadContext").Call(h,uintptr(unsafe.Pointer(&c)))
 if ok==0{k32.NewProc("CloseHandle").Call(h);return 0,c,lastErr("Wow64GetThreadContext",e)};return h,c,nil
}
func(d *nativeDebug)emulateCall(c *wowContext,target,next uint32)bool{
 if target<0x10000||c.Esp<0x10004{return false}
 if !d.write(uintptr(c.Esp-4),u32bytes(next)){return false}
 c.Esp-=4;c.Eip=target;return true
}
func(d *nativeDebug)read32(addr uintptr)(uint32,bool){return read32(d.read,addr)}
func(d *nativeDebug)isActive(p uint32)bool{
 if !d.active[p]{return false};vt,ok:=d.read32(uintptr(p));return ok&&vt==dialogueVtable
}
// Resolve the actual 32-bit GDI export in the child, including PE forwarded exports.
// No DLL is injected or installed. The original ANSI call is used for all other glyphs.
func(d *nativeDebug)module(file uintptr,base uintptr){
 if file==0||file==^uintptr(0)||base==0{return}
 buf:=make([]uint16,32768)
 n,_,_:=k32.NewProc("GetFinalPathNameByHandleW").Call(file,uintptr(unsafe.Pointer(&buf[0])),uintptr(len(buf)),0)
 if n>0&&n<uintptr(len(buf)){d.modules[strings.ToLower(filepath.Base(syscall.UTF16ToString(buf[:n])))]=base}
}
func(d *nativeDebug)cString(addr uintptr,limit int)string{
 var b []byte
 for len(b)<limit{
  n:=min(32,limit-len(b));n=min(n,4096-int((addr+uintptr(len(b)))&4095))
  v,ok:=d.read(addr+uintptr(len(b)),n);if !ok{return ""}
  if at:=bytes.IndexByte(v,0);at>=0{return string(append(b,v[:at]...))}
  b=append(b,v...)
 };return ""
}
func(d *nativeDebug)export(module,name string,depth int)uintptr{
 if depth>3{return 0};base:=d.modules[strings.ToLower(module)];if base==0{return 0}
 mz,ok:=d.read(base,64);if !ok||string(mz[:2])!="MZ"{return 0}
 off:=word(mz[60:]);if off>1<<20{return 0}
 p,ok:=d.read(base+uintptr(off),128);if !ok||string(p[:4])!="PE\x00\x00"||binary.LittleEndian.Uint16(p[24:])!=0x10b{return 0}
 rva,size:=word(p[120:]),word(p[124:]);if rva==0||size<40||size>1<<24{return 0}
 exp,ok:=d.read(base+uintptr(rva),40);if !ok{return 0}
 funcs,names:=word(exp[20:]),word(exp[24:]);if funcs==0||names>65536{return 0}
 ft,nt,ot:=word(exp[28:]),word(exp[32:]),word(exp[36:])
 for i:=uint32(0);i<names;i++{n,ok:=d.read32(base+uintptr(nt+i*4));if !ok{return 0}
  if d.cString(base+uintptr(n),128)!=name{continue}
  ord,ok:=d.read(base+uintptr(ot+i*2),2);if !ok{return 0};o:=uint32(binary.LittleEndian.Uint16(ord));if o>=funcs{return 0}
  addr,ok:=d.read32(base+uintptr(ft+o*4));if !ok||addr==0{return 0}
  if addr>=rva&&addr-rva<size{f:=d.cString(base+uintptr(addr),128);j:=strings.LastIndex(f,".");if j<1||strings.HasPrefix(f[j+1:],"#"){return 0};return d.export(f[:j]+".dll",f[j+1:],depth+1)}
  return base+uintptr(addr)
 }
 return 0
}
func(d *nativeDebug)hook(e debugEvent,addr uintptr,translate func([]byte,bool)[]byte)error{
 h,c,err:=d.context(e.TID);if err!=nil{return err};defer k32.NewProc("CloseHandle").Call(h)
 // We emulate only the exact verified instruction; no single-step window/race.
 if c.Eip!=uint32(addr+1)&&c.Eip!=uint32(addr){return errors.New("IA_NEXAS_CONTEXT")}
 switch addr{
 case nativeCopy:
  delete(d.active,c.Esi)
  ptr,ok:=d.read32(uintptr(c.Esp))
  if ok { if raw,ok:=readNativeString(d.read,uintptr(ptr));ok{
   if !d.attemptedWide&&d.modules["gdi32.dll"]!=0{d.attemptedWide=true;d.wide=d.export("gdi32.dll","GetGlyphOutlineW",0)}
   if out:=translate(raw,d.wide!=0);len(out)>0{
    if slot,ok:=d.putString(e.TID,out);ok&&d.write(uintptr(c.Esp),u32bytes(uint32(slot))){d.active[c.Esi]=true;d.applied++}
   }
  }}
  if !d.emulateCall(&c,nativeCopyTarget,uint32(addr+5)){return errors.New("IA_NEXAS_COPY")}
 case nativeAdvance:
  p:=uintptr(c.Ebp)
  cursor,ok:=d.read32(p+0x19c);if !ok{return errors.New("IA_NEXAS_CURSOR")}
  advance:=int32(c.Eax)
  if d.isActive(c.Ebp){
   base,bok:=d.read32(p+0xa0);gp,gok:=d.read32(p+0x118);ch,cok:=d.read(uintptr(c.Esi),1);right,rok:=d.read32(uintptr(gp)+0x12c)
   if bok&&gok&&cok&&rok{
    nominal:=advance
    advance=glyphAdvance(int32(cursor),int32(base),int32(right),advance,ch[0]==' ')
    if ch[0]==' '{
     width,wok:=d.read32(p+0x198);tail,tok:=d.read(uintptr(c.Esi)+1,64)
     if wok&&tok{advance=wordWrapAdvance(int32(cursor)-int32(base),int32(width),advance,nominal,tail)}
    }
   }
  }
  if !d.write(p+0x19c,u32bytes(cursor+uint32(advance))){return errors.New("IA_NEXAS_AVANCE")}
  // Next original instruction is CMP, so no flag from ADD is consumed.
  c.Eip=uint32(addr+6)
 case glyphMeasure,glyphDraw:
  target,ok:=d.read32(0x53e014);if !ok{return errors.New("IA_NEXAS_GDI")}
  parent,ok:=d.read32(uintptr(c.Ebx)+0x100)
  if ok&&d.wide!=0&&d.isActive(parent){
   ch,ok:=d.read32(uintptr(c.Esp+4));if u,yes:=glyphUnicode(ch);ok&&yes&&d.write(uintptr(c.Esp+4),u32bytes(u)){target=uint32(d.wide)}
  }
  if !d.emulateCall(&c,target,uint32(addr+6)){return errors.New("IA_NEXAS_GLYPH")}
 default:return errors.New("IA_NEXAS_SITE")
 }
 ok,_,e2:=k32.NewProc("Wow64SetThreadContext").Call(h,uintptr(unsafe.Pointer(&c)));if ok==0{return lastErr("Wow64SetThreadContext",e2)}
 return nil
}
func(d *nativeDebug)step(translate func([]byte,bool)[]byte)(bool,error){
 var e debugEvent
 ok,_,er:=k32.NewProc("WaitForDebugEvent").Call(uintptr(unsafe.Pointer(&e)),25)
 if ok==0{if er==syscall.Errno(121)||er==syscall.Errno(258){return false,nil};return false,lastErr("WaitForDebugEvent",er)}
 status:=uintptr(dbgContinue);exited:=false;var hookErr error
 switch e.Code{
 case 1:
  code:=word(e.Data[:]);addr:=uintptr(binary.LittleEndian.Uint64(e.Data[16:]))
  status=dbgNotHandled
  if code==0x80000003||code==0x4000001f{
   if _,ok:=d.sites[addr];!ok&&addr>0&&code==0x4000001f{if _,yes:=d.sites[addr-1];yes{addr--}}
   if _,ok:=d.sites[addr];ok{hookErr=d.hook(e,addr,translate);status=dbgContinue
   }else if !d.initialBP{d.initialBP=true;status=dbgContinue
   }else if code==0x4000001f{status=dbgContinue}
  }
 case 3:
  file:=uintptr(binary.LittleEndian.Uint64(e.Data[:]))
  base:=uintptr(binary.LittleEndian.Uint64(e.Data[24:]))
  if file!=0{k32.NewProc("CloseHandle").Call(file)}
  d.install(base)
 case 4:
  if p:=d.slots[e.TID];p!=0{k32.NewProc("VirtualFreeEx").Call(uintptr(d.pi.Process),p,0,0x8000)};delete(d.slots,e.TID)
 case 5:exited=true
 case 6:
  file:=uintptr(binary.LittleEndian.Uint64(e.Data[:]))
  base:=uintptr(binary.LittleEndian.Uint64(e.Data[8:]))
  d.module(file,base);if file!=0{k32.NewProc("CloseHandle").Call(file)}
 }
 if hookErr!=nil{
  // A stopped process with an unhandled custom breakpoint must never continue
  // at a corrupted instruction or remain frozen. End only our verified child.
  k32.NewProc("TerminateProcess").Call(uintptr(d.pi.Process),1)
 }
 ok,_,er=k32.NewProc("ContinueDebugEvent").Call(uintptr(e.PID),uintptr(e.TID),status)
 if ok==0&&!exited{return false,lastErr("ContinueDebugEvent",er)}
 return exited,hookErr
}
