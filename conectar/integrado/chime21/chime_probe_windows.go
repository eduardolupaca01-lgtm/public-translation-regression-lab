//go:build windows

package main

import (
 "fmt"
 "os"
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
 title,_:=syscall.UTF16PtrFromString("IA Traductora · Chime CFSI · PRUEBA")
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

func main(){
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 if len(os.Args)>1{
  if os.Args[1]=="--version"{return}
  probeError(chimeErr("PROBE_NO_AUTOMATIC_ARGUMENTS"));return
 }
 if probeMessage("Prueba independiente del motor 21. No traduce diálogos todavía.\n\nCierra el juego y su lanzador. Se añadirá exclusivamente 0.cfsi con unas etiquetas españolas para probar la carga.\n\nSi la prueba ya existe, podrás retirarla. ¿Continuar?",0x24)!=6{return}
 if e:=probeGameClosed();e!=nil{probeError(e);return}
 exe,e:=probePick()
 if e!=nil{probeError(e);return};if exe==""{return}
 if e=chimeProbeCheckExe(exe);e!=nil{probeError(e);return}
 root:=filepath.Dir(exe)
 pack,report,e:=chimeProbeFromBase(filepath.Join(root,chimeProbeBase));if e!=nil{probeError(e);return}
 exists,e:=chimeProbeExisting(root,pack);if e!=nil{probeError(e);return}
 if exists{
  if probeMessage("Se encontró exactamente nuestro paquete de prueba 0.cfsi.\n\n¿Quieres retirarlo y volver al catálogo original?",0x24)!=6{return}
  if e=probeGameClosed();e!=nil{probeError(e);return}
  if e=chimeProbeRemove(root,pack);e!=nil{probeError(e);return}
  probeMessage("Prueba retirada. No se modificó el CFSI original.",0x40);return
 }
 text:=fmt.Sprintf("Catálogo verificado: %d entradas. Etiquetas de prueba: %d. Tamaño: %.2f MiB.\n\nSe creará únicamente 0.cfsi. No se abrirá el juego automáticamente. ¿Activar prueba?",report.Entries,report.Changed,float64(report.CandidateBytes)/(1024*1024))
 if probeMessage(text,0x24)!=6{return}
 if e=probeGameClosed();e!=nil{probeError(e);return}
 if e=chimeProbeInstall(root,pack);e!=nil{probeError(e);return}
 probeMessage("Paquete de prueba creado.\n\n1. Abre el juego original en inglés.\n2. Comprueba Opciones, Guardar, Cargar, Atrás y Menú IA (si aparecen en su pantalla).\n3. Envía una captura del juego.\n4. Para revertir, cierra el juego y ejecuta de nuevo esta prueba.\n\nLa presentación real sigue pendiente de confirmar.",0x40)
}
