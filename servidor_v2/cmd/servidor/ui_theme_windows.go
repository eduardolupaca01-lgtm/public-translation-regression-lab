//go:build windows

package main

// Win32 visual layer for Servidor RPG. No WebView, no second window, no app
// credentials or neural engine paths are used by the rendering code.
import (
    "runtime"
    "syscall"
    "unsafe"
)

const (
    iaWMSetFont=0x0030
    iaTransparent=1
    iaDTCenter=1
    iaDTVCenter=4
    iaDTSingleLine=0x20
)
type iaRect struct{ Left,Top,Right,Bottom int32 }
type iaPaintStruct struct{
    HDC uintptr
    Erase int32
    Rect iaRect
    Restore int32
    IncUpdate int32
    Reserved [32]byte
}
type iaDrawItemStruct struct{
    ControlType uint32
    ControlID uint32
    ItemID uint32
    ItemAction uint32
    ItemState uint32
    ItemWindow uintptr
    Device uintptr
    Rectangle iaRect
    ItemData uintptr
}
var (
    iaGdi=syscall.NewLazyDLL("gdi32.dll")
    iaBeginPaint=iaUser32.NewProc("BeginPaint")
    iaEndPaint=iaUser32.NewProc("EndPaint")
    iaFillRect=iaUser32.NewProc("FillRect")
    iaDrawText=iaUser32.NewProc("DrawTextW")
        iaSendMessage=iaUser32.NewProc("SendMessageW")
    iaGetClientRect=iaUser32.NewProc("GetClientRect")
    iaSetBkMode=iaGdi.NewProc("SetBkMode")
    iaSetTextColor=iaGdi.NewProc("SetTextColor")
    iaCreateBrush=iaGdi.NewProc("CreateSolidBrush")
    iaDeleteObject=iaGdi.NewProc("DeleteObject")
    iaCreateFontProc=iaGdi.NewProc("CreateFontW")
    iaGetCurrentProcess=iaKernel32.NewProc("GetCurrentProcess")
    iaReadProcessMemory=iaKernel32.NewProc("ReadProcessMemory")
    iaThemeBrushSide uintptr
    iaThemeBrushHeader uintptr
    iaThemeBrushPanel uintptr
    iaThemeBrushWhite uintptr
    iaThemeBrushStatus uintptr
    iaThemeFontNormal uintptr
    iaThemeFontBold uintptr
    iaThemeFontTitle uintptr
    iaThemeFontButton uintptr
    iaThemeFontSection uintptr
)
func iaRGB(red,green,blue uint32)uintptr{return uintptr(red|(green<<8)|(blue<<16))}
func iaBrush(rgb uintptr)uintptr{
    b,_,_:=iaCreateBrush.Call(rgb)
    return b
}
func iaFont(size,weight int32)uintptr{
    height:=-size
    family:=syscall.StringToUTF16Ptr("Segoe UI")
    handle,_,_:=iaCreateFontProc.Call(
        uintptr(height),0,0,0,uintptr(weight),0,0,0,1,0,0,5,0,
        uintptr(unsafe.Pointer(family)))
    runtime.KeepAlive(family)
    return handle
}
func iaThemeInit(){
    iaThemeBrushHeader=iaBrush(iaRGB(5,22,48))
    iaThemeBrushSide=iaBrush(iaRGB(7,29,59))
    iaThemeBrushPanel=iaBrush(iaRGB(245,248,254))
    iaThemeBrushWhite=iaBrush(iaRGB(255,255,255))
    iaThemeBrushStatus=iaBrush(iaRGB(222,236,255))
    iaThemeFontNormal=iaFont(17,400)
    iaThemeFontBold=iaFont(18,700)
    iaThemeFontTitle=iaFont(33,700)
    iaThemeFontSection=iaFont(24,700)
    iaThemeFontButton=iaFont(18,700)
}
func iaThemeDestroy(){
    for _,obj:=range []uintptr{
        iaThemeBrushHeader,iaThemeBrushSide,iaThemeBrushPanel,iaThemeBrushWhite,
        iaThemeBrushStatus,iaThemeFontNormal,iaThemeFontBold,iaThemeFontTitle,
        iaThemeFontButton,iaThemeFontSection,
    }{
        if obj!=0{iaDeleteObject.Call(obj)}
    }
}
func iaNavigationCaption(id int) (string, bool) {
    switch id {
    case iaCmdMenuRenpy: return "REN'PY", true
    case iaCmdMenuRPG: return "RPG", true
    case iaCmdMenuWEB: return "WEB", true
    case iaCmdMenuGodot: return "GODOT", true
    case iaCmdMenuUnity: return "UNITY", true
    case iaCmdMenuFlash: return "FLASH", true
    case iaCmdMenuSRPG: return "SRPG", true
    case iaCmdMenuSiglus: return "SIGLUS", true
    case iaCmdMenuVisualNovel: return "VISUAL NOVEL", true
    case iaCmdMenuBGI: return "BGI", true
    case iaCmdMenuCat: return "CATSYSTEM2", true
    case iaCmdMenuQLIE: return "QLIE", true
    case iaCmdMenuMAGES: return "MAGES", true
    case iaCmdMenuREALLIVE: return "REALLIVE", true
    case iaCmdMenuTYRANO: return "TYRANO", true
    case iaCmdMenuNEXAS: return "NEXAS", true
    case iaCmdMenuSoftpal: return "SOFTPAL", true
    case iaCmdMenuMore: return "+", true
    default: return "", false
    }
}

func iaNavigationActive(id int, ui *iaUI) bool {
    if ui==nil{return false}
    switch id {
    case iaCmdMenuRenpy: return ui.renpyActive
    case iaCmdMenuRPG:
        return !ui.webActive&&!ui.renpyActive&&!ui.godotActive&&!ui.unityRAActive&&!ui.flashActive&&!ui.srpgActive&&!ui.siglusActive&&!ui.visualNovelActive&&!ui.bgiActive&&!ui.softpalActive&&!ui.catActive&&!ui.qlieActive&&!ui.magesActive&&!ui.realliveActive&&!ui.tyranoActive&&!ui.nexasActive
    case iaCmdMenuWEB: return ui.webActive
    case iaCmdMenuGodot: return ui.godotActive
    case iaCmdMenuUnity: return ui.unityRAActive
    case iaCmdMenuFlash: return ui.flashActive
    case iaCmdMenuSRPG: return ui.srpgActive
    case iaCmdMenuSiglus: return ui.siglusActive
    case iaCmdMenuVisualNovel: return ui.visualNovelActive
    case iaCmdMenuBGI: return ui.bgiActive
    case iaCmdMenuCat: return ui.catActive
    case iaCmdMenuQLIE: return ui.qlieActive
    case iaCmdMenuMAGES: return ui.magesActive
    case iaCmdMenuREALLIVE: return ui.realliveActive
    case iaCmdMenuTYRANO: return ui.tyranoActive
    case iaCmdMenuNEXAS: return ui.nexasActive
    case iaCmdMenuSoftpal: return ui.softpalActive
    default: return false
    }
}


func iaApplyControlFont(window uintptr,klass string,id int,title string){
    var font=iaThemeFontNormal
    if id==iaCmdGodotBrowse||id==iaCmdGodotInstall||id==iaCmdGodotRecover||id==iaCmdGodotStatus||id==iaCmdGodotPrepare||id==iaCmdGodotPlay||id==iaCmdRenpyBrowse||id==iaCmdRenpyInstall||id==iaCmdRenpyRecover||id==iaCmdRenpyStatus||id==iaCmdWebBrowse||id==iaCmdWebInstall||id==iaCmdBrowse||id==iaCmdInstall||id==iaCmdClone||id==iaCmdJSONCopy||id==iaCmdClose||id==iaCmdCopy||iaIsUnityRAButton(id)||iaIsFlashButton(id)||iaIsSRPGButton(id)||(id>=iaCmdSiglusBrowse&&id<=iaCmdSiglusRestore)||iaIsVisualNovelButton(id)||(id>=iaCmdMenuRenpy&&id<=iaCmdMenuMore)||id==iaCmdMenuBGI||iaIsBGIButton(id)||id==iaCmdMenuSoftpal||id==iaCmdMenuCat||id==iaCmdMenuQLIE||id==iaCmdMenuMAGES||id==iaCmdMenuREALLIVE||id==iaCmdMenuTYRANO||id==iaCmdMenuNEXAS||iaIsCatButton(id)||iaIsQLIEButton(id)||iaIsMAGESButton(id)||iaIsREALLIVEButton(id)||iaIsTYRANOButton(id)||iaIsNEXASButton(id)||(id>=iaCmdSoftpalBrowse&&id<=iaCmdSoftpalRestore){
        font=iaThemeFontButton
    }
    if klass=="STATIC"&&font!=0{
        font=iaThemeFontBold
        if title=="Servidor"||title=="Servidor FLASH RA16"{font=iaThemeFontTitle}
        if title=="RPG"||title=="REN'PY"||title=="UNITY"||title=="FLASH"||title=="SRPG"||title=="SIGLUS"||title=="VISUAL NOVEL"||title=="BGI"||title=="SOFTPAL"||title=="CATSYSTEM2"||title=="QLIE"||title=="MAGES"||title=="REALLIVE"||title=="TYRANO"||title=="NEXAS"{font=iaThemeFontSection}
        if title=="Listo para instalar el traductor."||title=="Listo para seleccionar un juego WEB."{font=iaThemeFontNormal}
    }
    if font!=0{iaSendMessage.Call(window,iaWMSetFont,font,1)}
}
func iaRectFill(hdc uintptr,r iaRect,brush uintptr){
    iaFillRect.Call(hdc,uintptr(unsafe.Pointer(&r)),brush)
}
func iaPaintWindow(hwnd uintptr){
    var ps iaPaintStruct
    hdc,_,_:=iaBeginPaint.Call(hwnd,uintptr(unsafe.Pointer(&ps)))
    if hdc==0{return}
    defer iaEndPaint.Call(hwnd,uintptr(unsafe.Pointer(&ps)))
    var bounds iaRect
    iaGetClientRect.Call(hwnd,uintptr(unsafe.Pointer(&bounds)))
    iaRectFill(hdc,bounds,iaThemeBrushPanel)
    iaRectFill(hdc,iaRect{Left:0,Top:0,Right:bounds.Right,Bottom:105},iaThemeBrushHeader)
    iaRectFill(hdc,iaRect{Left:0,Top:105,Right:380,Bottom:bounds.Bottom},iaThemeBrushSide)
    accent:=iaBrush(iaRGB(0,102,233))
    if accent!=0{
        iaRectFill(hdc,iaRect{Left:380,Top:105,Right:bounds.Right,Bottom:110},accent)
        iaDeleteObject.Call(accent)
    }
    iaRectFill(hdc,iaRect{Left:398,Top:115,Right:bounds.Right-22,Bottom:bounds.Bottom-8},iaThemeBrushWhite)
    iaRectFill(hdc,iaRect{Left:395,Top:660,Right:bounds.Right-36,Bottom:704},iaThemeBrushStatus)
}

func iaColorControl(device,window uintptr)uintptr{
    ui:=&iaCurrentUI
    iaSetBkMode.Call(device,iaTransparent)
    if window==ui.titleLabel{
        iaSetTextColor.Call(device,iaRGB(255,255,255))
        return iaThemeBrushHeader
    }
    if window==ui.statusLabel||window==ui.webStatus||window==ui.renpyStatus||window==ui.godotStatus||window==ui.unityRAStatus||window==ui.flashStatus||window==ui.srpgStatus||window==ui.siglusStatus||window==ui.visualNovelStatus||window==ui.bgiStatus||window==ui.softpalStatus||window==ui.catStatus||window==ui.qlieStatus||window==ui.magesStatus||window==ui.realliveStatus||window==ui.tyranoStatus||window==ui.nexasStatus{
        iaSetTextColor.Call(device,iaRGB(6,53,128))
        return iaThemeBrushStatus
    }
    if window==ui.input||window==ui.logs||window==ui.webInput||window==ui.webLogs||
        window==ui.renpyInput||window==ui.renpyLogs||window==ui.godotInput||window==ui.godotLogs||
        window==ui.unityRAInput||window==ui.unityRALogs||window==ui.flashInput||window==ui.flashLogs||
        window==ui.srpgInput||window==ui.srpgLogs||window==ui.siglusInput||window==ui.siglusLogs||window==ui.visualNovelInput||window==ui.visualNovelLogs||window==ui.bgiInput||window==ui.bgiLogs||window==ui.softpalInput||window==ui.softpalLogs||window==ui.catLogs||window==ui.catInput||window==ui.qlieInput||window==ui.qlieLogs||window==ui.magesInput||window==ui.magesLogs||window==ui.realliveInput||window==ui.realliveLogs||window==ui.tyranoInput||window==ui.tyranoLogs||window==ui.nexasInput||window==ui.nexasLogs{
        iaSetTextColor.Call(device,iaRGB(19,42,75))
        return iaThemeBrushWhite
    }
    iaSetTextColor.Call(device,iaRGB(13,34,63))
    return iaThemeBrushWhite
}
func iaDrawButton(param uintptr)bool{
    if param==0{return false}
    // Drawitem data is owned by USER32. Copy the validated bytes with the
    // Win32 API instead of casting a callback uintptr to unsafe.Pointer.
    // The direct conversion triggers go vet and a bad LPARAM could fault.
    var data iaDrawItemStruct
    var read uintptr
    current,_,_:=iaGetCurrentProcess.Call()
    ok,_,_:=iaReadProcessMemory.Call(
        current,param,uintptr(unsafe.Pointer(&data)),
        unsafe.Sizeof(data),uintptr(unsafe.Pointer(&read)))
    if ok==0 || read!=uintptr(unsafe.Sizeof(data)){return false}
    id:=int(data.ControlID)
    var text string
    var background uintptr
    var foreground uintptr=iaRGB(255,255,255)
    if caption,ok:=iaNavigationCaption(id);ok{
        text=caption
    }else if caption,ok:=iaQLIEButtonCaption(id);ok{
        text=caption
    }else if caption,ok:=iaMAGESButtonCaption(id);ok{
        text=caption
    }else if caption,ok:=iaNEXASButtonCaption(id);ok{
        text=caption
    }else if caption,ok:=iaTYRANOButtonCaption(id);ok{
        text=caption
    }else if caption,ok:=iaREALLIVEButtonCaption(id);ok{
        text=caption
    }else if caption,ok:=iaCatButtonCaption(id);ok{
        text=caption
    }else if caption,ok:=iaSoftpalButtonCaption(id);ok{
        text=caption
    }else{switch id{
    case iaCmdBrowse: text="EXE"
    case iaCmdWebBrowse: text="EXE"
    case iaCmdUnityRABrowse: text="EXE"
    case iaCmdUnityRAInstall: text="2. INSTALAR TRADUCTOR"
    case iaCmdUnityRAStatus: text="Estado IA Traductora"
    case iaCmdUnityRARecover: text="Restaurar Unity"
    case iaCmdGodotBrowse: text="EXE / GODOT"
    case iaCmdGodotInstall: text="2. INSTALAR PILOTO"
    case iaCmdGodotRecover: text="Restaurar Godot"
    case iaCmdGodotStatus: text="Estado IA Traductora"
    case iaCmdGodotPrepare: text="3. PREPARAR TRADUCCIONES"
    case iaCmdGodotPlay: text="4. JUGAR GODOT ANTIGUO (QA)"
    case iaCmdRenpyBrowse: text="EXE"
    case iaCmdRenpyInstall: text="2. INSTALAR TRADUCTOR"
    case iaCmdRenpyRecover: text="Restaurar Ren'Py"
    case iaCmdRenpyStatus: text="Estado IA Traductora"
    case iaCmdFlashBrowse: text="SWF / EXE"
    case iaCmdFlashInstall: text="2. INSTALAR TRADUCTOR"
    case iaCmdFlashStatus: text="Estado IA Traductora"
    case iaCmdFlashRestore: text="Restaurar Flash"
    case iaCmdSRPGBrowse: text="EXE"
    case iaCmdSRPGInstall: text="2. INSTALAR TRADUCTOR"
    case iaCmdSRPGStatus: text="Estado IA Traductora"
    case iaCmdSRPGRestore: text="Restaurar SRPG"
    case iaCmdSiglusBrowse: text="EXE"
    case iaCmdVisualNovelBrowse: text="EXE"
    case iaCmdVisualNovelInstall: text="2. INSTALAR TRADUCTOR"
    case iaCmdVisualNovelStatus: text="Estado IA Traductora"
    case iaCmdVisualNovelRestore: text="Restaurar Visual Novel"
    case iaCmdBGIBrowse: text="EXE"
    case iaCmdBGIInstall: text="INSTALAR IA TRADUCTORA"
    case iaCmdBGIStatus: text="Estado / Diagnóstico"
    case iaCmdBGIRestore: text="Restaurar BGI"
    case iaCmdSiglusRestore:
        if iaCurrentUI.visualNovelActive { text="Restaurar Visual Novel" } else { text="Restaurar SIGLUS" }
    case iaCmdSiglusInstall: text="2. INSTALAR TRADUCTOR"
    case iaCmdSiglusStatus: text="Estado IA Traductora"
    case iaCmdWebInstall: text="2. INSTALAR TRADUCTOR"
    case iaCmdInstall: text="2. INSTALAR TRADUCTOR"
    case iaCmdClone: text="CREAR COPIA VX ACE"
    case iaCmdJSONCopy: text="CREAR COPIA MV/JSON"
    case iaCmdClose: text="Cerrar"
    case iaCmdCopy: text="Copiar diagnóstico"
    case iaCmdRecover: text="Recuperar inicio RPG"
    default: return false
    }}
    activeNav:=iaNavigationActive(id,&iaCurrentUI)
    if id==iaCmdSoftpalRestore||id==iaCmdCatRestore{
        background=iaRGB(221,230,244)
        foreground=iaRGB(12,45,82)
    }else if id==iaCmdInstall||id==iaCmdClone||id==iaCmdJSONCopy||id==iaCmdBrowse||id==iaCmdGodotBrowse||id==iaCmdGodotInstall||id==iaCmdGodotRecover||id==iaCmdGodotStatus||id==iaCmdGodotPrepare||id==iaCmdGodotPlay||id==iaCmdRenpyBrowse||id==iaCmdRenpyInstall||id==iaCmdRenpyRecover||id==iaCmdRenpyStatus||id==iaCmdWebBrowse||id==iaCmdWebInstall||iaIsUnityRAButton(id)||iaIsFlashButton(id)||iaIsSRPGButton(id)||(id>=iaCmdSiglusBrowse&&id<=iaCmdSiglusRestore)||iaIsVisualNovelButton(id)||iaIsBGIButton(id)||iaIsSoftpalButton(id)||iaIsCatButton(id)||iaIsQLIEButton(id)||iaIsMAGESButton(id)||iaIsREALLIVEButton(id)||iaIsTYRANOButton(id)||iaIsNEXASButton(id)||activeNav{
        background=iaRGB(0,96,225)
    }else if id==iaCmdClose||id==iaCmdCopy||id==iaCmdRecover||id==iaCmdSoftpalRestore{
        background=iaRGB(221,230,244)
        foreground=iaRGB(12,45,82)
    }else{
        background=iaRGB(21,51,88)
        foreground=iaRGB(205,219,240)
    }
    if data.ItemState&4!=0&&(id==iaCmdInstall||id==iaCmdClone||id==iaCmdJSONCopy||id==iaCmdRecover||id==iaCmdBrowse||id==iaCmdGodotBrowse||id==iaCmdGodotInstall||id==iaCmdGodotRecover||id==iaCmdGodotStatus||id==iaCmdGodotPrepare||id==iaCmdGodotPlay||id==iaCmdRenpyBrowse||id==iaCmdRenpyInstall||id==iaCmdRenpyRecover||id==iaCmdRenpyStatus||id==iaCmdWebBrowse||id==iaCmdWebInstall||iaIsUnityRAButton(id)||iaIsFlashButton(id)||iaIsSRPGButton(id)||(id>=iaCmdSiglusBrowse&&id<=iaCmdSiglusRestore)||iaIsVisualNovelButton(id)||iaIsBGIButton(id)||iaIsSoftpalButton(id)||iaIsCatButton(id)||iaIsQLIEButton(id)||iaIsMAGESButton(id)||iaIsREALLIVEButton(id)||iaIsTYRANOButton(id)||iaIsNEXASButton(id)||(id>=iaCmdMenuRenpy&&id<=iaCmdMenuMore)||id==iaCmdMenuBGI||id==iaCmdMenuSoftpal||id==iaCmdMenuCat||id==iaCmdMenuQLIE||id==iaCmdMenuMAGES||id==iaCmdMenuREALLIVE||id==iaCmdMenuTYRANO||id==iaCmdMenuNEXAS||iaIsCatButton(id)||iaIsQLIEButton(id)||iaIsMAGESButton(id)||iaIsREALLIVEButton(id)||iaIsTYRANOButton(id)||iaIsNEXASButton(id)){
        // Win32 ODS_DISABLED: visibly unavailable, not merely unclickable.
        background=iaRGB(219,227,238);foreground=iaRGB(91,106,127)
    }else if data.ItemState&1!=0{
        if id==iaCmdClose||id==iaCmdCopy||id==iaCmdRecover{background=iaRGB(194,213,237)}else{background=iaRGB(0,72,180)}
    }
    brush:=iaBrush(background)
    if brush!=0{
        iaRectFill(data.Device,data.Rectangle,brush)
        iaDeleteObject.Call(brush)
    }
    iaSetBkMode.Call(data.Device,iaTransparent)
    iaSetTextColor.Call(data.Device,foreground)
    label:=syscall.StringToUTF16(text)
    var previousFont uintptr
    if iaIsVisualNovelButton(id)||iaIsSoftpalButton(id)||iaIsCatButton(id)||iaIsQLIEButton(id)||iaIsMAGESButton(id)||iaIsREALLIVEButton(id)||iaIsTYRANOButton(id)||iaIsNEXASButton(id){previousFont,_,_=iaGdi.NewProc("SelectObject").Call(data.Device,iaThemeFontButton)}
    iaDrawText.Call(data.Device,uintptr(unsafe.Pointer(&label[0])),uintptr(^uint32(0)),
        uintptr(unsafe.Pointer(&data.Rectangle)),iaDTCenter|iaDTVCenter|iaDTSingleLine)
    if previousFont!=0{iaGdi.NewProc("SelectObject").Call(data.Device,previousFont)}
    runtime.KeepAlive(label)
    return true
}
// OPENFILENAMEW requires two *separately terminated* strings plus final NUL.
// syscall.StringToUTF16 panics if one input contains embedded \x00, which
// was the user's reproducible whole-app exit on the EXE button.
func iaExeFilterUTF16()[]uint16{
    label:=syscall.StringToUTF16("Juegos Windows (*.exe)")
    pattern:=syscall.StringToUTF16("*.exe")
    list:=append(label,pattern...)
    return append(list,0)
}

func iaIsUnityRAButton(id int) bool { return id==iaCmdUnityRABrowse||id==iaCmdUnityRAInstall||id==iaCmdUnityRAStatus||id==iaCmdUnityRARecover }

func iaIsBGIButton(id int) bool {
	return id==iaCmdBGIBrowse || id==iaCmdBGIInstall || id==iaCmdBGIStatus || id==iaCmdBGIRestore
}

func iaIsVisualNovelButton(id int) bool { return id==iaCmdVisualNovelBrowse || id==iaCmdVisualNovelInspect || id==iaCmdVisualNovelInstall || id==iaCmdVisualNovelStatus || id==iaCmdVisualNovelRestore }

func iaIsSoftpalButton(id int)bool {
    return id==iaCmdSoftpalBrowse||id==iaCmdSoftpalInstall||
        id==iaCmdSoftpalStatus||id==iaCmdSoftpalRestore
}
func iaSoftpalButtonCaption(id int)(string,bool) {
    switch id {
    case iaCmdSoftpalBrowse:return "EXE",true
    case iaCmdSoftpalInstall:return "INSTALAR IA TRADUCTORA",true
    case iaCmdSoftpalStatus:return "Estado / Diagnóstico",true
    case iaCmdSoftpalRestore:return "Restaurar SoftPAL",true
    default:return "",false
    }
}

func iaIsCatButton(id int)bool{return id>=iaCmdCatBrowse&&id<=iaCmdCatRestore}
func iaCatButtonCaption(id int)(string,bool){
 switch id{
 case iaCmdCatBrowse:return "EXE",true
 case iaCmdCatInstall:if iaCurrentUI.catReady&&iaCurrentUI.catInstalled{return "ACTUALIZAR IA TRADUCTORA",true};return "INSTALAR IA TRADUCTORA",true
 case iaCmdCatStatus:return "Estado / Diagnóstico",true
 case iaCmdCatRestore:return "Restaurar CatSystem2",true
 };return "",false
}

func iaIsQLIEButton(id int)bool{return id>=iaCmdQLIEBrowse&&id<=iaCmdQLIEStatus}
func iaQLIEButtonCaption(id int)(string,bool){
 switch id{
 case iaCmdQLIEBrowse:return "EXE",true
 case iaCmdQLIEInstall:if iaCurrentUI.qlieInstalled{return "ACTUALIZAR IA TRADUCTORA",true};return "INSTALAR IA TRADUCTORA",true
 case iaCmdQLIEStatus:return "Estado / Diagnóstico",true
 };return "",false
}

func iaIsMAGESButton(id int)bool{return id>=iaCmdMAGESBrowse&&id<=iaCmdMAGESStatus}
func iaMAGESButtonCaption(id int)(string,bool){
 switch id{
 case iaCmdMAGESBrowse:return "EXE",true
 case iaCmdMAGESInstall:if iaCurrentUI.magesInstalled{return "ACTUALIZAR IA TRADUCTORA",true};return "INSTALAR IA TRADUCTORA",true
 case iaCmdMAGESStatus:return "Estado / Diagnóstico",true
 };return "",false
}

func iaIsREALLIVEButton(id int)bool{return id>=iaCmdREALLIVEBrowse&&id<=iaCmdREALLIVEStatus}
func iaREALLIVEButtonCaption(id int)(string,bool){
 switch id{
 case iaCmdREALLIVEBrowse:return "EXE",true
 case iaCmdREALLIVEInstall:if iaCurrentUI.realliveInstalled{return "ACTUALIZAR IA TRADUCTORA",true};return "INSTALAR IA TRADUCTORA",true
 case iaCmdREALLIVEStatus:return "Estado / Diagnóstico",true
 };return "",false
}


func iaIsTYRANOButton(id int)bool{return id>=iaCmdTYRANOBrowse&&id<=iaCmdTYRANOStatus}
func iaTYRANOButtonCaption(id int)(string,bool){
 switch id{
 case iaCmdTYRANOBrowse:return "ARCHIVO",true
 case iaCmdTYRANOInstall:return "INSTALAR IA TRADUCTORA",true
 case iaCmdTYRANOStatus:return "Estado / Diagnóstico",true
 };return "",false
}

func iaIsNEXASButton(id int)bool{return id>=iaCmdNEXASBrowse&&id<=iaCmdNEXASStatus}
func iaNEXASButtonCaption(id int)(string,bool){switch id{case iaCmdNEXASBrowse:return "EXE",true;case iaCmdNEXASInstall:return "INSTALAR IA TRADUCTORA",true;case iaCmdNEXASStatus:return "Estado / Diagnóstico",true};return "",false}
