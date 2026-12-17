//go:build windows

package main

// Read-only dialogue adapter for the verified 32-bit SoftPAL build.
// The original executable and scenario files remain unchanged. No injection,
// memory writing, hooks or remote function calls are used.
import (
    "bytes"
    "crypto/sha256"
    "encoding/binary"
    "encoding/hex"
    "encoding/json"
    "fmt"
    "os"
    "path/filepath"
    "strings"
    "syscall"
    "unicode/utf8"
    "unsafe"
)

const liveGameSHA="ca0dcdb2b1eceaaa01c97f8ecc5c6761ae38dcd617efc699f1ae6cab80556682"
const livePALSHA="7036f55c330e4e2dfad5b248cd7d4bc64aa28536728ca4123b29c55c6d5f04c9"

type liveRead func(addr uint32,n int) []byte
func liveU32(b []byte,off int)uint32{
    if off<0||off+4>len(b){return 0}
    return binary.LittleEndian.Uint32(b[off:off+4])
}
func livePtr(read liveRead,address uint32)uint32{return liveU32(read(address,4),0)}

// PAL's verified scheduler has a bounded graph of task descriptors. Identify
// CTaskAdv by its exact data size, then independently check the in-memory
// resource headers and lengths against the unmodified files on disk.
func liveContext(read liveRead,palBase uint32,script,table []byte)uint32{
    if len(script)<64||len(table)<64{return 0}
    g:=livePtr(read,palBase+0x30aca70)
    if g==0{return 0}
    root:=livePtr(read,g+0x2bc)
    if root==0{return 0}
    queue:=[]uint32{root,livePtr(read,root+0x1c)}
    seen:=map[uint32]bool{}
    for len(queue)>0&&len(seen)<128{
        at:=queue[0];queue=queue[1:]
        if at<0x10000||seen[at]{continue}
        seen[at]=true
        node:=read(at,0x28)
        if len(node)!=0x28{continue}
        if liveU32(node,4)==0x11e19c&&bytes.Equal(read(liveU32(node,0x14),9),[]byte("CTaskAdv\x00")){
            ctx:=liveU32(node,0)
            if ctx>=0x10000{
                // The loader keeps File.dat, Text.dat, Mem.dat and Point.dat
                // in separate fields. Script.src has its own loader struct.
                // The Text.dat consumer dereferences field +4 of the former.
                textResource:=read(ctx+0xc17fc,0x1c)
                scriptResource:=read(ctx+0xc7a6c,8)
                tp,sp:=liveU32(textResource,4),liveU32(scriptResource,0)
                if tp>=0x10000&&sp>=0x10000&&
                    liveU32(textResource,0x14)==uint32(len(table))&&
                    liveU32(scriptResource,4)==uint32(len(script))&&
                    bytes.Equal(read(tp,64),table[:64])&&
                    bytes.Equal(read(sp,64),script[:64]){return ctx}
            }
        }
        for _,offset:=range []int{0x1c,0x20,0x24}{queue=append(queue,liveU32(node,offset))}
    }
    return 0
}

// Read the text renderer's active, already-expanded text buffer, including
// dynamically composed text. The native table reference bounds are checked.
func liveDialogue(read liveRead,ctx uint32,table []byte)[]byte{
    if ctx==0{return nil}
    b:=read(ctx,0x30c)
    // Native renderer changes low flag 1 (animating) to 2 (waiting)
    // when the characters finish appearing. Both states remain visible.
    if len(b)!=0x30c||liveU32(b,8)==0||liveU32(b,0x14)==0||liveU32(b,0x1c)&3==0{return nil}
    raw:=b[0x208:0x30c]
    end:=bytes.IndexByte(raw,0)
    if end<1||end>256{return nil}
    raw=raw[:end]
    // Use the active rendered text itself, supporting dynamic strings.
    // The record reference is only a supplementary sanity check.
    off:=liveU32(b,0x3c)
    if off>0&&off<0x10000000&&off>=uint32(len(table)){return nil}
    alpha:=false
    for _,c:=range raw{if c>='A'&&c<='Z'||c>='a'&&c<='z'{alpha=true;break}}
    if !alpha{return nil}
    return append([]byte(nil),raw...)
}

type liveModuleEntry struct{
    Size,ModuleID,ProcessID,GlobalUsage,ProcessUsage uint32
    Base uintptr
    BaseSize uint32
    Module uintptr
    Name [256]uint16
    Path [260]uint16
}
func livePalBase(pid uint32)(uint32,bool){
    snap,_,_:=kernel32.NewProc("CreateToolhelp32Snapshot").Call(0x18,uintptr(pid))
    if snap==0||snap==^uintptr(0){return 0,false}
    defer kernel32.NewProc("CloseHandle").Call(snap)
    var entry liveModuleEntry
    entry.Size=uint32(unsafe.Sizeof(entry))
    ok,_,_:=kernel32.NewProc("Module32FirstW").Call(snap,uintptr(unsafe.Pointer(&entry)))
    for ok!=0{
        if strings.EqualFold(syscall.UTF16ToString(entry.Name[:]),"PAL.dll"){
            h,e:=hashFile(syscall.UTF16ToString(entry.Path[:]),64<<20)
            return uint32(entry.Base),e==nil&&h==livePALSHA&&entry.Base<=0xffffffff
        }
        ok,_,_=kernel32.NewProc("Module32NextW").Call(snap,uintptr(unsafe.Pointer(&entry)))
    }
    return 0,false
}
type liveSession struct{
    handle uintptr
    palBase,context uint32
    script,table []byte
    lastCandidate,requestID,display,renderedID string
    captured,translated,shown,failed int
    status string
    nativeFiles string
    window uintptr
    enabled bool
    ticks int
}
var live *liveSession

func openSoftpalLive(root string,rc receipt,pid uint32)*liveSession{
    l:=&liveSession{enabled:true,status:"Esperando el motor SoftPAL",nativeFiles:"verified-at-start"}
    if rc.GameSHA!=liveGameSHA{
        l.status="Edición sin perfil de lectura; juego original"
        return l
    }
    var e error
    l.script,e=os.ReadFile(filepath.Join(root,"data","script.src"))
    if e!=nil{return l}
    l.table,e=os.ReadFile(filepath.Join(root,"data","TEXT.DAT"))
    if e!=nil{return l}
    // PROCESS_VM_READ|PROCESS_QUERY_LIMITED_INFORMATION; deliberately no write.
    l.handle,_,_=kernel32.NewProc("OpenProcess").Call(0x1010,0,uintptr(pid))
    if l.handle==0{l.status="No se pudo abrir lectura del juego"}
    return l
}
func(l *liveSession) read(addr uint32,n int)[]byte{
    if l.handle==0||addr<0x10000||n<1||n>4096||uint64(addr)+uint64(n)>1<<32{return nil}
    out:=make([]byte,n)
    var actual uintptr
    ok,_,_:=kernel32.NewProc("ReadProcessMemory").Call(l.handle,uintptr(addr),uintptr(unsafe.Pointer(&out[0])),uintptr(n),uintptr(unsafe.Pointer(&actual)))
    if ok==0||actual!=uintptr(n){return nil}
    return out
}
func liveJSON(path string,value any)error{
    if info,e:=os.Lstat(path);e==nil&&(!info.Mode().IsRegular()||info.Size()>8192){return fmt.Errorf("IA_SOFTPAL_LIVE_ARCHIVO_AJENO")}
    data,e:=json.Marshal(value);if e!=nil{return e}
    f,e:=os.CreateTemp(filepath.Dir(path),".ia-live-*.tmp");if e!=nil{return e}
    defer os.Remove(f.Name())
    if _,e=f.Write(data);e!=nil{f.Close();return e}
    if e=f.Close();e!=nil{return e}
    return os.Rename(f.Name(),path)
}
func (l *liveSession) close(){
    if l.handle!=0{kernel32.NewProc("CloseHandle").Call(l.handle);l.handle=0}
    if l.window!=0{user32.NewProc("DestroyWindow").Call(l.window);l.window=0}
}
func (l *liveSession) diagnostic(){
    _=liveJSON(filepath.Join(sideDir,"batch","live.status.json"),map[string]any{
        "schema":"ia-softpal-live-status-v1","captured":l.captured,"translated_results":l.translated,"subtitle_presentations":l.shown,"failed":l.failed,
        "status":l.status,"pal_verified":l.palBase!=0,"scenario_verified":l.context!=0,"native_files":l.nativeFiles})
}
func(l *liveSession) poll(){
    if l.handle==0{return}
    l.ticks++
    if l.palBase==0&&l.ticks%5==1{
        if base,ok:=livePalBase(gamePID);ok{l.palBase=base}else{l.status="Esperando PAL.dll verificado"}
    }
    if l.palBase==0{return}
    // Revalidate the scheduler task as it may be destroyed on navigation.
    if l.ticks%5==1||l.context==0{
        l.context=liveContext(l.read,l.palBase,l.script,l.table)
        if l.context==0{l.status="Esperando escenario nativo"}
    }
    raw:=liveDialogue(l.read,l.context,l.table)
    if len(raw)==0{
        l.lastCandidate="";l.requestID="";l.display="";l.renderedID=""
        if l.context!=0{l.status="Escenario verificado; esperando diálogo activo"}
        return
    }
    candidate:=string(raw)
    if candidate!=l.lastCandidate{
        l.lastCandidate=candidate;l.requestID="";l.display="";l.renderedID="";return
    }
    digest:=sha256.Sum256(raw)
    id:=hex.EncodeToString(digest[:])
    if id!=l.requestID{
        if e:=liveJSON(filepath.Join(sideDir,"batch","live.request.json"),map[string]any{
            "schema":"ia-softpal-live-request-v1","id":id,"raw_b64":raw});e!=nil{
            l.status="No se pudo enviar diálogo";return
        }
        l.requestID=id;l.captured++;l.display="";l.status="OPUS: traduciendo diálogo actual"
        l.diagnostic()
    }
    path:=filepath.Join(sideDir,"batch","live.result.json")
    info,e:=os.Lstat(path)
    if e!=nil||!info.Mode().IsRegular()||info.Size()>8192{return}
    data,e:=os.ReadFile(path);if e!=nil{return}
    var result struct{Schema string `json:"schema"`; ID string `json:"id"`; Status string `json:"status"`; Text string `json:"text"`}
    if json.Unmarshal(data,&result)!=nil||result.Schema!="ia-softpal-live-result-v1"||result.ID!=l.requestID{return}
    if result.Status=="translated"&&result.Text!=""&&utf8.ValidString(result.Text)&&len(result.Text)<=8192&&!strings.ContainsRune(result.Text,0){
        if l.display!=result.Text{l.translated++;l.display=result.Text;l.status="Español en vivo";l.diagnostic()}
    }else if l.status=="OPUS: traduciendo diálogo actual"{
        l.failed++;l.status="Diálogo sin traducción válida";l.diagnostic()
    }
}

func liveWndProc(hwnd uintptr,message uint32,wp,lp uintptr)uintptr{
    switch message{
    case WM_NCHITTEST:return ^uintptr(0)
    case WM_PAINT:
        var ps paintStruct
        dc,_,_:=beginPaint.Call(hwnd,uintptr(unsafe.Pointer(&ps)))
        if dc==0{return 0}
        var r rect
        getClientRect.Call(hwnd,uintptr(unsafe.Pointer(&r)))
        brush,_,_:=createBrush.Call(0x000000)
        fillRect.Call(dc,uintptr(unsafe.Pointer(&r)),brush);deleteObject.Call(brush)
        setBkMode.Call(dc,TRANSPARENT);setTextColor.Call(dc,0x00F1F5F9)
        r.Left+=10;r.Top+=5;r.Right-=10;r.Bottom-=5
        if live!=nil&&live.display!=""{
            height:=int32((r.Bottom-r.Top)/4);if height<14{height=14};if height>25{height=25}
            font,_,_:=gdi32.NewProc("CreateFontW").Call(uintptr(-int64(height)),0,0,0,400,0,0,0,1,0,0,5,0,uintptr(unsafe.Pointer(utf16("Segoe UI"))))
            old:=uintptr(0)
            if font!=0{old,_,_=gdi32.NewProc("SelectObject").Call(dc,font)}
            drawText.Call(dc,uintptr(unsafe.Pointer(utf16(live.display))),^uintptr(0),uintptr(unsafe.Pointer(&r)),DT_WORDBREAK|DT_NOPREFIX)
            if font!=0{gdi32.NewProc("SelectObject").Call(dc,old);deleteObject.Call(font)}
        }
        endPaint.Call(hwnd,uintptr(unsafe.Pointer(&ps)))
        return 0
    }
    result,_,_:=defWndProc.Call(hwnd,uintptr(message),wp,lp);return result
}
func (l *liveSession) createWindow(instance uintptr){
    name:=utf16("IA_SOFTPAL_LIVE_V1")
    class:=windowClass{Size:uint32(unsafe.Sizeof(windowClass{})),Proc:syscall.NewCallback(liveWndProc),Instance:instance,ClassName:name}
    if ok,_,_:=registerClass.Call(uintptr(unsafe.Pointer(&class)));ok!=0{
        l.window,_,_=createWindow.Call(WS_EX_TOPMOST|WS_EX_LAYERED|WS_EX_TRANSPARENT|WS_EX_TOOLWINDOW|WS_EX_NOACTIVATE,
            uintptr(unsafe.Pointer(name)),uintptr(unsafe.Pointer(utf16("SoftPAL: español"))),WS_POPUP,0,0,200,80,0,0,instance,0)
        if l.window!=0{setLayered.Call(l.window,0,255,2)}
    }
}
func(l *liveSession) position(){
    if l.window==0{return}
    fg,_,_:=user32.NewProc("GetForegroundWindow").Call()
    if !l.enabled||l.display==""||gameHWND==0||fg!=gameHWND{
        showWindow.Call(l.window,SW_HIDE);return
    }
    // Do not cover the game's buttons/choice controls: subtitles appear above
    // the original dialogue, and F9 toggles this independent window.
    var client rect;var pt point
    if ok,_,_:=getClientRect.Call(gameHWND,uintptr(unsafe.Pointer(&client)));ok==0{return}
    clientToScreen.Call(gameHWND,uintptr(unsafe.Pointer(&pt)))
    w:=int(client.Right)*80/100;h:=int(client.Bottom)*17/100
    if w<240||h<45{return}
    x:=int(pt.X)+(int(client.Right)-w)/2
    y:=int(pt.Y)+int(client.Bottom)*57/100
    ok,_,_:=setWindowPos.Call(l.window,^uintptr(0),uintptr(x),uintptr(y),uintptr(w),uintptr(h),SWP_SHOWWINDOW|SWP_NOACTIVATE)
    if ok==0{return}
    invalidateRect.Call(l.window,0,1)
    if l.renderedID!=l.requestID{l.renderedID=l.requestID;l.shown++;l.diagnostic()}
}
