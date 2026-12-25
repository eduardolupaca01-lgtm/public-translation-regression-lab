//go:build windows

package main

import(
 "fmt"
 "runtime"
 "sync/atomic"
 "sync"
 "syscall"
 "time"
 "unsafe"
)
var chimeGDI=syscall.NewLazyDLL("gdi32.dll")
type chimePoint struct{X,Y int32}
type chimePaint struct{DC uintptr;Erase int32;Rect chimeRect;Restore,IncUpdate int32;Reserved [32]byte}
type chimeMsg struct{Wnd uintptr;Message uint32;WParam,LParam uintptr;Time uint32;Pt chimePoint;Private uint32}
type chimeClass struct{Size,Style uint32;WndProc uintptr;ExtraClass,ExtraWnd int32;Instance,Icon,Cursor,Background uintptr;MenuName,ClassName *uint16;IconSmall uintptr}
type chimePanelStats struct {
 Created bool `json:"created"`
 Visible bool `json:"visible"`
 Paints int64 `json:"paints"`
 Toggles int64 `json:"toggles"`
 ForegroundChecks int64 `json:"foreground_checks"`
 Shows int64 `json:"shows"`
 FocusChanges int64 `json:"focus_changes"`
 DisplayMode string `json:"display_mode"`
 Position string `json:"position"`
 ClickThrough bool `json:"click_through"`
 Requested bool `json:"requested"`
 ShowFailures int64 `json:"show_failures"`
 ModeChecks map[string]int64 `json:"mode_checks"`
}
type chimeHUD struct{
 q *chimeQueue
 pid atomic.Uint32
 applied atomic.Int64
 live atomic.Int64
 resourceEntries atomic.Int64
 imageCandidates atomic.Int64
 visible atomic.Bool
 paints,toggles,foreground,shows,focusChanges atomic.Int64
 showFailures atomic.Int64
 modesMu sync.Mutex
 modes map[string]int64
 hwnd atomic.Uintptr
 focusStable atomic.Bool
 clickThrough atomic.Bool
 displayMode atomic.Value
 ready *atomic.Bool
 show atomic.Bool
 available atomic.Bool
 preparing atomic.Bool
 next atomic.Bool
 done chan struct{}
 skip chan struct{}
 stopped chan struct{}
 font uintptr
}
func (h *chimeHUD) stats()chimePanelStats{
 mode,_:=h.displayMode.Load().(string)
 h.modesMu.Lock();modes:=make(map[string]int64,len(h.modes));for k,v:=range h.modes{modes[k]=v};h.modesMu.Unlock()
 return chimePanelStats{Created:h.available.Load(),Visible:h.visible.Load(),Paints:h.paints.Load(),Toggles:h.toggles.Load(),ForegroundChecks:h.foreground.Load(),Shows:h.shows.Load(),FocusChanges:h.focusChanges.Load(),DisplayMode:mode,Position:"top-right",ClickThrough:h.clickThrough.Load(),Requested:h.show.Load(),ShowFailures:h.showFailures.Load(),ModeChecks:modes}
}
var chimeHUDActive *chimeHUD // Only the locked panel thread touches this pointer.
func chimeWide(s string)*uint16{p,_:=syscall.UTF16PtrFromString(s);return p}
func (h *chimeHUD) label()string{
 c:=h.q.count();state:="preparando";if h.ready.Load(){state="ready"};if c.Pending==0{state="cola procesada"}
 if h.preparing.Load(){return fmt.Sprintf("IA Traductora | CHIME V0.8\nOPUS %s · preparación completa\nÍndice %d · En cola %d\nMemoria %d · Nuevas %d\nDiccionario %d · Rechazos %d\nCerrar ventana: guardar y jugar ahora",state,c.Indexed,c.Pending,c.Cached,c.New,c.Dictionary,c.Rejected)}
 return fmt.Sprintf("IA Traductora | CHIME V0.8 | F10\nOPUS %s · catálogo local\nÍndice %d · En cola %d\nMemoria %d · Nuevas %d\nDiccionario %d · Rechazos %d\nEn recursos %d · RAM catálogo %d\nArchivos %d · Imágenes por revisar %d\nF10 / F9 / Ctrl+Mayús+T",state,c.Indexed,c.Pending,c.Cached,c.New,c.Dictionary,c.Rejected,h.applied.Load(),h.live.Load(),h.resourceEntries.Load(),h.imageCandidates.Load())
}
func chimeWndProc(w,m,wp,lp uintptr)uintptr{
 h:=chimeHUDActive
 switch m{
 case 0x0084: // WM_NCHITTEST; layered transparent window passes clicks through.
  if h!=nil&&!h.preparing.Load(){return ^uintptr(0)}
 case 0x0021: // WM_MOUSEACTIVATE
  if h!=nil&&!h.preparing.Load(){return 3}
 case 0x0010: // WM_CLOSE
  if h!=nil&&h.preparing.Load(){select{case h.skip<-struct{}{}:default:}}else if h!=nil{h.show.Store(false)}
  probeUser32.NewProc("ShowWindow").Call(w,0);return 0
 case 0x0014:return 1 // WM_ERASEBKGND
 case 0x000F: // WM_PAINT
  if h==nil{break}
  var p chimePaint
  dc,_,_:=probeUser32.NewProc("BeginPaint").Call(w,uintptr(unsafe.Pointer(&p)))
  if dc==0{return 0};h.paints.Add(1)
  var r chimeRect;probeUser32.NewProc("GetClientRect").Call(w,uintptr(unsafe.Pointer(&r)))
  brush,_,_:=chimeGDI.NewProc("CreateSolidBrush").Call(0x2b1925)
  probeUser32.NewProc("FillRect").Call(dc,uintptr(unsafe.Pointer(&r)),brush);chimeGDI.NewProc("DeleteObject").Call(brush)
  bar:=r;bar.Right=5;brush,_,_=chimeGDI.NewProc("CreateSolidBrush").Call(0xc86b9d)
  probeUser32.NewProc("FillRect").Call(dc,uintptr(unsafe.Pointer(&bar)),brush);chimeGDI.NewProc("DeleteObject").Call(brush)
  chimeGDI.NewProc("SetBkMode").Call(dc,1);chimeGDI.NewProc("SetTextColor").Call(dc,0xf5e7ef)
  var old uintptr;if h.font!=0{old,_,_=chimeGDI.NewProc("SelectObject").Call(dc,h.font)}
  r.Left+=14;r.Top+=9;r.Right-=10
  text:=chimeWide(h.label());probeUser32.NewProc("DrawTextW").Call(dc,uintptr(unsafe.Pointer(text)),^uintptr(0),uintptr(unsafe.Pointer(&r)),0x10|0x800)
  if old!=0{chimeGDI.NewProc("SelectObject").Call(dc,old)}
  probeUser32.NewProc("EndPaint").Call(w,uintptr(unsafe.Pointer(&p)));runtime.KeepAlive(text);return 0
 }
 n,_,_:=probeUser32.NewProc("DefWindowProcW").Call(w,m,wp,lp);return n
}
func chimeKey(key uintptr)bool{n,_,_:=probeUser32.NewProc("GetAsyncKeyState").Call(key);return n&0x8000!=0}
func chimeNewHUD(q *chimeQueue,ready *atomic.Bool,prep bool)*chimeHUD{
 h:=&chimeHUD{modes:map[string]int64{},q:q,ready:ready,done:make(chan struct{}),skip:make(chan struct{},1),stopped:make(chan struct{})}
 h.preparing.Store(prep);h.show.Store(true);h.displayMode.Store("waiting");go h.run();return h
}
func (h *chimeHUD) run(){
 runtime.LockOSThread();defer runtime.UnlockOSThread();defer close(h.stopped)
 chimeHUDActive=h;defer func(){chimeHUDActive=nil}()
 instance,_,_:=probeKernel32.NewProc("GetModuleHandleW").Call(0)
 name:=chimeWide("IAChimePurplePanelV08");title:=chimeWide("IA Traductora · CHIME")
 c:=chimeClass{Size:uint32(unsafe.Sizeof(chimeClass{})),WndProc:syscall.NewCallback(chimeWndProc),Instance:instance,ClassName:name}
 registered,_,_:=probeUser32.NewProc("RegisterClassExW").Call(uintptr(unsafe.Pointer(&c)))
 if registered==0{return}
 defer probeUser32.NewProc("UnregisterClassW").Call(uintptr(unsafe.Pointer(name)),instance)
 // Popup uses its own native GDI panel, never a separate translation box.
 style:=uintptr(0x80000000);ex:=uintptr(0x08000000|0x00000080|0x00080000|0x00000020)
 if h.preparing.Load(){style=0x00c80000;ex=0x00000008}
 w,_,_:=probeUser32.NewProc("CreateWindowExW").Call(ex,uintptr(unsafe.Pointer(name)),uintptr(unsafe.Pointer(title)),style,40,40,390,235,0,0,instance,0)
 if w==0{return};defer probeUser32.NewProc("DestroyWindow").Call(w)
 h.hwnd.Store(w);defer h.hwnd.Store(0)
 if !h.preparing.Load(){
  ok,_,_:=probeUser32.NewProc("SetLayeredWindowAttributes").Call(w,0,244,2)
  if ok==0{h.displayMode.Store("layered-unavailable");return}
  h.clickThrough.Store(true)
 }
 face:=chimeWide("Segoe UI")
 font,_,_:=chimeGDI.NewProc("CreateFontW").Call(uintptr(^uint32(15)),0,0,0,400,0,0,0,1,0,0,4,0,uintptr(unsafe.Pointer(face)))
 h.font=font;if font!=0{defer chimeGDI.NewProc("DeleteObject").Call(font)}
 h.available.Store(true);defer h.available.Store(false)
 if h.preparing.Load(){probeUser32.NewProc("ShowWindow").Call(w,5)}
 wasDown:=false;lastPaint:=time.Time{};defer h.visible.Store(false);defer h.focusStable.Store(false)
 var policy chimeHUDPolicy
 var lastFG uintptr
 clock:=time.Now()
 for{
  select{case <-h.done:return;default:}
  var m chimeMsg
  for{n,_,_:=probeUser32.NewProc("PeekMessageW").Call(uintptr(unsafe.Pointer(&m)),0,0,0,1);if n==0{break};probeUser32.NewProc("TranslateMessage").Call(uintptr(unsafe.Pointer(&m)));probeUser32.NewProc("DispatchMessageW").Call(uintptr(unsafe.Pointer(&m)))}
  if !h.preparing.Load(){
   fg:=chimeGameForeground(h.pid.Load())
   h.foreground.Add(1)
   if fg!=lastFG{h.focusChanges.Add(1);lastFG=fg}
   down:=chimeKey(0x79)||chimeKey(0x78)||(chimeKey(0x11)&&chimeKey(0x10)&&chimeKey(0x54))
   r,mode:=chimeGamePlacement(fg)
   if down&&!wasDown&&fg!=0{h.show.Store(chimeHUDKey(h.show.Load(),h.visible.Load(),mode));h.toggles.Add(1)}
   wasDown=down
   h.displayMode.Store(mode)
   h.modesMu.Lock();h.modes[mode]++;h.modesMu.Unlock()
   action,stable:=policy.step(time.Since(clock).Milliseconds(),fg,r,mode,h.show.Load())
   h.focusStable.Store(stable)
   switch action{
   case chimeHUDHide:
    probeUser32.NewProc("ShowWindow").Call(w,0)
   case chimeHUDShow:
    // Only on a transition after 1.8 s of stable, decorated window geometry.
    // Never call SetForegroundWindow, SetFocus, BringWindowToTop or move the game.
    ok,_,_:=probeUser32.NewProc("SetWindowPos").Call(w,^uintptr(0),uintptr(int64(r.Left)),uintptr(int64(r.Top)),uintptr(r.Right-r.Left),uintptr(r.Bottom-r.Top),0x10|0x40|0x200)
    if ok!=0{h.shows.Add(1)}else{h.showFailures.Add(1);h.displayMode.Store("show-failed");policy.shown=false;policy.since=time.Since(clock).Milliseconds()}
   }
   actual,_,_:=probeUser32.NewProc("IsWindowVisible").Call(w);h.visible.Store(actual!=0)
  }
  if (h.preparing.Load()||h.visible.Load())&&time.Since(lastPaint)>400*time.Millisecond{probeUser32.NewProc("InvalidateRect").Call(w,0,1);lastPaint=time.Now()}
  time.Sleep(40*time.Millisecond)
 }
}
func chimeGameForeground(pid uint32)uintptr{
 if pid==0{return 0}
 fg,_,_:=probeUser32.NewProc("GetForegroundWindow").Call();if fg==0{return 0}
 var owner uint32;probeUser32.NewProc("GetWindowThreadProcessId").Call(fg,uintptr(unsafe.Pointer(&owner)))
 if owner!=pid{return 0}
 root,_,_:=probeUser32.NewProc("GetAncestor").Call(fg,2);if root==0{root=fg}
 var rootPID uint32;probeUser32.NewProc("GetWindowThreadProcessId").Call(root,uintptr(unsafe.Pointer(&rootPID)));if rootPID!=pid{return 0}
 iconic,_,_:=probeUser32.NewProc("IsIconic").Call(root);visible,_,_:=probeUser32.NewProc("IsWindowVisible").Call(root)
 if iconic!=0||visible==0{return 0};return root
}
type chimeMonitorInfo struct{Size uint32;Monitor,Work chimeRect;Flags uint32}
func chimeGamePlacement(fg uintptr)(chimeRect,string){
 if fg==0{return chimeRect{},"background"}
 var r chimeRect;ok,_,_:=probeUser32.NewProc("GetClientRect").Call(fg,uintptr(unsafe.Pointer(&r)));if ok==0{return chimeRect{},"geometry-unavailable"}
 p1,p2:=chimePoint{r.Left,r.Top},chimePoint{r.Right,r.Bottom}
 ok,_,_=probeUser32.NewProc("ClientToScreen").Call(fg,uintptr(unsafe.Pointer(&p1)));if ok==0{return chimeRect{},"geometry-unavailable"}
 ok,_,_=probeUser32.NewProc("ClientToScreen").Call(fg,uintptr(unsafe.Pointer(&p2)));if ok==0{return chimeRect{},"geometry-unavailable"}
 monitor,_,_:=probeUser32.NewProc("MonitorFromWindow").Call(fg,2);if monitor==0{return chimeRect{},"geometry-unavailable"}
 info:=chimeMonitorInfo{Size:uint32(unsafe.Sizeof(chimeMonitorInfo{}))}
 ok,_,_=probeUser32.NewProc("GetMonitorInfoW").Call(monitor,uintptr(unsafe.Pointer(&info)));if ok==0{return chimeRect{},"geometry-unavailable"}
 style,_,_:=probeUser32.NewProc("GetWindowLongPtrW").Call(fg,uintptr(^uint32(15)))
 return chimePlacement(chimeRect{p1.X,p1.Y,p2.X,p2.Y},info.Monitor,style&0x00c00000==0x00c00000)
}
func (h *chimeHUD) close(){close(h.done);<-h.stopped}
