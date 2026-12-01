"""Build the five-engine candidate in a disposable source tree."""
import argparse,json,re,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r29"))
from stage_r29 import stage as stage_r29
from source_audit import verify
from r32_errors import CODES
def once(s,a,b):
    if s.count(a)!=1:raise ValueError("r32-stage-marker:"+a)
    return s.replace(a,b)
def stage(source,dest,worker):
    verify(source);stage_r29(source,dest,worker)
    folder=dest/"cmd/servidor";p=folder/"pilot_ui_windows.go";s=p.read_text(encoding="utf8")
    for a,b in (("ia-unity-r29-pilot-v1","ia-unity-r32-pilot-v1"),("--r29-pilot","--r32-pilot"),
                ("servidor-unity-r29-","servidor-unity-r32-"),("IA_UNITY_R29]","IA_UNITY_R32]")):
        if a not in s:raise ValueError("r32-ui-marker:"+a)
        s=s.replace(a,b)
    s=once(s,"r.Rows==11","r.Rows==20")
    s=once(s,'"installed","restored","conflict")','"installed","restored","conflict","legacy")')
    s,n=re.subn(r'if action=="restore"\{return [^\n]+\}', 'if action=="restore"{return unityOneOf(state,"installed","pending","legacy")}',s)
    if n!=1:raise ValueError("r32-restore-ui-marker")
    s=once(s,' if r.State=="unsupported"{',' if r.State=="legacy"{return "[IA_UNITY_R32] Restaura la muestra anterior antes de actualizar."}\n if r.State=="unsupported"{')
    # Keep only a whitelist of exact fixed worker codes. Do not expose
    # raw stderr in the GUI or CI logs; earlier routes stay unchanged.
    diagnostic='''  for _,line:=range bytes.Split(stderr.buf.Bytes(),[]byte("\\n")){
   for _,code:=range []string{'''+",".join(json.dumps(c) for c in CODES)+'''}{
    if bytes.Equal(bytes.TrimSpace(line),[]byte(code)){return result,errors.New(code)}
   }
  }
'''
    s=once(s,'  return result,errors.New("IA_UNITY_PILOT_OPERATION_HELD")',
        diagnostic+'  return result,errors.New("IA_UNITY_PILOT_OPERATION_HELD")')
    p.write_text(s,encoding="utf8")
    p=folder/"pilot_ui_windows_test.go";p.write_text(p.read_text(encoding="utf8").replace("ia-unity-r29-pilot-v1","ia-unity-r32-pilot-v1").replace("TestUnityR29","TestUnityR32"),encoding="utf8")
    (folder/"r29_cached_routes_test.go").unlink()
    shutil.copyfile(HERE/"cached_routes_test.go.txt",folder/"r32_cached_routes_test.go")
    shutil.copyfile(HERE.parent/"r26/frozen_bridge_test.go.txt",folder/"r32_mono_bridge_test.go")
    if verify(dest,staged=True)!=315 or verify(source)!=318:raise ValueError("r32-stable-source")
    print("UNITY_R32_STAGED_5_MOTORS_STABLE_315_PLUS_3_UI_OVERLAYS",flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("source","dest","worker"):p.add_argument("--"+n,type=Path,required=True)
    v=p.parse_args();stage(v.source,v.dest,v.worker)
