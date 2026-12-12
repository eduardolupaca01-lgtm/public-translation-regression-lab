#!/usr/bin/env python3
"""New SRPG integration seam over the verified six-engine assembly.
No engine source is taken from external historical repositories.
"""
import hashlib,json
from pathlib import Path
import apply_flash_ra06 as baseline
ROOT=Path(__file__).resolve().parents[1]
STAMP='.srpg-ra12-source-state.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError('SRPG_INTEGRATION_ANCHOR:'+a[:100])
    return s.replace(a,b,1)
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        r=json.loads(stamp.read_text('utf8'))
        if not r or any(sha(root/p)!=v for p,v in r.items()):raise RuntimeError('SRPG_SOURCE_RECEIPT_CHANGED')
        print('SRPG_SOURCE_RECEIPT_VERIFIED');return
    baseline.apply(root)
    receipt=json.loads((root/baseline.STAMP).read_text('utf8'))
    updates={}
    def source(path):
        if path not in receipt or sha(root/path)!=receipt[path]:raise RuntimeError('SRPG_BASE_CHANGED:'+path)
        return (root/path).read_text('utf8')
    p='cmd/servidor/main.go';s=source(p)
    s=once(s,' if flashEntrypoint(){return}',' if srpgEntrypoint(){return}\n if flashEntrypoint(){return}')
    updates[p]=s
    p='worker/IATraductora.py';s=source(p)
    s=once(s,'def main():\n    if len(sys.argv)==3 and sys.argv[1]=="--flash-ra-root":','def main():\n    if len(sys.argv)==4 and sys.argv[1]=="--srpg-ra-root":\n        from srpg_ra_runtime import run_srpg\n        engine=Path(sys.executable if getattr(sys,"frozen",False) else __file__).absolute().parent\n        run_srpg(Path(sys.argv[2]),engine,lambda folder:NeuralOPUS(folder,pilot_threads=min(2,max(1,(os.cpu_count() or 2)//2))),native_quality_reason,sys.argv[3])\n        return\n    if len(sys.argv)==3 and sys.argv[1]=="--flash-ra-root":')
    updates[p]=s
    p='cmd/servidor/ui_windows.go';s=source(p)
    # The current branch already carries SRPG and SIGLUS navigation beside
    # Flash. Preserve that integrated UI rather than replaying the older
    # six-engine insertion over its newer seven/eight-engine layout.
    if not ("srpgActive bool" in s and "iaSRPGAction(ui" in s and "iaCreateSRPGControls(ui)" in s):
        s=once(s,'    flashActive bool','    srpgActive bool\n    srpgBtn,srpgInfo,srpgInput,srpgBrowse,srpgInstall,srpgCheck,srpgLogs,srpgStatus,srpgRestore uintptr\n    srpgFile,srpgLogText,srpgResult string\n    flashActive bool')
        if '||ui.flashActive||ui.srpgActive||ui.gameFile==""' not in s:
            s=once(s,'||ui.flashActive||ui.gameFile==""','||ui.flashActive||ui.srpgActive||ui.gameFile==""')
        if '|| ui.flashActive || ui.srpgActive{return 0}' not in s:
            s=once(s,'|| ui.flashActive{return 0}','|| ui.flashActive || ui.srpgActive{return 0}')
    s=once(s,'        case 305:\n            if lparam==ui.flashBtn','        case 306:\n            if lparam==ui.srpgBtn{iaSwitchProgram(ui,6)}\n        case iaCmdSRPGBrowse:\n            if lparam==ui.srpgBrowse{iaSRPGSelect(ui)}\n        case iaCmdSRPGInstall:\n            if lparam==ui.srpgInstall{iaSRPGAction(ui,"install")}\n        case iaCmdSRPGStatus:\n            if lparam==ui.srpgCheck{iaSRPGAction(ui,"status")}\n        case iaCmdSRPGRestore:\n            if lparam==ui.srpgRestore{iaSRPGAction(ui,"restore")}\n        case 305:\n            if lparam==ui.flashBtn')
    s=once(s,'                if ui.flashActive{','                if ui.srpgActive{\n                    if err:=iaCopyDiagnostics(hwnd,ui.srpgLogText);err!=nil{iaSRPGLog(ui,"[SRPG_COPY_ERROR]")}else{iaSet(ui.srpgStatus,"Diagnostico SRPG copiado.")}\n                }else if ui.flashActive{')
    s=once(s,'    case iaWMFlashDone:','    case iaWMSRPGDone:\n        iaSRPGFinish(ui);return 0\n    case iaWMFlashDone:')
    s=once(s,'"UNITY","FLASH","+"','"UNITY","FLASH","SRPG","+"')
    s=once(s,'        if label=="FLASH"{ui.flashBtn=control}','        if label=="FLASH"{ui.flashBtn=control}\n        if label=="SRPG"{ui.srpgBtn=control}')
    s=once(s,'    iaCreateFlashControls(ui)','    iaCreateFlashControls(ui)\n    iaCreateSRPGControls(ui)')
    s=once(s,'&&!ui.flashActive{','&&!ui.flashActive&&!ui.srpgActive{')
    s=once(s,'        if msg.Message==0x0100&&msg.WParam==0x79&&ui.jsonSummary','        if msg.Message==0x0100&&msg.WParam==0x79&&ui.srpgActive&&!ui.busy{\n            if msg.LParam&(1<<30)==0{iaSRPGAction(ui,"status")};continue\n        }\n        if msg.Message==0x0100&&msg.WParam==0x79&&ui.jsonSummary')
    updates[p]=s
    p='cmd/servidor/ui_renpy_windows.go';s=source(p)
    if not ("ui.srpgActive=section==6" in s and "iaRefreshSRPG(ui)" in s and "ui.srpgBtn" in s):
        s=once(s,'section>5{return}','section>6{return}')
        if 'ui.srpgActive=section==6' not in s:
            s=once(s,'ui.flashActive=section==5','ui.flashActive=section==5;ui.srpgActive=section==6')
        if '"FLASH","SRPG"' not in s:
            s=once(s,'\t label:=[]string{"REN\'PY","RPG","WEB","GODOT","UNITY","FLASH"}[section]',' for _,h:=range []uintptr{ui.srpgInfo,ui.srpgInput,ui.srpgBrowse,ui.srpgInstall,ui.srpgCheck,ui.srpgLogs,ui.srpgStatus,ui.srpgRestore}{show(h,section==6)}\n\t label:=[]string{"REN\'PY","RPG","WEB","GODOT","UNITY","FLASH","SRPG"}[section]')
        if 'iaRefreshSRPG(ui)' not in s:
            s=once(s,'iaRefreshFlash(ui)\n','iaRefreshFlash(ui);iaRefreshSRPG(ui)\n')
        if 'ui.srpgBtn,ui.hwnd' not in s:
            s=once(s,'ui.flashBtn,ui.hwnd','ui.flashBtn,ui.srpgBtn,ui.hwnd')
    updates[p]=s
    p='cmd/servidor/ui_theme_windows.go';s=source(p)
    if not ("case iaCmdMenuSRPG" in s and "iaIsSRPGButton(id)" in s and "ui.srpgStatus" in s):
        s=once(s,'\tcase 306:\n\t\treturn "+", true','\tcase 306:\n\t\treturn "SRPG", true\n\tcase 307:\n\t\treturn "+", true')
        if ' && !ui.srpgActive' not in s:
            s=once(s,' && !ui.flashActive',' && !ui.flashActive && !ui.srpgActive')
        if '\tcase 306:\n\t\treturn ui.srpgActive' not in s:
            s=once(s,'\tcase 305:\n\t\treturn ui.flashActive','\tcase 305:\n\t\treturn ui.flashActive\n\tcase 306:\n\t\treturn ui.srpgActive')
        if 'iaIsSRPGButton(id)' not in s:
            if s.count('(iaIsUnityRAButton(id)||iaIsFlashButton(id))')!=3:raise RuntimeError('SRPG_THEME_ANCHORS')
            s=s.replace('(iaIsUnityRAButton(id)||iaIsFlashButton(id))','(iaIsUnityRAButton(id)||iaIsFlashButton(id)||iaIsSRPGButton(id))')
        if 'id>=300&&id<=307' not in s:
            s=once(s,'id>=300&&id<=306','id>=300&&id<=307')
        if '||title=="SRPG"' not in s:
            s=once(s,'||title=="FLASH"','||title=="FLASH"||title=="SRPG"')
        if 'case iaCmdSRPGBrowse: text="EXE"' not in s:
            s=once(s,'    case iaCmdFlashBrowse: text="SWF / EXE"','    case iaCmdSRPGBrowse: text="EXE"\n    case iaCmdSRPGInstall: text="2. INSTALAR TRADUCTOR"\n    case iaCmdSRPGStatus: text="Estado IA Traductora"\n    case iaCmdSRPGRestore: text="Restaurar SRPG"\n    case iaCmdFlashBrowse: text="SWF / EXE"')
    updates[p]=s
    p='cmd/servidor/ui_theme_windows_test.go';s=source(p)
    if "iaCmdMenuSRPG" not in s or "rightOrder := []string" not in s:
        s=once(s,'        306: "+",','        306: "SRPG",\n        307: "+",')
    if "TestSRPGNavigationIndependent" not in s and "iaCmdMenuSRPG" not in s:
        s+='\nfunc TestSRPGNavigationIndependent(t *testing.T){\n u:=&iaUI{srpgActive:true}\n if !iaNavigationActive(306,u)||iaNavigationActive(301,u)||iaNavigationActive(305,u){t.Fatal("SRPG selection leaked")}\n}\n'
    updates[p]=s
    # Exact previous composition receipt protects all other source paths.
    # The six seams above are the only shared-file changes.
    for p,s in updates.items():(root/p).write_bytes(s.encode('utf8'))
    added=['srpg_ra/adapter.js','srpg_ra/install.go','srpg_ra/install_test.go','srpg_ra/path_windows.go','srpg_ra/path_other.go','srpg_ra/path_windows_test.go','worker/srpg_ra_runtime.py','cmd/servidor/srpg_ra.go','cmd/servidor/srpg_process_windows.go','cmd/servidor/srpg_process_other.go','cmd/servidor/ui_srpg_windows.go','tests/test_srpg_ra01.py','tests/test_srpg_ra01.js','tools/probe_srpg_ra01_package.py','tools/apply_srpg_ra12.py','docs/SRPG_RA12_EXPERIMENTAL.md','srpg_ra/native_assets.go','srpg_ra/packed.go','srpg_ra/codec_windows.go','srpg_ra/codec_other.go','srpg_ra/loose_launcher.go','srpg_ra/native/codec.cpp','cmd/srpg-launcher/main_windows.go','cmd/srpg-launcher/main_other.go','worker/srpg_packed_runtime.py','tools/build_srpg_ra02.ps1','srpg_ra/packed_test.go','tests/test_srpg_packed.py','srpg_ra/inplace.go','srpg_ra/inplace_test.go','srpg_ra/closed_windows.go','srpg_ra/closed_other.go','worker/srpg_inplace_runtime.py','tests/test_srpg_inplace.py','srpg_ra/inplace_upgrade.go','srpg_ra/inplace_publish.go','srpg_ra/inplace_publish_test.go','srpg_ra/inplace_publish_windows_test.go','srpg_ra/live_archive.go','srpg_ra/live_adapter.js','worker/srpg_native_live.py','worker/srpg_live_payload.py','tests/test_srpg_native_live.py','tests/test_srpg_native_live.js','srpg_ra/live_archive_test.go','tools/probe_srpg_legacy_jscript.py','tests/srpg_legacy_host.js','worker/srpg_warm_index.py','worker/srpg_priority.py','tests/test_srpg_late_page.js']
    adapter=(root/'srpg_ra/live_adapter.js').read_text('utf8')
    (root/'worker/srpg_live_payload.py').write_bytes(('ADAPTER='+repr(adapter)+'\n').encode('utf8'))
    paths=set(receipt)|set(added)
    stamp.write_text(json.dumps({p:sha(root/p) for p in sorted(paths)},sort_keys=True,indent=2)+'\n')
    print('SRPG_RA12_SOURCE_COMPOSED',len(paths))
if __name__=='__main__':apply()
