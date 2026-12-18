//go:build windows && amd64

package main

import (
 "fmt"
 "syscall"
 "path/filepath"
 "time"
 "unsafe"
)

var gdi32=syscall.NewLazyDLL("gdi32.dll")
type rectangle struct{Left,Top,Right,Bottom int32}
type point struct{X,Y int32}
type message struct{Window uintptr;Message uint32;_ uint32;WParam,LParam uintptr;Time uint32;Point point;Private uint32}
type paint struct{DC uintptr;Erase int32;Rect rectangle;Restore,IncUpdate int32;Reserved [32]byte}
type windowClass struct{Size,Style uint32;Proc uintptr;ClassExtra,WindowExtra int32;Instance,Icon,Cursor,Background uintptr;Menu,Class *uint16;IconSmall uintptr}
var badge uintptr
var badgeOwner *debugger
var detail,down bool
var badgeText string
var badgeCallback=syscall.NewCallback(badgeProc)
func badgeProc(h uintptr,m uint32,w,l uintptr)uintptr{
 switch m{
 case 0x84:return ^uintptr(0) // HTTRANSPARENT
 case 0x21:return 3 // MA_NOACTIVATE
 case 0x0f:
  var ps paint
  dc,_,_:=user32.NewProc("BeginPaint").Call(h,uintptr(unsafe.Pointer(&ps)))
  if dc==0{return 0}
  var r rectangle
  user32.NewProc("GetClientRect").Call(h,uintptr(unsafe.Pointer(&r)))
  brush,_,_:=gdi32.NewProc("CreateSolidBrush").Call(0x1f1008)
  user32.NewProc("FillRect").Call(dc,uintptr(unsafe.Pointer(&r)),brush)
  gdi32.NewProc("DeleteObject").Call(brush)
  gdi32.NewProc("SetBkMode").Call(dc,1);gdi32.NewProc("SetTextColor").Call(dc,0xf1f5f9)
  font,_,_:=gdi32.NewProc("GetStockObject").Call(17)
  old,_,_:=gdi32.NewProc("SelectObject").Call(dc,font)
  flags:=uintptr(0x800|1|4|0x20)
  if detail{flags=0x800|0x10;r.Left+=8;r.Top+=8;r.Right-=8;r.Bottom-=8}
  user32.NewProc("DrawTextW").Call(dc,uintptr(unsafe.Pointer(syscall.StringToUTF16Ptr(badgeText))),^uintptr(0),uintptr(unsafe.Pointer(&r)),flags)
  if old!=0{gdi32.NewProc("SelectObject").Call(dc,old)}
  user32.NewProc("EndPaint").Call(h,uintptr(unsafe.Pointer(&ps)));return 0
 }
 v,_,_:=user32.NewProc("DefWindowProcW").Call(h,uintptr(m),w,l);return v
}
func (d *debugger) initBadge(){
 badgeOwner=d
 inst,_,_:=kernel32.NewProc("GetModuleHandleW").Call(0)
 name:=syscall.StringToUTF16Ptr("IAREALLIVEStatus")
 wc:=windowClass{Size:uint32(unsafe.Sizeof(windowClass{})),Proc:badgeCallback,Instance:inst,Class:name}
 if a,_,_:=user32.NewProc("RegisterClassExW").Call(uintptr(unsafe.Pointer(&wc)));a==0{return}
 badge,_,_=user32.NewProc("CreateWindowExW").Call(0x080800a8,uintptr(unsafe.Pointer(name)),uintptr(unsafe.Pointer(name)),0x80000000,0,0,240,32,0,0,inst,0)
 if badge!=0{user32.NewProc("SetLayeredWindowAttributes").Call(badge,0,230,2)}
}
func(d *debugger) closeBadge(){if badge!=0{user32.NewProc("DestroyWindow").Call(badge);badge=0};badgeOwner=nil}
// Measure with the same stock font and wrapping rules as WM_PAINT.
func detailSize(text string, maxWidth,maxHeight int)(int,int){
 dc,_,_:=user32.NewProc("GetDC").Call(badge)
 if dc==0{return min(310,maxWidth),min(128,maxHeight)}
 defer user32.NewProc("ReleaseDC").Call(badge,dc)
 font,_,_:=gdi32.NewProc("GetStockObject").Call(17)
 old,_,_:=gdi32.NewProc("SelectObject").Call(dc,font)
 if old!=0{defer gdi32.NewProc("SelectObject").Call(dc,old)}
 ptr:=syscall.StringToUTF16Ptr(text)
 var r rectangle
 draw:=user32.NewProc("DrawTextW")
 draw.Call(dc,uintptr(unsafe.Pointer(ptr)),^uintptr(0),uintptr(unsafe.Pointer(&r)),0x400|0x800)
 w:=min(int(r.Right-r.Left)+16,maxWidth)
 if w<32{w=32}
 r=rectangle{Right:int32(w-16)}
 draw.Call(dc,uintptr(unsafe.Pointer(ptr)),^uintptr(0),uintptr(unsafe.Pointer(&r)),0x400|0x800|0x10)
 return w,min(int(r.Bottom-r.Top)+16,maxHeight)
}
func(d *debugger) pump(){
 var m message
 for{
  ok,_,_:=user32.NewProc("PeekMessageW").Call(uintptr(unsafe.Pointer(&m)),0,0,0,1)
  if ok==0{break}
  user32.NewProc("TranslateMessage").Call(uintptr(unsafe.Pointer(&m)));user32.NewProc("DispatchMessageW").Call(uintptr(unsafe.Pointer(&m)))
 }

 if badge==0{return}
 if time.Since(d.lastProgress)>500*time.Millisecond{
  readJSON(filepath.Join(d.ipc,"progress.json"),4096,&d.progress);d.lastProgress=time.Now()
 }
 if d.pid==0||!d.status.WindowReady{user32.NewProc("ShowWindow").Call(badge,0);return}
 fg,_,_:=user32.NewProc("GetForegroundWindow").Call();var pid uint32
 if fg!=0{user32.NewProc("GetWindowThreadProcessId").Call(fg,uintptr(unsafe.Pointer(&pid)))}
 k,_,_:=user32.NewProc("GetAsyncKeyState").Call(0x79)
 press:=k&0x8000!=0
 if pid!=d.pid||fg==0{user32.NewProc("ShowWindow").Call(badge,0);down=press;return}
 if press&&!down{detail=!detail};down=press
 var r rectangle;var pt point
 if ok,_,_:=user32.NewProc("GetClientRect").Call(fg,uintptr(unsafe.Pointer(&r)));ok==0||r.Right<300||r.Bottom<180{user32.NewProc("ShowWindow").Call(badge,0);return}
 user32.NewProc("ClientToScreen").Call(fg,uintptr(unsafe.Pointer(&pt)))
 w,h:=250,32
 text:="IA Traductora | REALLIVE | F10"
 if detail{
  s:=d.status
  p:=d.progress
  text=fmt.Sprintf("IA Traductora | REALLIVE | F10\n%s\nEscenas: %d · catalogo: %d\nOPUS: memoria %d · nuevas %d · listas %d\nCapturas: %d · sustituidas: %d · sin sustituir: %d\nNo compatibles: %d · fallos: %d\nOriginales intactos · OPUS local",s.Status,p.Scenes,p.Eligible,p.Cached,p.New,p.Ready,s.Calls,s.Applied,s.Pending,s.Unsupported,s.Failed)
  text+=fmt.Sprintf("\nLargos: %d aplicados · %d listos\nPendientes OPUS: %d · rechazados: %d\nLimite: %d · errores OPUS: %d",s.Expanded,p.ExpandedReady,p.CapturedPending,s.TargetRejected,p.CapacityRejected,p.Errors)
  text+=fmt.Sprintf("\nOpciones: %d/%d · listas %d/%d",s.ChoiceApplied,s.ChoiceCaptured,p.ChoiceReady,p.ChoiceUnique)
  if !s.ChoiceVerified{text+=" · sin verificar"}
  text+=fmt.Sprintf("\nMenu nativo: %d · filtros: %d · activos: %d",s.ChoiceHits,s.ChoiceGuards+s.ChoiceUnknown,s.ChoiceArmVerified)
  if s.ChoiceFallback>0{text+=fmt.Sprintf(" · resguardo %d",s.ChoiceFallback)}
  if s.ExpansionFallback>0{text+=fmt.Sprintf("\nResguardo nativo: %d",s.ExpansionFallback)}
  text+="\nConexion nativa: "+s.AttachState
  switch p.State{
  case "loading","restoring":text+="\nOPUS: cargando en segundo plano"
  case "model-error","worker-error":
   text+="\nOPUS: reintento automatico"
   if p.Reason!=""{text+="\n"+p.Reason}
   if p.LastError!=""{text+="\n"+p.LastError}
  case "exited":text+="\nOPUS: trabajador finalizado"
  }
  w,h=detailSize(text,int(r.Right)-20,int(r.Bottom)-20)
 }
 if w>int(r.Right)-20{w=int(r.Right)-20}

 changed:=text!=badgeText
 badgeText=text
 user32.NewProc("SetWindowPos").Call(badge,^uintptr(0),uintptr(int(pt.X)+int(r.Right)-w-10),uintptr(int(pt.Y)+10),uintptr(w),uintptr(h),0x50)
 if changed{user32.NewProc("InvalidateRect").Call(badge,0,1)}
}
