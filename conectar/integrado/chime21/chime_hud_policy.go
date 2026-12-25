package main

// Geometry and debounce policy. A real visible non-client caption means
// the game is in a window, even when the client covers most of the monitor.
// Never infer exclusive fullscreen from client coverage alone.
type chimeRect struct{Left,Top,Right,Bottom int32}
const chimePanelW int32=390
const chimePanelH int32=235
const chimePanelMargin int32=8
const chimeBadgeW int32=218
const chimeBadgeH int32=27
const chimeHUDWaitMS int64=1800
type chimeGeometry struct{
 Client chimeRect `json:"client"`
 Frame chimeRect `json:"frame"`
 Monitor chimeRect `json:"monitor"`
 Work chimeRect `json:"work"`
 Title chimeRect `json:"title"`
 Style uint32 `json:"style"`
 ExStyle uint32 `json:"ex_style"`
 DPI uint32 `json:"dpi"`
 TitleVisible bool `json:"title_visible"`
 ClientSource string `json:"client_source"`
 DPIMode string `json:"dpi_mode"`
 PresentationHint string `json:"presentation_hint,omitempty"`
 ExclusiveConfirmed bool `json:"exclusive_confirmed"`
 ShellState uint32 `json:"shell_state,omitempty"`
}
func chimeRectValid(r chimeRect)bool{return r.Right>r.Left&&r.Bottom>r.Top}
func chimeIntersection(a,b chimeRect)chimeRect{return chimeRect{max(a.Left,b.Left),max(a.Top,b.Top),min(a.Right,b.Right),min(a.Bottom,b.Bottom)}}
func chimeCovers(a,b chimeRect,tol int32)bool{return a.Left<=b.Left+tol&&a.Top<=b.Top+tol&&a.Right>=b.Right-tol&&a.Bottom>=b.Bottom-tol}
func chimeCaptionEvidence(g chimeGeometry)bool{
 // GetTitleBarInfo can report an off-screen or hidden title bar. The caller
 // already filters its state, and these coordinates must intersect the monitor.
 if g.TitleVisible&&g.Style&0x00400000!=0&&chimeRectValid(g.Title){
  v:=chimeIntersection(g.Title,g.Monitor)
  if v.Right-v.Left>=64&&v.Bottom-v.Top>=8{return true}
 }
 // Fallback for custom/partial captions: visible measurable non-client
 // area above the client, together with WS_CAPTION/WS_DLGFRAME evidence.
 if g.Style&0x00400000!=0&&chimeRectValid(g.Frame)&&g.Client.Top-g.Frame.Top>=12{
  v:=chimeIntersection(chimeRect{g.Frame.Left,g.Frame.Top,g.Frame.Right,g.Client.Top},g.Monitor)
  if v.Right-v.Left>=64&&v.Bottom-v.Top>=10{return true}
 }
 return false
}
func chimePlacement(g chimeGeometry)(chimeRect,string){
 if !chimeRectValid(g.Client)||!chimeRectValid(g.Frame)||!chimeRectValid(g.Monitor){return chimeRect{},"geometry-unavailable"}
 caption:=chimeCaptionEvidence(g)
 // Full-monitor borderless or exclusive presentation stays protected.
 // A decorated window with a measurable *visible* title bar is not excluded merely
 // because it is maximized, scaled, or nearly fills the desktop.
 mode:="windowed"
 if !caption&&chimeCovers(g.Frame,g.Monitor,8){
  if g.PresentationHint!="Borderless"||g.ExclusiveConfirmed{return chimeRect{},"fullscreen-or-borderless"}
  mode="borderless"
 }
 // Fit to the intersection of real client, real outer window, and monitor.
 // This also guards against a coordinate mismatch or out-of-screen placement.
 v:=chimeIntersection(chimeIntersection(g.Client,g.Frame),g.Monitor)
 if g.TitleVisible&&caption&&chimeRectValid(g.Title){v.Top=max(v.Top,g.Title.Bottom)}
 if v.Right-v.Left<chimePanelW+2*chimePanelMargin||v.Bottom-v.Top<chimePanelH+2*chimePanelMargin{return chimeRect{},"client-too-small"}
 x,y:=v.Right-chimePanelMargin-chimePanelW,v.Top+chimePanelMargin
 return chimeRect{x,y,x+chimePanelW,y+chimePanelH},mode
}
// F10 switches between the persistent compact badge and the expanded
// diagnostics. A key pressed before the window is visible requests expansion.
func chimeHUDRect(full chimeRect,expanded bool)chimeRect{
 if expanded||!chimeRectValid(full){return full}
 return chimeRect{full.Right-chimeBadgeW,full.Top,full.Right,full.Top+chimeBadgeH}
}
func chimeHUDKey(want,visible bool,mode string)bool{
 if (mode=="windowed"||mode=="borderless")&&visible{return !want}
 return true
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
 show:=stable&&(mode=="windowed"||mode=="borderless")&&want
 if !show&&p.shown{p.shown=false;return chimeHUDHide,stable}
 if show&&!p.shown{p.shown=true;p.last=rect;return chimeHUDShow,stable}
 return chimeHUDNone,stable
}
