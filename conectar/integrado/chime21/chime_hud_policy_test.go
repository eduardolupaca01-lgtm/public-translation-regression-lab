package main
import "testing"
func TestChimeHUDRightAndFullscreenGuard(t *testing.T){
 m:=chimeRect{0,0,1920,1080}
 g:=chimeGeometry{Client:chimeRect{300,120,1500,900},Frame:chimeRect{292,92,1508,908},Monitor:m,Style:0x00c00000}
 r,mode:=chimePlacement(g)
 if mode!="windowed"||r!=(chimeRect{1102,128,1492,363}){t.Fatal(r,mode)}
 g.Client=chimeRect{-1000,65,2500,800};g.Frame=chimeRect{-1008,37,2508,808}
 r,mode=chimePlacement(g)
 if mode!="windowed"||r.Right!=1912||r.Top!=73{t.Fatal(r,mode)}
 for _,c:=range []chimeRect{{0,0,1920,1080},{2,4,1918,1076},{-8,-8,1928,1088}}{
  if _,mode=chimePlacement(chimeGeometry{Client:c,Frame:c,Monitor:m});mode!="fullscreen-or-borderless"{t.Fatal(c,mode)}
 }
 if _,mode=chimePlacement(chimeGeometry{Client:chimeRect{10,10,1000,600},Frame:chimeRect{10,10,1000,600},Monitor:m});mode!="windowed"{t.Fatal(mode)}
 if _,mode=chimePlacement(chimeGeometry{Client:chimeRect{10,10,120,120},Frame:chimeRect{10,10,120,120},Monitor:m});mode!="client-too-small"{t.Fatal(mode)}
}
func TestChimeHUDCaptionWinsOverMonitorCoverage(t *testing.T){
 m:=chimeRect{0,0,1920,1080}
 // The reported client can cover nearly the full monitor due to scaling.
 // A real visible title bar is independent evidence of windowed presentation.
 g:=chimeGeometry{Client:chimeRect{-3,3,1923,1080},Frame:chimeRect{-8,-8,1928,1088},Monitor:m,Title:chimeRect{0,0,1920,26},TitleVisible:true,Style:0x00c00000,DPI:144}
 r,mode:=chimePlacement(g)
 if mode!="windowed"||r.Right!=1912{t.Fatal(r,mode)}
 g.TitleVisible=false;g.Title=chimeRect{};g.Style=0
 if _,mode=chimePlacement(g);mode!="fullscreen-or-borderless"{t.Fatal(mode)}
 // A caption style alone is not enough for fullscreen with no visible frame.
 g.Style=0x00c00000;g.Client=g.Frame
 if _,mode=chimePlacement(g);mode!="fullscreen-or-borderless"{t.Fatal(mode)}
 // A real non-client top band is acceptable, including maximized windows.
 g.Client=chimeRect{0,30,1920,1080};g.Frame=chimeRect{-8,-8,1928,1088}
 if r,mode=chimePlacement(g);mode!="windowed"||r.Top!=38{t.Fatal(r,mode)}
 // A title bar above the monitor is not visible evidence.
 g.Client=chimeRect{0,0,1920,1080};g.Frame=chimeRect{-8,-28,1928,1088};g.Title=chimeRect{0,-28,1920,-5};g.TitleVisible=true
 if _,mode=chimePlacement(g);mode!="fullscreen-or-borderless"{t.Fatal(mode)}
}
func TestChimeHUDDoesNotStealFocusDuringTransitions(t *testing.T){
 var p chimeHUDPolicy
 r:=chimeRect{1102,128,1492,363}
 for i:=int64(0);i<2000;i+=40{
  if a,_:=p.step(i,uintptr(1+i%80),r,"windowed",true);a!=chimeHUDNone{t.Fatal("flicker re-show",i,a)}
 }
 if a,_:=p.step(2000,1,r,"windowed",true);a!=chimeHUDNone{t.Fatal(a)}
 if a,_:=p.step(3801,1,r,"windowed",true);a!=chimeHUDShow{t.Fatal(a)}
 for i:=int64(3840);i<5000;i+=40{if a,_:=p.step(i,1,r,"windowed",true);a!=chimeHUDNone{t.Fatal("repeated topmost",a)}}
 if a,_:=p.step(5000,1,chimeRect{},"fullscreen-or-borderless",true);a!=chimeHUDHide{t.Fatal(a)}
 for i:=int64(5040);i<10000;i+=40{if a,_:=p.step(i,1,chimeRect{},"fullscreen-or-borderless",true);a!=chimeHUDNone{t.Fatal("external fullscreen window",a)}}
}
func TestChimeHUDUnseenF10RequestsShow(t *testing.T){
 if !chimeHUDKey(true,false,"windowed")||!chimeHUDKey(false,false,"windowed")||chimeHUDKey(true,true,"windowed")||!chimeHUDKey(false,false,"fullscreen-or-borderless"){t.Fatal("invisible panel toggled off")}
 g:=chimeGeometry{Client:chimeRect{43,36,1014,585},Frame:chimeRect{43,10,1014,585},Monitor:chimeRect{0,0,1035,621},Style:0x00400000}
 r,mode:=chimePlacement(g)
 if mode!="windowed"||r.Right!=1006||r.Top!=44{t.Fatal(r,mode)}
}

func TestChimeVerifiedBorderless(t *testing.T){
 m:=chimeRect{0,0,1920,1080}
 g:=chimeGeometry{Client:m,Frame:m,Monitor:m,PresentationHint:"Borderless"}
 r,mode:=chimePlacement(g)
 if mode!="borderless"||r!=(chimeRect{1522,8,1912,243}){t.Fatal(mode,r)}
 var p chimeHUDPolicy
 if a,_:=p.step(0,1,r,mode,true);a!=chimeHUDNone{t.Fatal(a)}
 if a,_:=p.step(1801,1,r,mode,true);a!=chimeHUDShow{t.Fatal(a)}
 if chimeHUDKey(true,true,mode){t.Fatal("F10 failed to hide")}
 g.ExclusiveConfirmed=true
 r,mode=chimePlacement(g)
 if mode!="fullscreen-or-borderless"{t.Fatal(mode)}
 if a,_:=p.step(2000,1,r,mode,true);a!=chimeHUDHide{t.Fatal(a)}
}

func TestChimePersistentBadgeAndF10(t *testing.T){
 full:=chimeRect{1522,8,1912,243}
 badge:=chimeHUDRect(full,false)
 if badge!=(chimeRect{1694,8,1912,35})||chimeHUDRect(full,true)!=full{t.Fatal(badge,full)}
 if !chimeHUDKey(false,true,"windowed")||chimeHUDKey(true,true,"windowed"){t.Fatal("F10 must expand then collapse the visible badge")}
 if !chimeHUDKey(false,true,"borderless")||chimeHUDKey(true,true,"borderless"){t.Fatal("same F10 behavior in borderless")}
}
