//go:build windows

package main

import("context";"encoding/binary";"os";"path/filepath";"strings";"sync/atomic";"runtime";"unsafe";"testing";"time")
func TestChimeRealOPUS(t *testing.T){
 worker:=os.Getenv("CHIME_TEST_WORKER")
 if worker==""{t.Skip("real worker is supplied by package build")}
 src,_,e:=chimeOrderedTargets(probeNeutralMO(binary.LittleEndian),map[string]string{"A name":"Thank you for your help.","Keep %d\n%s":"こんにちは。"},true)
 if e!=nil{t.Fatal(e)}
 q,e:=chimeQueueFromMO(src);if e!=nil{t.Fatal(e)}
 dir:=t.TempDir();if e=q.openMemory(dir);e!=nil{t.Fatal(e)}
 ctx,cancel:=context.WithTimeout(context.Background(),180*time.Second);defer cancel()
 var ready atomic.Bool
 if e=chimeRunOPUS(ctx,worker,filepath.Join(dir,"worker-cache"),q,func(){ready.Store(true)});e!=nil{t.Fatal(e)}
 c,targets:=q.snapshot();q.journal.Close()
 if !ready.Load()||c.Rejected!=0||c.Pending!=0||c.New!=2||(!strings.Contains(strings.ToLower(targets["Thank you for your help."]),"graci")&&!strings.Contains(strings.ToLower(targets["Thank you for your help."]),"agrade"))||targets["こんにちは。"]=="こんにちは。"||targets["こんにちは。"]==""{t.Fatal(c,targets)}
 q2,e:=chimeQueueFromMO(src);if e!=nil{t.Fatal(e)};if e=q2.openMemory(dir);e!=nil{t.Fatal(e)};defer q2.journal.Close()
 if c=q2.count();c.Cached!=2||c.Pending!=0{t.Fatal(c)}
 h:=chimeNewHUD(q2,&ready,false);defer h.close()
 until:=time.Now().Add(4*time.Second);for !h.available.Load()&&time.Now().Before(until){time.Sleep(50*time.Millisecond)}
 if !h.available.Load(){t.Fatal("F10 panel native window creation")}
 w:=h.hwnd.Load();if w==0||!h.clickThrough.Load(){t.Fatal("passive HUD creation")}
 style,_,_:=probeUser32.NewProc("GetWindowLongPtrW").Call(w,uintptr(^uint32(19)))
 const want=0x08000000|0x00000080|0x00080000|0x00000020
 if style&want!=want{t.Fatal("HUD input safety flags",style)}
 hit,_,_:=probeUser32.NewProc("SendMessageW").Call(w,0x0084,0,0)
 activate,_,_:=probeUser32.NewProc("SendMessageW").Call(w,0x0021,0,0)
 if hit!=^uintptr(0)||activate!=3{t.Fatal("HUD intercepted mouse",hit,activate)}
 if h.stats().Shows!=0||h.visible.Load(){t.Fatal("HUD showed without a game foreground")}
 // Create a real decorated native window on a DPI-aware thread. Unlike
 // previous tests, measure its frame and actually show the HUD above its
 // client area, then verify the visible position and no activation.
 runtime.LockOSThread();defer runtime.UnlockOSThread()
 dpi,restore:=chimeHUDDPI();defer restore()
 instance,_,_:=probeKernel32.NewProc("GetModuleHandleW").Call(0)
 cls,title:=chimeWide("STATIC"),chimeWide("Neutral window for HUD regression")
 fixture,_,_:=probeUser32.NewProc("CreateWindowExW").Call(0x08000080,uintptr(unsafe.Pointer(cls)),uintptr(unsafe.Pointer(title)),0x10cf0000,20,30,800,600,0,0,instance,0)
 if fixture==0{t.Fatal("native fixture creation")}
 defer probeUser32.NewProc("DestroyWindow").Call(fixture)
 r,mode,g:=chimeGamePlacement(fixture,dpi)
 if mode!="windowed"||!chimeCaptionEvidence(g)||!chimeRectValid(r)||r.Right>g.Client.Right||r.Top<g.Client.Top{t.Fatal("native caption classification",mode,g,r)}
 badge:=chimeHUDRect(r,false)
 if !chimeShowHUD(w,badge){t.Fatal("actual compact native badge placement")}
 var badgeActual chimeRect
 good,_,_:=probeUser32.NewProc("GetWindowRect").Call(w,uintptr(unsafe.Pointer(&badgeActual)))
 badgeVisible,_,_:=probeUser32.NewProc("IsWindowVisible").Call(w)
 if good==0||badgeActual!=badge||badgeVisible==0||!strings.Contains(h.label(),"CHIME | F10"){t.Fatal("compact badge missing",badgeActual,badge)}
 h.show.Store(chimeHUDKey(false,true,"windowed"))
 if !strings.Contains(h.label(),"catálogo local"){t.Fatal("F10 does not expand diagnostics")}
 if !chimeShowHUD(w,r){t.Fatal("actual native HUD placement")}
 t.Log("CHIME21_NATIVE_COMPACT_BADGE_AND_F10_EXPANDED_DIAGNOSTICS_VISIBLE")
 visible,_,_:=probeUser32.NewProc("IsWindowVisible").Call(w)
 fg,_,_:=probeUser32.NewProc("GetForegroundWindow").Call()
 var actual chimeRect
 ok,_,_:=probeUser32.NewProc("GetWindowRect").Call(w,uintptr(unsafe.Pointer(&actual)))
 if visible==0||fg==w||ok==0||actual!=r{t.Fatal("actual native HUD visibility/position/activation",visible,fg,actual,r)}
 probeUser32.NewProc("ShowWindow").Call(w,0)
 // An actual plain popup spanning the monitor must still suppress the HUD.
 m:=g.Monitor
 full,_,_:=probeUser32.NewProc("CreateWindowExW").Call(0x08000080,uintptr(unsafe.Pointer(cls)),uintptr(unsafe.Pointer(title)),0x90000000,uintptr(int64(m.Left)),uintptr(int64(m.Top)),uintptr(m.Right-m.Left),uintptr(m.Bottom-m.Top),0,0,instance,0)
 if full==0{t.Fatal("native fullscreen fixture creation")}
 defer probeUser32.NewProc("DestroyWindow").Call(full)
 if _,mode,geom:=chimeGamePlacement(full,dpi);mode!="fullscreen-or-borderless"{t.Fatal("fullscreen popup must stay protected",mode,geom)}
 br,bmode,bg:=chimeGamePlacement(full,dpi,"Borderless")
 if bg.ExclusiveConfirmed{t.Fatal("neutral borderless fixture unexpectedly has exclusive shell state",bg)}
 if bmode!="borderless"||!chimeShowHUD(w,br){t.Fatal("verified native borderless HUD placement",bmode,bg)}
 visible,_,_=probeUser32.NewProc("IsWindowVisible").Call(w)
 fg,_,_=probeUser32.NewProc("GetForegroundWindow").Call()
 ok,_,_=probeUser32.NewProc("GetWindowRect").Call(w,uintptr(unsafe.Pointer(&actual)))
 if visible==0||fg==w||ok==0||actual!=br{t.Fatal("borderless HUD position/activation",visible,fg,actual,br)}
 probeUser32.NewProc("ShowWindow").Call(w,0)
 t.Log("CHIME21_NATIVE_VERIFIED_BORDERLESS_HUD_ACTUALLY_VISIBLE_NO_ACTIVATION")
 t.Log("CHIME21_NATIVE_WINDOW_CAPTION_HUD_ACTUALLY_VISIBLE_TOP_RIGHT_NO_ACTIVATION_FULLSCREEN_PROTECTED")
 t.Log("CHIME21_HUD_CLICK_THROUGH_NO_ACTIVATION_HIDDEN_WITHOUT_GAME")
 t.Log("CHIME21_REAL_OPUS_EN_JA_ES_MEMORY_AND_NATIVE_PANEL_CREATED")
}
