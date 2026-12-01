"""Exercise the actual compiled Win32 UI and its own embedded worker.
Only messages to windows belonging to the process we launch. The game is not
executed. No external tool required by the product; this is CI instrumentation.
"""
import argparse,csv,ctypes,re,subprocess,sys,time
from ctypes import wintypes as w
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r36"))
sys.path.insert(0,str(HERE.parent/"r32"))
import r36_approval as approval
import r36_journal as journal
import r32_transaction as txn
from r36_router import CODES,targets as profile_targets,cache_name
def smoke(exe,game,doc,kind):
    if sys.platform!="win32":raise RuntimeError("Windows required")
    u=ctypes.WinDLL("user32",use_last_error=True)
    def api(n,a,r):
        f=getattr(u,n);f.argtypes=a;f.restype=r;return f
    CB=ctypes.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    enum=api("EnumWindows",[CB,w.LPARAM],w.BOOL)
    children=api("EnumChildWindows",[w.HWND,CB,w.LPARAM],w.BOOL)
    pid=api("GetWindowThreadProcessId",[w.HWND,ctypes.POINTER(w.DWORD)],w.DWORD)
    title=api("GetWindowTextW",[w.HWND,w.LPWSTR,ctypes.c_int],ctypes.c_int)
    cls=api("GetClassNameW",[w.HWND,w.LPWSTR,ctypes.c_int],ctypes.c_int)
    item=api("GetDlgItem",[w.HWND,ctypes.c_int],w.HWND)
    cid=api("GetDlgCtrlID",[w.HWND],ctypes.c_int)
    visible=api("IsWindowVisible",[w.HWND],w.BOOL)
    enabled=api("IsWindowEnabled",[w.HWND],w.BOOL)
    post=api("PostMessageW",[w.HWND,w.UINT,w.WPARAM,w.LPARAM],w.BOOL)
    send=api("SendMessageTimeoutW",[w.HWND,w.UINT,w.WPARAM,w.LPARAM,w.UINT,w.UINT,ctypes.POINTER(ctypes.c_size_t)],ctypes.c_size_t)
    open_clipboard=api("OpenClipboard",[w.HWND],w.BOOL)
    close_clipboard=api("CloseClipboard",[],w.BOOL)
    get_clipboard=api("GetClipboardData",[w.UINT],w.HANDLE)
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    global_lock=kernel.GlobalLock;global_lock.argtypes=[w.HANDLE];global_lock.restype=ctypes.c_void_p
    global_unlock=kernel.GlobalUnlock;global_unlock.argtypes=[w.HANDLE];global_unlock.restype=w.BOOL
    proc=subprocess.Popen([str(exe)],cwd=exe.parent)
    targets={game.parent/name:pins for name,pins in profile_targets(kind).items()} if kind!="unsupported" else {}
    original=txn.inventory(game.parent)
    if kind=="il2cpp" and original!=doc["base"]["base"]["inventory"]:raise RuntimeError("r36-fixture-originals")
    def matches(index):
        return all((txn.digest(p) if journal.present(p) else None)==pins[index] for p,pins in targets.items())
    def get(fn,h):
        buf=ctypes.create_unicode_buffer(512);fn(h,buf,len(buf));return buf.value
    def wait(name,pred,seconds=45):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            if proc.poll() is not None:raise RuntimeError("GUI exited:"+name)
            v=pred()
            if v:return v
            time.sleep(.12)
        raise RuntimeError("UNITY_R47_GUI_TIMEOUT:"+name)
    def find(pred):
        found=[]
        @CB
        def visit(h,_):
            n=w.DWORD();pid(h,ctypes.byref(n))
            if n.value==proc.pid and visible(h) and pred(h):found.append(h)
            return True
        enum(visit,0);return found[0] if len(found)==1 else None
    def fixed_diagnostic(parent):
        # Win32 GetWindowText does not read other-process edit text.
        # Read only controls owned by our launched Servidor via a bounded
        # WM_GETTEXT; report fixed code lines, never their raw contents.
        found=set()
        allowed=set(CODES)|{"IA_UNITY_PILOT_OPERATION_HELD"}
        @CB
        def visit(control,_):
            n=w.DWORD();pid(control,ctypes.byref(n))
            if n.value!=proc.pid or not visible(control) or get(cls,control)!="Edit":
                return True
            buf=ctypes.create_unicode_buffer(25000);out=ctypes.c_size_t()
            if send(control,0x000D,len(buf),ctypes.addressof(buf),2,500,ctypes.byref(out)):
                found.update(line.strip() for line in buf.value.splitlines() if line.strip() in allowed)
            return True
        children(parent,visit,0)
        return sorted(found)
    def unity_log_text(parent):
        found=[]
        @CB
        def visit(control,_):
            n=w.DWORD();pid(control,ctypes.byref(n))
            if n.value!=proc.pid or not visible(control) or get(cls,control)!="Edit":
                return True
            buf=ctypes.create_unicode_buffer(100000);out=ctypes.c_size_t()
            if send(control,0x000D,len(buf),ctypes.addressof(buf),2,500,ctypes.byref(out)):
                found.append(buf.value)
            return True
        children(parent,visit,0)
        return "\n".join(value for value in found if "INFORME UNIFICADO DE IA TRADUCTORA" in value or "[IA_UNITY_R49_IDENTIFICACION]" in value or "[IA_UNITY_R49_OPERACION_BLOQUEADA]" in value)
    def unity_report_text(parent):
        log=unity_log_text(parent)
        return log if "INFORME UNIFICADO DE IA TRADUCTORA" in log else ""
    def report_probe(parent):
        # Log only fixed, non-sensitive report markers; never print game paths or text.
        report=" ".join(unity_report_text(parent).split())
        checks=(
            ("header","INFORME UNIFICADO DE IA TRADUCTORA"),
            ("inventory","INVENTARIO DETALLADO Y COBERTURA R47"),
            ("resource-plan","PLAN DE LECTURA R51"),
            ("stringtable-evidence","Dependencias StringTable Addressables:"),
            ("adapter","ADAPTADOR COMPUESTO R46"),
            ("exact-profile-mono","Decisión: exact_profile_evidence_incomplete; ruta: r36-mono"),
            ("exact-profile-il2cpp","Decisión: exact_profile_evidence_incomplete; ruta: r36-il2cpp"),
            ("inventory-held","IA_UNITY_R47_INVENTARIO_NO_VERIFICADO"),
            ("engine-held","IA_UNITY_DIAGNOSTICO_NO_VERIFICADO"),
            ("pilot-held","IA_UNITY_PILOT_OPERATION_HELD"),
        )
        markers=[name for name,marker in checks if marker in report]
        failure=re.search(r"Motivo técnico:\s*([A-Z0-9_]{6,128})", report)
        if failure:
            markers.append("inventory-error:"+failure.group(1))
        return markers
    def report_ready(parent):
        markers=set(report_probe(parent))
        inventory_error=next((m.split(":",1)[1] for m in markers if m.startswith("inventory-error:")),None)
        if "engine-held" in markers:
            print("UNITY_R47_GUI_REPORT_CHECK "+",".join(sorted(markers)),flush=True)
            raise RuntimeError("UNITY_R47_GUI_REPORT_ENGINE_UNVERIFIED")
        if "inventory-held" in markers:
            code=inventory_error or "IA_UNITY_R47_INVENTARIO_NO_VERIFICADO"
            print("UNITY_R47_GUI_REPORT_CHECK "+",".join(sorted(markers)),flush=True)
            raise RuntimeError("UNITY_R47_GUI_REPORT_INVENTORY_FAILED:"+code)
        if "pilot-held" in markers:
            print("UNITY_R47_GUI_REPORT_CHECK "+",".join(sorted(markers)),flush=True)
            raise RuntimeError("UNITY_R47_GUI_REPORT_PILOT_UNVERIFIED")
        if kind=="unsupported":
            return {"header","inventory","adapter","resource-plan","stringtable-evidence"}.issubset(markers) and "ruta: diagnostic_only" in unity_report_text(parent) and "IA_UNITY_R49_OPERACION_BLOQUEADA" in unity_report_text(parent)
        expected = "exact-profile-" + kind
        if "adapter" in markers and expected not in markers:
            raise RuntimeError("UNITY_R47_GUI_REPORT_PROFILE_UNVERIFIED")
        return {"header","inventory","adapter","resource-plan","stringtable-evidence",expected}.issubset(markers)
    def copy_diagnostic(parent):
        report=unity_report_text(parent).strip()
        if "INFORME UNIFICADO DE IA TRADUCTORA" not in report or "ADAPTADOR COMPUESTO R46" not in report:
            raise RuntimeError("UNITY_R47_COPY_SOURCE_REPORT_INCOMPLETE")
        button=item(parent,103)
        if not button or not visible(button) or not enabled(button):
            raise RuntimeError("UNITY_R47_COPY_BUTTON_UNAVAILABLE")
        if not post(parent,0x111,103,button):
            raise RuntimeError("UNITY_R47_COPY_BUTTON_POST_FAILED")
        deadline=time.monotonic()+5
        copied=""
        while time.monotonic()<deadline:
            if open_clipboard(parent):
                try:
                    handle=get_clipboard(13)
                    if handle:
                        pointer=global_lock(handle)
                        if pointer:
                            copied=ctypes.wstring_at(pointer)
                            global_unlock(handle)
                finally:
                    close_clipboard()
            if copied.strip()==report:
                break
            time.sleep(.05)
        if copied.strip()!=report:
            raise RuntimeError("UNITY_R47_COPY_DIAGNOSTIC_CONTENT")
        print("UNITY_R47_GUI_COPY_DIAGNOSTIC_PASS",flush=True)
    def wait_installed(parent,seconds=900):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            if proc.poll() is not None:raise RuntimeError("R47_GUI_EXITED")
            if enabled(item(parent,123)) and matches(1):return
            # Error logs arrive when the owned GUI completes its operation.
            codes=fixed_diagnostic(parent)
            if codes:
                print("UNITY_R47_GUI_DIAGNOSTIC "+",".join(codes),flush=True)
                raise RuntimeError("UNITY_R47_GUI_INSTALL_HELD:"+",".join(codes))
            time.sleep(.25)
        print("UNITY_R47_GUI_STATE restore_enabled=%s original_match=%s translated_match=%s"%
              (bool(enabled(item(parent,123))),matches(0),matches(1)),flush=True)
        raise RuntimeError("UNITY_R47_GUI_TIMEOUT:installed")
    def click(parent,i):
        h=item(parent,i)
        if not h or not visible(h) or not enabled(h) or not post(parent,0x111,i,h):raise RuntimeError("button:"+str(i))
    try:
        h=wait("main",lambda:find(lambda x:get(title,x).startswith("Servidor R47")))
        click(h,304)
        wait("unity",lambda:visible(item(h,119)))
        click(h,119)
        dialog=wait("file-selector",lambda:find(lambda x:get(cls,x)=="#32770" and "COPIA cerrada" in get(title,x)))
        def editor():
            found=[]
            @CB
            def visit(x,_):
                if visible(x) and enabled(x) and get(cls,x)=="Edit":
                    found.append((cid(x),x))
                return True
            children(dialog,visit,0)
            direct=[x for i,x in found if i==1152]
            return direct[0] if len(direct)==1 else found[0][1] if len(found)==1 else None
        edit=wait("filename-edit",editor)
        pathbuf=ctypes.create_unicode_buffer(str(game));out=ctypes.c_size_t()
        if not send(edit,0x000C,0,ctypes.addressof(pathbuf),2,5000,ctypes.byref(out)):raise RuntimeError("selector-set-text")
        click(dialog,1)
        wait("quick-selection",lambda:enabled(item(h,122)) and enabled(item(h,120)) and "[IA_UNITY_R49_IDENTIFICACION]" in unity_log_text(h),120)
        quick=unity_log_text(h)
        if "Modelo configurado: OPUS local" not in quick or "INVENTARIO DETALLADO" in quick or "INFORME UNIFICADO" in quick:
            raise RuntimeError("UNITY_R49_SELECTION_RAN_INVENTORY")
        if txn.inventory(game.parent)!=original:raise RuntimeError("UNITY_R49_SELECTION_CHANGED_GAME")
        if enabled(item(h,121)):raise RuntimeError("universal-install-unlocked")
        print("UNITY_R49_GUI_QUICK_SELECTION_PASS "+kind,flush=True)
        click(h,122)
        if kind=="unsupported":
            wait("unsupported",lambda:enabled(item(h,120)) and "IA_UNITY_R49_OPERACION_BLOQUEADA" in unity_log_text(h),180)
            if enabled(item(h,123)) or txn.inventory(game.parent)!=original or (game.parent/"IA Traductora").exists():
                raise RuntimeError("UNITY_R49_UNSUPPORTED_CHANGED_GAME")
            print("UNITY_R49_GUI_UNSUPPORTED_NO_WRITE_PASS",flush=True)
        else:
            wait_installed(h)
            if not enabled(item(h,120)) or "INVENTARIO DETALLADO" in unity_log_text(h):
                raise RuntimeError("UNITY_R49_INSTALL_AUTOMATIC_INVENTORY")
            cache=game.parent/"IA Traductora"/".local"/"Unity"/cache_name(kind)
            journal.verify(cache,profile_targets(kind),approval.pin(doc))
            print("UNITY_R49_GUI_EXACT_MEMORY "+kind,flush=True)
            click(h,123)
            wait("restored",lambda:enabled(item(h,122)) and enabled(item(h,120)) and matches(0),660)
            if txn.inventory(game.parent)!=original:
                raise RuntimeError("r49-gui-originals-drift")
        click(h,120)
        try:
            wait("report",lambda:report_ready(h),660)
        except RuntimeError as error:
            if str(error)=="UNITY_R47_GUI_TIMEOUT:report":
                print("UNITY_R49_GUI_REPORT_CHECK "+(",".join(report_probe(h)) or "NO_REPORT_MARKERS"),flush=True)
            raise
        wait("report-complete",lambda:enabled(item(h,120)),30)
        copy_diagnostic(h)
        if txn.inventory(game.parent)!=original:
            raise RuntimeError("UNITY_R49_DIAGNOSTIC_CHANGED_GAME")
        print("UNITY_R49_GUI_EXPLICIT_REPORT_PASS "+kind,flush=True)
        if not post(h,0x10,0,0) or proc.wait(timeout=30)!=0:raise RuntimeError("gui-close")
        if kind!="unsupported":print("UNITY_R49_GUI_EXACT_INSTALL_RESTORE_PASS "+kind,flush=True)
    finally:
        if proc.poll() is None:proc.kill();proc.wait(timeout=10)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("exe","game","approval"):p.add_argument("--"+n,type=Path,required=True)
    p.add_argument("--kind",choices=("mono","il2cpp","unsupported"),required=True);v=p.parse_args()
    smoke(v.exe.resolve(strict=True),v.game.resolve(strict=True),approval.validate(approval.read_json(v.approval,2*1024*1024)),v.kind)
