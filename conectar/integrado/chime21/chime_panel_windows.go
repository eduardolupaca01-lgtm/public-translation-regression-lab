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
var chimeShell=syscall.NewLazyDLL("shell32.dll").NewProc("SHQueryUserNotificationState")
var chimeGDI=syscall.NewLazyDLL("gdi32.dll")
type chimePoint struct{X,Y int32}
type chimePaint struct{DC uintptr;Erase int32;Rect chimeRect;Restore,IncUpdate int32;Reserved [32]byte}
type chimeMsg struct{Wnd uintptr;Message uint32;WParam,LParam uintptr;Time uint32;Pt chimePoint;Private uint32}
type chimeClass struct{Size,Style uint32;WndProc uintptr;ExtraClass,ExtraWnd int32;Instance,Icon,Cursor,Background uintptr;MenuName,ClassName *uint16;IconSmall uintptr}
type chimePanelStats struct {
 Created bool `json:"created"`
 Visible bool `json:"visible"`
 BadgeVisible bool `json:"badge_visible"`
 PanelVisible bool `json:"panel_visible"`
 Expanded bool `json:"expanded"`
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
 GeometrySamples map[string]chimeGeometry `json:"geometry_samples,omitempty"`
 DPIMode string `json:"dpi_mode"`
}
type chimeHUD struct{
 q *chimeQueue
 presentationHint string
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
 samples map[string]chimeGeometry
 dpiMode atomic.Value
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
 visible,expanded:=h.visible.Load(),h.show.Load()
 h.modesMu.Lock();modes:=make(map[string]int64,len(h.modes));for k,v:=range h.modes{modes[k]=v};samples:=make(map[string]chimeGeometry,len(h.samples));for k,v:=range h.samples{samples[k]=v};h.modesMu.Unlock()
 dpi,_:=h.dpiMode.Load().(string)
 return chimePanelStats{Created:h.available.Load(),Visible:visible,BadgeVisible:visible&&!expanded,PanelVisible:visible&&expanded,Expanded:expanded,Paints:h.paints.Load(),Toggles:h.toggles.Load(),ForegroundChecks:h.foreground.Load(),Shows:h.shows.Load(),FocusChanges:h.focusChanges.Load(),DisplayMode:mode,Position:"top-right",ClickThrough:h.clickThrough.Load(),Requested:h.show.Load(),ShowFailures:h.showFailures.Load(),ModeChecks:modes,GeometrySamples:samples,DPIMode:dpi}
}
var chimeHUDActive *chimeHUD // Only the locked panel thread touches this pointer.
func chimeWide(s string)*uint16{p,_:=syscall.UTF16PtrFromString(s);return p}
func (h *chimeHUD) label()string{
 c:=h.q.count();state:="preparando";if h.ready.Load(){state="ready"};if c.Pending==0{state="cola procesada"}
 if h.preparing.Load(){return fmt.Sprintf("IA Traductora | CHIME V0.12\nOPUS %s · preparación completa\nÍndice %d · En cola %d\nMemoria %d · Nuevas %d\nDiccionario %d · Rechazos %d\nCerrar ventana: guardar y jugar ahora",state,c.Indexed,c.Pending,c.Cached,c.New,c.Dictionary,c.Rejected)}
 if !h.show.Load(){return "IA Traductora | CHIME | F10"}
 return fmt.Sprintf("IA Traductora | CHIME V0.12 | F10\nOPUS %s · catálogo local\nÍndice %d · En cola %d\nMemoria %d · Nuevas %d\nDiccionario %d · Rechazos %d\nEn recursos %d · RAM catálogo %d\nArchivos %d · Imágenes por revisar %d\nF10 / F9 / Ctrl+Mayús+T",state,c.Indexed,c.Pending,c.Cached,c.New,c.Dictionary,c.Rejected,h.applied.Load(),h.live.Load(),h.resourceEntries.Load(),h.imageCandidates.Load())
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
  if !h.preparing.Load()&&!h.show.Load(){r.Left=10;r.Top=5;r.Right+=5}
  text:=chimeWide(h.label());probeUser32.NewProc("DrawTextW").Call(dc,uintptr(unsafe.Pointer(text)),^uintptr(0),uintptr(unsafe.Pointer(&r)),0x10|0x800)
  if old!=0{chimeGDI.NewProc("SelectObject").Call(dc,old)}
  probeUser32.NewProc("EndPaint").Call(w,uintptr(unsafe.Pointer(&p)));runtime.KeepAlive(text);return 0
 }
 n,_,_:=probeUser32.NewProc("DefWindowProcW").Call(w,m,wp,lp);return n
}
func chimeKey(key uintptr)bool{n,_,_:=probeUser32.NewProc("GetAsyncKeyState").Call(key);return n&0x8000!=0}
func chimeNewHUD(q *chimeQueue,ready *atomic.Bool,prep bool,hint ...string)*chimeHUD{
 h:=&chimeHUD{modes:map[string]int64{},samples:map[string]chimeGeometry{},q:q,ready:ready,done:make(chan struct{}),skip:make(chan struct{},1),stopped:make(chan struct{})}
 if len(hint)>0{h.presentationHint=hint[0]}
 h.preparing.Store(prep);h.show.Store(prep);h.displayMode.Store("waiting");go h.run();return h
}
func (h *chimeHUD) run(){
 runtime.LockOSThread();defer runtime.UnlockOSThread();defer close(h.stopped)
 dpi,restore:=chimeHUDDPI();defer restore();h.dpiMode.Store(dpi)
 chimeHUDActive=h;defer func(){chimeHUDActive=nil}()
 instance,_,_:=probeKernel32.NewProc("GetModuleHandleW").Call(0)
 name:=chimeWide("IAChimePurplePanelV12");title:=chimeWide("IA Traductora · CHIME")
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
 var lastDraw chimeRect
 var lastFG uintptr
 var r chimeRect;var mode string;var geometry chimeGeometry;var geometryAt time.Time;var geometryWindow uintptr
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
   if fg!=geometryWindow||geometryAt.IsZero()||time.Since(geometryAt)>=120*time.Millisecond{r,mode,geometry=chimeGamePlacement(fg,dpi,h.presentationHint);geometryWindow=fg;geometryAt=time.Now()}
   if down&&!wasDown&&fg!=0{h.show.Store(chimeHUDKey(h.show.Load(),h.visible.Load(),mode));h.toggles.Add(1)}
   wasDown=down
   h.displayMode.Store(mode)
   h.modesMu.Lock();h.modes[mode]++;if fg!=0{h.samples[mode]=geometry};h.modesMu.Unlock()
   action,stable:=policy.step(time.Since(clock).Milliseconds(),fg,r,mode,true)
   target:=chimeHUDRect(r,h.show.Load())
   h.focusStable.Store(stable)
   switch action{
   case chimeHUDHide:
    probeUser32.NewProc("ShowWindow").Call(w,0);lastDraw=chimeRect{}
   case chimeHUDShow:
    // Only on a transition after 1.8 s of stable window geometry.
    // Never call SetForegroundWindow, SetFocus, BringWindowToTop or move the game.
    ok:=chimeShowHUD(w,target)
    if ok{h.shows.Add(1);lastDraw=target;probeUser32.NewProc("InvalidateRect").Call(w,0,1)}else{h.showFailures.Add(1);h.displayMode.Store("show-failed");policy.shown=false;policy.since=time.Since(clock).Milliseconds()}
   case chimeHUDNone:
    // One resize on an explicit F10 transition: no new geometry debounce,
    // no repeated topmost operations; never steal focus from the game.
    if policy.shown&&lastDraw!=target{
     if chimeShowHUD(w,target){lastDraw=target;probeUser32.NewProc("InvalidateRect").Call(w,0,1)}else{h.showFailures.Add(1);policy.shown=false;policy.since=time.Since(clock).Milliseconds()}
    }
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
type chimeWindowInfo struct{
 Size uint32
 Frame,Client chimeRect
 Style,ExStyle,Status,BorderX,BorderY uint32
 Atom,Version uint16
}
type chimeTitleBarInfo struct{Size uint32;Rect chimeRect;State [6]uint32}
// Set awareness on the dedicated GUI thread, before window creation. Mixing
// virtual and physical coordinates misclassified some real SDL windows as full-screen.
func chimeHUDDPI()(string,func()){
 p:=probeUser32.NewProc("SetThreadDpiAwarenessContext")
 if p.Find()!=nil{return "system-default",func(){}}
 for _,v:=range []struct{context uintptr;label string}{{^uintptr(3),"per-monitor-v2"},{^uintptr(2),"per-monitor"}}{
  prev,_,_:=p.Call(v.context);if prev!=0{return v.label,func(){p.Call(prev)}}
 }
 return "system-default",func(){}
}
func chimeShowHUD(w uintptr,r chimeRect)bool{
 if w==0||!chimeRectValid(r){return false}
 // No focus, no activation, no move of the game; only this HUD.
 ok,_,_:=probeUser32.NewProc("SetWindowPos").Call(w,^uintptr(0),uintptr(int64(r.Left)),uintptr(int64(r.Top)),uintptr(r.Right-r.Left),uintptr(r.Bottom-r.Top),0x10|0x40|0x200)
 if ok==0{return false}
 visible,_,_:=probeUser32.NewProc("IsWindowVisible").Call(w);return visible!=0
}
func chimeGamePlacement(fg uintptr,dpiMode string,hint ...string)(chimeRect,string,chimeGeometry){
 g:=chimeGeometry{DPIMode:dpiMode}
 if fg==0{return chimeRect{},"background",g}
 // WINDOWINFO provides client and outer frame in screen coordinates on the
 // same DPI-aware thread, avoiding a separately mapped client rectangle.
 wi:=chimeWindowInfo{Size:uint32(unsafe.Sizeof(chimeWindowInfo{}))}
 ok,_,_:=probeUser32.NewProc("GetWindowInfo").Call(fg,uintptr(unsafe.Pointer(&wi)))
 if ok!=0&&chimeRectValid(wi.Client)&&chimeRectValid(wi.Frame){
  g.Client,g.Frame,g.Style,g.ExStyle,g.ClientSource=wi.Client,wi.Frame,wi.Style,wi.ExStyle,"window-info"
 }else{
  var frame,r chimeRect
  ok,_,_=probeUser32.NewProc("GetWindowRect").Call(fg,uintptr(unsafe.Pointer(&frame)));if ok==0{return chimeRect{},"geometry-unavailable",g}
  ok,_,_=probeUser32.NewProc("GetClientRect").Call(fg,uintptr(unsafe.Pointer(&r)));if ok==0{return chimeRect{},"geometry-unavailable",g}
  p1,p2:=chimePoint{r.Left,r.Top},chimePoint{r.Right,r.Bottom}
  ok,_,_=probeUser32.NewProc("ClientToScreen").Call(fg,uintptr(unsafe.Pointer(&p1)));if ok==0{return chimeRect{},"geometry-unavailable",g}
  ok,_,_=probeUser32.NewProc("ClientToScreen").Call(fg,uintptr(unsafe.Pointer(&p2)));if ok==0{return chimeRect{},"geometry-unavailable",g}
  style,_,_:=probeUser32.NewProc("GetWindowLongPtrW").Call(fg,uintptr(^uint32(15)))
  ex,_,_:=probeUser32.NewProc("GetWindowLongPtrW").Call(fg,uintptr(^uint32(19)))
  g.Client,g.Frame,g.Style,g.ExStyle,g.ClientSource=chimeRect{p1.X,p1.Y,p2.X,p2.Y},frame,uint32(style),uint32(ex),"client-to-screen"
 }
 monitor,_,_:=probeUser32.NewProc("MonitorFromWindow").Call(fg,2);if monitor==0{return chimeRect{},"geometry-unavailable",g}
 info:=chimeMonitorInfo{Size:uint32(unsafe.Sizeof(chimeMonitorInfo{}))}
 ok,_,_=probeUser32.NewProc("GetMonitorInfoW").Call(monitor,uintptr(unsafe.Pointer(&info)));if ok==0{return chimeRect{},"geometry-unavailable",g}
 g.Monitor,g.Work=info.Monitor,info.Work
 title:=chimeTitleBarInfo{Size:uint32(unsafe.Sizeof(chimeTitleBarInfo{}))}
 ok,_,_=probeUser32.NewProc("GetTitleBarInfo").Call(fg,uintptr(unsafe.Pointer(&title)))
 if ok!=0{g.Title=title.Rect;g.TitleVisible=title.State[0]&(0x8000|0x10000)==0&&chimeRectValid(g.Title)}
 p:=probeUser32.NewProc("GetDpiForWindow");if p.Find()==nil{d,_,_:=p.Call(fg);g.DPI=uint32(d)}
 if len(hint)>0{g.PresentationHint=hint[0]}
 if g.PresentationHint=="Borderless"&&chimeCovers(g.Frame,g.Monitor,8)&&!chimeCaptionEvidence(g)&&chimeShell.Find()==nil{
  // The shell can positively signal exclusive D3D presentation. Never
  // show an external topmost HUD in that state, even with a mode hint.
  var state uint32
  hr,_,_:=chimeShell.Call(uintptr(unsafe.Pointer(&state)));if hr==0{g.ShellState=state;g.ExclusiveConfirmed=state==3}
 }
 r,mode:=chimePlacement(g);return r,mode,g
}
func (h *chimeHUD) close(){close(h.done);<-h.stopped}
