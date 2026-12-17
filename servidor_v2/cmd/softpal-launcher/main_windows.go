//go:build windows

package main

// SoftPAL IA.exe launches an already-prepared copy of the game. Spanish text
// lives in its native SoftPAL scenario windows. This process creates only the
// small F10 status indicator; it neither patches game memory nor draws a
// translated subtitle over the original dialogue.
import (
    "crypto/sha256"
    "encoding/hex"
    "encoding/json"
    "fmt"
    "os"
    "os/exec"
    "path/filepath"
    "runtime"
    "strings"
    "syscall"
    "unsafe"
)

type receipt struct {
    Schema string `json:"schema"`
    State string `json:"state"`
    GameEXE string `json:"game_exe"`
    GameSHA string `json:"game_sha256"`
    NewScript string `json:"new_script_sha256"`
    NewText string `json:"new_text_sha256"`
    LauncherSHA string `json:"launcher_sha256"`
    Translated int `json:"translated"`
    Skipped int `json:"skipped"`
}
const (
    WS_POPUP=0x80000000
    WS_EX_TOPMOST=0x00000008
    WS_EX_LAYERED=0x00080000
    WS_EX_TOOLWINDOW=0x00000080
    WS_EX_TRANSPARENT=0x00000020
    WS_EX_NOACTIVATE=0x08000000
    WM_PAINT=0x000F
    WM_TIMER=0x0113
    WM_HOTKEY=0x0312
    WM_CLOSE=0x0010
    WM_DESTROY=0x0002
    WM_NCHITTEST=0x0084
    SW_HIDE=0
    SW_SHOW=5
    SWP_NOACTIVATE=0x0010
    SWP_SHOWWINDOW=0x0040
    TRANSPARENT=1
    DT_NOPREFIX=0x0800
    DT_CENTER=0x0001
    DT_VCENTER=0x0004
    DT_SINGLELINE=0x0020
    DT_WORDBREAK=0x0010
    HTTRANSPARENT= -1
)
var user32=syscall.NewLazyDLL("user32.dll")
var gdi32=syscall.NewLazyDLL("gdi32.dll")
var kernel32=syscall.NewLazyDLL("kernel32.dll")
var (
    registerClass=user32.NewProc("RegisterClassExW")
    createWindow=user32.NewProc("CreateWindowExW")
    defWndProc=user32.NewProc("DefWindowProcW")
    getMessage=user32.NewProc("GetMessageW")
    dispatch=user32.NewProc("DispatchMessageW")
    translateMessage=user32.NewProc("TranslateMessage")
    postMessage=user32.NewProc("PostMessageW")
    postQuit=user32.NewProc("PostQuitMessage")
    registerHotkey=user32.NewProc("RegisterHotKey")
    unregisterHotkey=user32.NewProc("UnregisterHotKey")
    setTimer=user32.NewProc("SetTimer")
    killTimer=user32.NewProc("KillTimer")
    enumWindows=user32.NewProc("EnumWindows")
    getWindowPID=user32.NewProc("GetWindowThreadProcessId")
    isWindowVisible=user32.NewProc("IsWindowVisible")
    isIconic=user32.NewProc("IsIconic")
    getClientRect=user32.NewProc("GetClientRect")
    clientToScreen=user32.NewProc("ClientToScreen")
    setWindowPos=user32.NewProc("SetWindowPos")
    showWindow=user32.NewProc("ShowWindow")
    invalidateRect=user32.NewProc("InvalidateRect")
    setLayered=user32.NewProc("SetLayeredWindowAttributes")
    beginPaint=user32.NewProc("BeginPaint")
    endPaint=user32.NewProc("EndPaint")
    fillRect=user32.NewProc("FillRect")
    drawText=user32.NewProc("DrawTextW")
    setBkMode=gdi32.NewProc("SetBkMode")
    setTextColor=gdi32.NewProc("SetTextColor")
    createBrush=gdi32.NewProc("CreateSolidBrush")
    deleteObject=gdi32.NewProc("DeleteObject")
    getModule=kernel32.NewProc("GetModuleHandleW")
    messageBox=user32.NewProc("MessageBoxW")
)
var overlayHWND uintptr
var gameHWND uintptr
var gamePID uint32
var detail bool
var translations int
var ignored int

type point struct{X,Y int32}
type rect struct{Left,Top,Right,Bottom int32}
type windowClass struct{
    Size uint32;Style uint32;Proc uintptr;ClassExtra int32;WindowExtra int32;
    Instance uintptr;Icon uintptr;Cursor uintptr;Background uintptr;
    MenuName *uint16;ClassName *uint16;IconSmall uintptr
}
type msg struct{
    Window uintptr;Message uint32;Padding uint32;WParam uintptr;LParam uintptr;
    Time uint32;X,Y int32;Private uint32
}
type paintStruct struct {
    DC uintptr
    Erase int32
    Paint rect
    Restore int32
    IncUpdate int32
    Reserved [32]byte
}
func utf16(s string)*uint16 {return syscall.StringToUTF16Ptr(s)}
func hashFile(path string,max int64)(string,error){
    info,e:=os.Lstat(path)
    if e!=nil||!info.Mode().IsRegular()||info.Size()==0||info.Size()>max{
        return "",fmt.Errorf("IA_SOFTPAL_ARCHIVO_NO_VERIFICADO")
    }
    b,e:=os.ReadFile(path)
    if e!=nil{return "",e}
    h:=sha256.Sum256(b)
    return hex.EncodeToString(h[:]),nil
}
func verify(root string)(receipt,string,error){
    var rc receipt
    raw,e:=os.ReadFile(filepath.Join(root,".ia-softpal-install-v1"))
    if e!=nil||len(raw)>65536||json.Unmarshal(raw,&rc)!=nil||
        rc.Schema!="ia-softpal-install-v1"||rc.State!="installed"||
        rc.GameEXE==""||filepath.Base(rc.GameEXE)!=rc.GameEXE||
        rc.Translated<1 {return rc,"",fmt.Errorf("IA_SOFTPAL_INSTALACION_NO_VERIFICADA")}
    game:=filepath.Join(root,rc.GameEXE)
    for _,it:=range []struct{file string;expected string;limit int64}{
        {game,rc.GameSHA,64<<20},
        {filepath.Join(root,"data","script.src"),rc.NewScript,32<<20},
        {filepath.Join(root,"data","TEXT.DAT"),rc.NewText,32<<20},
    }{
        actual,e:=hashFile(it.file,it.limit)
        if e!=nil||len(it.expected)!=64||actual!=it.expected{
            return rc,"",fmt.Errorf("IA_SOFTPAL_ARCHIVOS_CAMBIADOS")
        }
    }
    executable,e:=os.Executable()
    if e!=nil{return rc,"",e}
    actual,e:=hashFile(executable,32<<20)
    if e!=nil||actual!=rc.LauncherSHA{return rc,"",fmt.Errorf("IA_SOFTPAL_LANZADOR_MODIFICADO")}
    return rc,game,nil
}
func findGame(hwnd,unused uintptr)uintptr{
    var pid uint32
    getWindowPID.Call(hwnd,uintptr(unsafe.Pointer(&pid)))
    if pid!=gamePID{return 1}
    yes,_,_:=isWindowVisible.Call(hwnd)
    if yes==0{return 1}
    var bounds rect
    user32.NewProc("GetWindowRect").Call(hwnd,uintptr(unsafe.Pointer(&bounds)))
    if bounds.Right-bounds.Left<300||bounds.Bottom-bounds.Top<200{return 1}
    gameHWND=hwnd
    return 0
}
func position() {
    if overlayHWND==0{return}
    gameHWND=0
    enumWindows.Call(syscall.NewCallback(findGame),0)
    if gameHWND==0{showWindow.Call(overlayHWND,SW_HIDE);return}
    minimized,_,_:=isIconic.Call(gameHWND)
    if minimized!=0{showWindow.Call(overlayHWND,SW_HIDE);return}
    var client rect
    var pt point
    if ok,_,_:=getClientRect.Call(gameHWND,uintptr(unsafe.Pointer(&client)));ok==0{return}
    clientToScreen.Call(gameHWND,uintptr(unsafe.Pointer(&pt)))
    w,h:=220,30
    if detail{w=310;h=108}
    x,y:=int(pt.X)+int(client.Right)-w-10,int(pt.Y)+10
    if x<int(pt.X){x=int(pt.X)}
    setWindowPos.Call(overlayHWND,uintptr(^uintptr(0)),uintptr(x),uintptr(y),uintptr(w),uintptr(h),SWP_SHOWWINDOW|SWP_NOACTIVATE)
}
func wndProc(hwnd uintptr,message uint32,wp,lp uintptr)uintptr{
    switch message{
    case WM_HOTKEY:
        if wp==1{detail=!detail;position();invalidateRect.Call(hwnd,0,1);return 0}
    case WM_TIMER:
        position()
        invalidateRect.Call(hwnd,0,1)
        return 0
    case WM_NCHITTEST:
        // Status/F10 must never intercept game clicks or controls.
        return ^uintptr(0) // HTTRANSPARENT
    case WM_PAINT:
        var ps paintStruct
        dc,_,_:=beginPaint.Call(hwnd,uintptr(unsafe.Pointer(&ps)))
        if dc==0{return 0}
        var r rect
        getClientRect.Call(hwnd,uintptr(unsafe.Pointer(&r)))
        brush,_,_:=createBrush.Call(0x1f1008)
        fillRect.Call(dc,uintptr(unsafe.Pointer(&r)),brush)
        deleteObject.Call(brush)
        setBkMode.Call(dc,TRANSPARENT)
        setTextColor.Call(dc,0x00F1F5F9)
        text:="IA Traductora | SoftPAL | F10"
        flags:=uintptr(DT_CENTER|DT_VCENTER|DT_SINGLELINE|DT_NOPREFIX)
        if detail{
            text=fmt.Sprintf("IA Traductora | SoftPAL - F10\nOPUS preparado antes de iniciar\nTextos espanoles: %d\nSin sustituir: %d\nSin ventanas de subtitulos",translations,ignored)
            flags=DT_WORDBREAK|DT_NOPREFIX
            r.Left+=8;r.Top+=8
        }
        drawText.Call(dc,uintptr(unsafe.Pointer(utf16(text))),^uintptr(0),uintptr(unsafe.Pointer(&r)),flags)
        endPaint.Call(hwnd,uintptr(unsafe.Pointer(&ps)))
        return 0
    case WM_CLOSE:
        user32.NewProc("DestroyWindow").Call(hwnd)
        return 0
    case WM_DESTROY:
        unregisterHotkey.Call(hwnd,1)
        killTimer.Call(hwnd,1)
        postQuit.Call(0)
        return 0
    }
    result,_,_:=defWndProc.Call(hwnd,uintptr(message),wp,lp)
    return result
}
func run()error{
    exe,e:=os.Executable();if e!=nil{return e}
    root:=filepath.Dir(exe)
    rc,game,e:=verify(root)
    if e!=nil{return e}
    translations,ignored=rc.Translated,rc.Skipped
    child:=exec.Command(game)
    child.Dir=root
    if e:=child.Start();e!=nil{return fmt.Errorf("IA_SOFTPAL_JUEGO_NO_INICIA: %w",e)}
    gamePID=uint32(child.Process.Pid)
    runtime.LockOSThread()
    defer runtime.UnlockOSThread()
    instance,_,_:=getModule.Call(0)
    name:=utf16("IA_SOFTPAL_OVERLAY_V1")
    class:=windowClass{Size:uint32(unsafe.Sizeof(windowClass{})),
        Proc:syscall.NewCallback(wndProc),Instance:instance,ClassName:name}
    if ok,_,_:=registerClass.Call(uintptr(unsafe.Pointer(&class)));ok==0{
        _=child.Wait()
        return nil
    }
    overlayHWND,_,_=createWindow.Call(WS_EX_TOPMOST|WS_EX_LAYERED|WS_EX_TRANSPARENT|WS_EX_TOOLWINDOW|WS_EX_NOACTIVATE,
        uintptr(unsafe.Pointer(name)),uintptr(unsafe.Pointer(utf16("IA Traductora SoftPAL"))),
        WS_POPUP,0,0,220,30,0,0,instance,0)
    if overlayHWND==0{_=child.Wait();return nil}
    setLayered.Call(overlayHWND,0,230,2)
    registerHotkey.Call(overlayHWND,1,0,0x79)
    setTimer.Call(overlayHWND,1,400,0)
    go func(){_=child.Wait();postMessage.Call(overlayHWND,WM_CLOSE,0,0)}()
    var m msg
    for {
        result,_,_:=getMessage.Call(uintptr(unsafe.Pointer(&m)),0,0,0)
        if int32(result)<=0{break}
        translateMessage.Call(uintptr(unsafe.Pointer(&m)))
        dispatch.Call(uintptr(unsafe.Pointer(&m)))
    }
    return nil
}
func main(){
    if e:=run();e!=nil{
        message:=e.Error()
        if !strings.HasPrefix(message,"IA_SOFTPAL_"){message="IA_SOFTPAL_LANZADOR_FALLO"}
        messageBox.Call(0,uintptr(unsafe.Pointer(utf16(message))),
            uintptr(unsafe.Pointer(utf16("SoftPAL IA Traductora"))),0x10)
        os.Exit(1)
    }
}
