package main

// Pure geometry and debounce policy. The HUD must never compete with an
// exclusive fullscreen surface or repeatedly claim the topmost position.
type chimeRect struct{Left,Top,Right,Bottom int32}
const chimePanelW int32=390
const chimePanelH int32=235
const chimePanelMargin int32=8
const chimeHUDWaitMS int64=1800
func chimePlacement(client,monitor chimeRect,decorated bool)(chimeRect,string){
 if !decorated{return chimeRect{},"fullscreen-or-borderless"}
 if client.Right<=client.Left||client.Bottom<=client.Top||monitor.Right<=monitor.Left||monitor.Bottom<=monitor.Top{return chimeRect{},"geometry-unavailable"}
 // Even a window which reports a title bar can be backing an exclusive
 // presentation surface. Never show a foreign overlay over a full monitor.
 if client.Left<=monitor.Left+8&&client.Top<=monitor.Top+8&&client.Right>=monitor.Right-8&&client.Bottom>=monitor.Bottom-8{return chimeRect{},"fullscreen-or-borderless"}
 x0,y0:=max(client.Left,monitor.Left),max(client.Top,monitor.Top)
 x1,y1:=min(client.Right,monitor.Right),min(client.Bottom,monitor.Bottom)
 if x1-x0<chimePanelW+2*chimePanelMargin||y1-y0<chimePanelH+2*chimePanelMargin{return chimeRect{},"client-too-small"}
 x,y:=x1-chimePanelMargin-chimePanelW,y0+chimePanelMargin
 return chimeRect{x,y,x+chimePanelW,y+chimePanelH},"windowed"
}
type chimeHUDPolicy struct{window uintptr;rect chimeRect;mode string;since int64;shown bool;last chimeRect}
type chimeHUDAction int
const(chimeHUDNone chimeHUDAction=iota;chimeHUDShow;chimeHUDHide)
func(p *chimeHUDPolicy) step(now int64,window uintptr,rect chimeRect,mode string,want bool)(chimeHUDAction,bool){
 if p.window!=window||p.rect!=rect||p.mode!=mode{
  p.window,p.rect,p.mode,p.since=window,rect,mode,now
  if p.shown{p.shown=false;return chimeHUDHide,false}
 }
 stable:=window!=0&&now-p.since>=chimeHUDWaitMS
 show:=stable&&mode=="windowed"&&want
 if !show&&p.shown{p.shown=false;return chimeHUDHide,stable}
 if show&&!p.shown{p.shown=true;p.last=rect;return chimeHUDShow,stable}
 return chimeHUDNone,stable
}
