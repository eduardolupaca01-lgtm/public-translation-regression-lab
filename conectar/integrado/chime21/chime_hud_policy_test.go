package main
import "testing"
func TestChimeHUDRightAndFullscreenGuard(t *testing.T){
 m:=chimeRect{0,0,1920,1080}
 r,mode:=chimePlacement(chimeRect{300,120,1500,900},m,true)
 if mode!="windowed"||r!=(chimeRect{1102,128,1492,363}){t.Fatal(r,mode)}
 r,mode=chimePlacement(chimeRect{-1000,65,2500,800},m,true)
 if mode!="windowed"||r.Right!=1912||r.Top!=73{t.Fatal(r,mode)}
 for _,c:=range []chimeRect{{0,0,1920,1080},{2,4,1918,1076},{-8,-8,1928,1088}}{if _,mode=chimePlacement(c,m,true);mode!="fullscreen-or-borderless"{t.Fatal(c,mode)}}
 if _,mode=chimePlacement(chimeRect{10,10,1000,600},m,false);mode!="windowed"{t.Fatal(mode)}
 if _,mode=chimePlacement(chimeRect{10,10,120,120},m,true);mode!="client-too-small"{t.Fatal(mode)}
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
 // Actual screenshot geometry: inset SDL window with a partial caption mask.
 r,mode:=chimePlacement(chimeRect{43,36,1014,585},chimeRect{0,0,1035,621},false)
 if mode!="windowed"||r.Right!=1006||r.Top!=44{t.Fatal(r,mode)}
 if _,mode=chimePlacement(chimeRect{0,0,1035,621},chimeRect{0,0,1035,621},false);mode!="fullscreen-or-borderless"{t.Fatal(mode)}
}
