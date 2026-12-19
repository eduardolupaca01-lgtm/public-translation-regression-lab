//go:build windows && amd64
package main

import (
 "syscall"
 "unsafe"
)
var gdi=syscall.NewLazyDLL("gdi32.dll")
type rect struct{Left,Top,Right,Bottom int32}
type point struct{X,Y int32}
type msg struct{Window uintptr;Message uint32;_ uint32;WParam,LParam uintptr;Time uint32;Point point;Private uint32}
type paint struct{DC uintptr;Erase int32;Rect rect;Restore,IncUpdate int32;Reserved [32]byte}
type windowClass struct{Size,Style uint32;Proc uintptr;ClassExtra,WindowExtra int32;Instance,Icon,Cursor,Background uintptr;Menu,Class *uint16;IconSmall uintptr}
type surface struct{hwnd uintptr;text string;font int;pad int}
type overlay struct{badge,subtitle surface;detail,down bool;detailText string}
var surfaces=map[uintptr]*surface{}
var overlayProc=syscall.NewCallback(surfaceProc)
func fontAt(px int)uintptr{
 h,_,_:=gdi.NewProc("CreateFontW").Call(uintptr(-px),0,0,0,400,0,0,0,1,0,0,5,0,uintptr(unsafe.Pointer(syscall.StringToUTF16Ptr("Segoe UI"))))
 return h
}
func drawText(dc uintptr,text string,r *rect,flags uintptr) {
 u32.NewProc("DrawTextW").Call(dc,uintptr(unsafe.Pointer(syscall.StringToUTF16Ptr(text))),^uintptr(0),uintptr(unsafe.Pointer(r)),flags)
}
func measure(dc uintptr,text string,width,font int)(int,int){
 f:=fontAt(font);if f==0{return 0,0}
 old,_,_:=gdi.NewProc("SelectObject").Call(dc,f)
 r:=rect{Right:int32(width)}
 drawText(dc,text,&r,0x400|0x800|0x10)
 if old!=0{gdi.NewProc("SelectObject").Call(dc,old)};gdi.NewProc("DeleteObject").Call(f)
 return int(r.Right-r.Left),int(r.Bottom-r.Top)
}
func surfaceProc(h uintptr,m uint32,w,l uintptr)uintptr{
 s:=surfaces[h]
 switch m{
 case 0x84:return ^uintptr(0)
 case 0x21:return 3
 case 0x14:return 1
 case 0xf:
  var ps paint
  dc,_,_:=u32.NewProc("BeginPaint").Call(h,uintptr(unsafe.Pointer(&ps)))
  if dc!=0{
   var r rect;u32.NewProc("GetClientRect").Call(h,uintptr(unsafe.Pointer(&r)))
   brush,_,_:=gdi.NewProc("CreateSolidBrush").Call(0x24201d)
   u32.NewProc("FillRect").Call(dc,uintptr(unsafe.Pointer(&r)),brush);gdi.NewProc("DeleteObject").Call(brush)
   if s!=nil&&s.text!=""{
    p:=int32(s.pad);r.Left+=p;r.Top+=p;r.Right-=p;r.Bottom-=p
    gdi.NewProc("SetBkMode").Call(dc,1);gdi.NewProc("SetTextColor").Call(dc,0xf9f7f4)
    font:=fontAt(s.font);old,_,_:=gdi.NewProc("SelectObject").Call(dc,font)
    drawText(dc,s.text,&r,0x800|0x10)
    if old!=0{gdi.NewProc("SelectObject").Call(dc,old)};if font!=0{gdi.NewProc("DeleteObject").Call(font)}
   }
   u32.NewProc("EndPaint").Call(h,uintptr(unsafe.Pointer(&ps)))
  };return 0
 }
 v,_,_:=u32.NewProc("DefWindowProcW").Call(h,uintptr(m),w,l);return v
}
func newOverlay()*overlay{
 o:=&overlay{}
 inst,_,_:=k32.NewProc("GetModuleHandleW").Call(0)
 name:=syscall.StringToUTF16Ptr("IANEXASLiveOverlay")
 wc:=windowClass{Size:uint32(unsafe.Sizeof(windowClass{})),Proc:overlayProc,Instance:inst,Class:name}
 a,_,_:=u32.NewProc("RegisterClassExW").Call(uintptr(unsafe.Pointer(&wc)));if a==0{return o}
 for _,s:=range []*surface{&o.badge,&o.subtitle}{
  s.hwnd,_,_=u32.NewProc("CreateWindowExW").Call(0x080800a8,uintptr(unsafe.Pointer(name)),uintptr(unsafe.Pointer(name)),0x80000000,0,0,240,32,0,0,inst,0)
  if s.hwnd!=0{surfaces[s.hwnd]=s;u32.NewProc("SetLayeredWindowAttributes").Call(s.hwnd,0,255,2)}
 }
 return o
}
func(s *surface) hide(){if s.hwnd!=0{u32.NewProc("ShowWindow").Call(s.hwnd,0)}}
func(s *surface) show(x,y,w,h int,text string,font,pad int){
 if s.hwnd==0{return};changed:=text!=s.text||font!=s.font||pad!=s.pad;s.text=text;s.font=font;s.pad=pad
 u32.NewProc("SetWindowPos").Call(s.hwnd,^uintptr(0),uintptr(x),uintptr(y),uintptr(w),uintptr(h),0x50)
 if changed{u32.NewProc("InvalidateRect").Call(s.hwnd,0,1)}
}
func(o *overlay)close(){for _,s:=range []*surface{&o.badge,&o.subtitle}{if s.hwnd!=0{u32.NewProc("DestroyWindow").Call(s.hwnd);delete(surfaces,s.hwnd)}}}
func(o *overlay)pump(){var m msg;for{ok,_,_:=u32.NewProc("PeekMessageW").Call(uintptr(unsafe.Pointer(&m)),0,0,0,1);if ok==0{return};u32.NewProc("TranslateMessage").Call(uintptr(unsafe.Pointer(&m)));u32.NewProc("DispatchMessageW").Call(uintptr(unsafe.Pointer(&m)))}}
func(o *overlay)update(pid uint32,translation string){
 fg,_,_:=u32.NewProc("GetForegroundWindow").Call();var owner uint32
 if fg!=0{u32.NewProc("GetWindowThreadProcessId").Call(fg,uintptr(unsafe.Pointer(&owner)))}
 key,_,_:=u32.NewProc("GetAsyncKeyState").Call(0x79);pressed:=key&0x8000!=0
 if fg==0||owner!=pid{o.badge.hide();o.subtitle.hide();o.down=pressed;return}
 if pressed&&!o.down{o.detail=!o.detail};o.down=pressed
 var r rect;var p point
 ok,_,_:=u32.NewProc("GetClientRect").Call(fg,uintptr(unsafe.Pointer(&r)))
 if ok==0||r.Right<320||r.Bottom<240{o.badge.hide();o.subtitle.hide();return}
 ok,_,_=u32.NewProc("ClientToScreen").Call(fg,uintptr(unsafe.Pointer(&p)));if ok==0{return}
 W,H,X,Y:=int(r.Right),int(r.Bottom),int(p.X),int(p.Y)
 dc,_,_:=u32.NewProc("GetDC").Call(fg);if dc==0{return};defer u32.NewProc("ReleaseDC").Call(fg,dc)
 text:="IA Traductora | NEXAS | F10";w:=min(258,W-20);font:=14
 if o.detail{text=o.detailText;w=min(338,W-20)}
 _,h:=measure(dc,text,w-16,font);h+=16
 if h<H-20{o.badge.show(X+W-w-10,Y+10,w,h,text,font,8)}else{o.badge.hide()}
 if translation==""{o.subtitle.hide();return}
 // Cover the verified game's original dialogue region, never the bottom controls.
 x:=W*19/100;w=W*76/100;bottom:=H*94/100;top:=H*78/100
 pad:=max(8,W/100)
 for font=max(16,min(28,W*23/800));font>=max(13,W*15/800);font--{
  tw,th:=measure(dc,translation,w-2*pad,font)
  if tw>w-2*pad||th<=0{continue}
  // Always cover the original 2-line field; expand up for longer Spanish.
  h=max(bottom-top,th+2*pad);if h>H*32/100{continue}
  o.subtitle.show(X+x,Y+bottom-h,w,h,translation,font,pad);return
 }
 o.subtitle.hide()
}
