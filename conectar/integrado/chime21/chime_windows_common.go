//go:build windows

package main

import (
 "fmt"
 "path/filepath"
 "runtime"
 "strings"
 "syscall"
 "unsafe"
)

var probeUser32=syscall.NewLazyDLL("user32.dll")
var probeComdlg32=syscall.NewLazyDLL("comdlg32.dll")
var probeKernel32=syscall.NewLazyDLL("kernel32.dll")

func probeMessage(message string,flags uintptr)uintptr{
 msg,e:=syscall.UTF16PtrFromString(message);if e!=nil{return 0}
 title,_:=syscall.UTF16PtrFromString("IA Traductora | CHIME CFSI")
 result,_,_:=probeUser32.NewProc("MessageBoxW").Call(0,uintptr(unsafe.Pointer(msg)),uintptr(unsafe.Pointer(title)),flags)
 runtime.KeepAlive(msg);runtime.KeepAlive(title);return result
}

type probeDialog struct{
 Size uint32
 Owner,Instance uintptr
 Filter,CustomFilter *uint16
 MaxCustomFilter,FilterIndex uint32
 File *uint16
 MaxFile uint32
 FileTitle *uint16
 MaxFileTitle uint32
 InitialDir,Title *uint16
 Flags uint32
 FileOffset,FileExtension uint16
 DefaultExtension *uint16
 CustomData,Hook,TemplateName,Reserved uintptr
 ReservedInt,FlagsEx uint32
}
func probePick()(string,error){
 buffer:=make([]uint16,32768)
 filter:=append(syscall.StringToUTF16("Re:ZERO (ReZERO-TPT.exe)"),syscall.StringToUTF16("ReZERO-TPT.exe")...)
 filter=append(filter,0)
 title,_:=syscall.UTF16PtrFromString("Selecciona ReZERO-TPT.exe de tu instalación")
 d:=probeDialog{Size:uint32(unsafe.Sizeof(probeDialog{})),Filter:&filter[0],File:&buffer[0],MaxFile:uint32(len(buffer)),Title:title,Flags:0x80000|0x1000|0x800|0x8}
 result,_,_:=probeComdlg32.NewProc("GetOpenFileNameW").Call(uintptr(unsafe.Pointer(&d)))
 runtime.KeepAlive(buffer);runtime.KeepAlive(filter);runtime.KeepAlive(title);runtime.KeepAlive(d)
 if result==0{code,_,_:=probeComdlg32.NewProc("CommDlgExtendedError").Call();if code==0{return "",nil};return "",fmt.Errorf("IA_CHIME_SELECTOR_0x%X",code)}
 return syscall.UTF16ToString(buffer),nil
}

type probeProcessEntry struct{
 Size,Usage,PID uint32
 DefaultHeap uintptr
 ModuleID,Threads,ParentPID uint32
 BasePriority int32
 Flags uint32
 Exe [260]uint16
}
func probeGameClosed()error{
 handle,_,e:=probeKernel32.NewProc("CreateToolhelp32Snapshot").Call(2,0)
 if handle==^uintptr(0){return fmt.Errorf("IA_CHIME_PROCESS_SNAPSHOT: %w",e)}
 defer probeKernel32.NewProc("CloseHandle").Call(handle)
 var p probeProcessEntry;p.Size=uint32(unsafe.Sizeof(p))
 ok,_,e:=probeKernel32.NewProc("Process32FirstW").Call(handle,uintptr(unsafe.Pointer(&p)))
 if ok==0{return fmt.Errorf("IA_CHIME_PROCESS_FIRST: %w",e)}
 for{
  n:=syscall.UTF16ToString(p.Exe[:])
  if strings.EqualFold(n,"ReZERO-TPT.exe")||strings.EqualFold(n,"ReZERO-TPT-Launcher.exe"){return chimeErr("PROBE_GAME_RUNNING")}
  p.Size=uint32(unsafe.Sizeof(p))
  ok,_,e=probeKernel32.NewProc("Process32NextW").Call(handle,uintptr(unsafe.Pointer(&p)))
  if ok==0{if e==syscall.Errno(18){return nil};return fmt.Errorf("IA_CHIME_PROCESS_NEXT: %w",e)}
 }
}

func probeError(e error){
 text:="No se pudo completar la prueba. Los archivos originales no se han sustituido.\n\n"
 if e!=nil{text+=e.Error()}
 probeMessage(text,0x10)
}


func chimeLock(root string)(func(),error){
 name:=chimeSHA([]byte(strings.ToLower(root)))
 p,_:=syscall.UTF16PtrFromString("Local\\IAChimeSession-"+name)
 h,_,e:=probeKernel32.NewProc("CreateMutexW").Call(0,1,uintptr(unsafe.Pointer(p)))
 if h==0{return nil,e}
 if e==syscall.Errno(183){probeKernel32.NewProc("CloseHandle").Call(h);return nil,chimeErr("SESSION_ACTIVE")}
 return func(){probeKernel32.NewProc("ReleaseMutex").Call(h);probeKernel32.NewProc("CloseHandle").Call(h)},nil
}

func chimeDocumentsPath()string{
 // SHGetFolderPath(CSIDL_PERSONAL, SHGFP_TYPE_CURRENT) is also used
 // by this game's verified loader, including redirected Documents.
 var buf [260]uint16
 proc:=syscall.NewLazyDLL("shell32.dll").NewProc("SHGetFolderPathW")
 if proc.Find()!=nil{return ""}
 hr,_,_:=proc.Call(0,5,0,0,uintptr(unsafe.Pointer(&buf[0])))
 if uint32(hr)!=0{return ""}
 path:=syscall.UTF16ToString(buf[:]);if !filepath.IsAbs(path){return ""}
 return path
}
