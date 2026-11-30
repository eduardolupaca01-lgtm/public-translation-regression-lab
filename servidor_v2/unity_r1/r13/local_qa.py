"""R13 local official Unity QA. No account credentials accepted or read.
Run only original generated fixtures on an already activated Windows editor.
No GitHub runner registration and no global editor/Unity Hub modification.
"""
import argparse,hashlib,json,os,re,shutil,subprocess,sys,tempfile,xml.etree.ElementTree as ET
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
for name in ("r2","r5","r8","r9","r11"):
    sys.path.insert(0,str(ROOT/name))
from prepare_r9 import assemble as modern_assemble,VERSIONS as MODERN
from prepare_transitional import assemble as transitional_assemble,VERSIONS as TRANSITIONAL
from native_evidence import REQUIRED_NATIVE,TRANSITIONAL_NATIVE,verify_xml
from opus_source import extract_models
SOURCE_SHA="dad7c3eee4e8a9ce74732d365973c29c4514719045f8259250bef7098955f98f"
VERSIONS=tuple(sorted(set(MODERN)|set(TRANSITIONAL)))
LICENSE_FAILURE=re.compile(r"no valid unity editor license|no valid license|no license found|no active license|license is not active|failed to activate|failed to acquire (?:a )?license|licensing client failed to connect|license activation failed|licensing.+entitlement.+(?:failed|not found|no valid)|licensing.+(?:license is invalid|invalid license)",re.I)
COMPILE_FAILURE=re.compile(r"\berror CS\d{4}:|scripts have compiler errors|compilation failed|error building player because scripts had compiler errors",re.I)
PACKAGE_FAILURE=re.compile(r"an error occurred while resolving packages|package manager.+(?:failed|error)|unable to resolve packages|cannot resolve package",re.I)
GRAPHICS_FAILURE=re.compile(r"failed to initialize graphics|failed to create graphics device|no graphics device|unable to initialize the graphics",re.I)
def profile(version):
    if version in MODERN:return "modern"
    if version in TRANSITIONAL:return "transitional"
    raise ValueError("SDK profile not prepared")
def available_editors(base=None):
    if base is None:
        base=Path(os.environ.get("ProgramFiles",r"C:\Program Files"))/"Unity"/"Hub"/"Editor"
    return {version:base/version/"Editor"/"Unity.exe" for version in VERSIONS
            if (base/version/"Editor"/"Unity.exe").is_file()}
def select_editor(version,explicit=None,base=None):
    profile(version)
    editor=Path(explicit).absolute() if explicit else available_editors(base).get(version)
    if editor is None or not editor.is_file() or editor.name.lower()!="unity.exe":
        raise ValueError("UNITY_R13_EDITOR_NOT_INSTALLED")
    return editor.resolve(strict=True)
def build_fixture(dest,version):
    p=profile(version)
    (modern_assemble if p=="modern" else transitional_assemble)(dest,version)
    # Bind the NUnit evidence to the exact running editor version.
    source=(HERE/"EditorVersionTests.cs").read_text(encoding="utf8")
    (dest/"Assets/Tests/EditorVersionTests.cs").write_text(source.replace("__EXACT_VERSION__",version),encoding="utf8")
    return dest
def prepare_activation_probe(project,version):
    profile(version)
    if project.exists() or project.is_symlink():raise ValueError("probe-project-exists")
    scripts=project/"Assets/Editor";packages=project/"Packages";settings=project/"ProjectSettings"
    for directory in (scripts,packages,settings):directory.mkdir(parents=True)
    shutil.copyfile(HERE/"ActivationProbe.cs",scripts/"ActivationProbe.cs")
    (packages/"manifest.json").write_text('{"dependencies":{}}\n',encoding="utf8")
    (settings/"ProjectVersion.txt").write_text("m_EditorVersion: "+version+"\n",encoding="utf8")
    return project
def activation_args(editor,project,receipt,log):
    # Graphics are intentionally disabled ONLY for this license/Editor smoke.
    # The separate native PlayMode and standalone gates require graphics.
    return [str(editor),"-batchmode","-nographics","-quit","-projectPath",str(project),
            "-executeMethod","R13ActivationProbe.Run","--ia-activation-result",str(receipt),"-logFile",str(log)]
def activation_receipt(path,version):
    if not path.is_file() or path.stat().st_size>256:return False
    try:content=path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError,UnicodeError):return False
    return content==["IA_UNITY_EDITOR_ACTIVE_V1",version]
def run_activation(editor,version,out):
    project=prepare_activation_probe(out/"activation-fixture",version)
    receipt=out/"activation.txt";log=out/"activation-editor.log"
    try:rc=subprocess.run(activation_args(editor,project,receipt,log),timeout=900,check=False).returncode
    except subprocess.TimeoutExpired:return {"state":"HOLD_ACTIVATION_TIMEOUT","version":version,"activated_editor_executed":False,"native":False}
    except OSError:return {"state":"HOLD_EDITOR_LAUNCH","version":version,"activated_editor_executed":False,"native":False}
    if rc!=0 or not activation_receipt(receipt,version):
        state="HOLD_EDITOR_VERSION_OR_RECEIPT" if rc==0 and receipt.is_file() else diagnose(log,False)
        return {"state":state,"version":version,"activated_editor_executed":False,"native":False,"exit_code":rc}
    return {"state":"PASS_ACTIVATED_EDITOR","version":version,"activated_editor_executed":True,"native":False,
            "exit_code":rc,"activation_receipt_sha256":sha(receipt)}
def test_args(editor,project,xml,log):
    return [str(editor),"-batchmode","-projectPath",str(project),"-runTests","-testPlatform","PlayMode",
            "-testResults",str(xml),"-logFile",str(log)]
def diagnose(log,has_result=False):
    # Only read the tail, classify and return fixed codes; never publish logs.
    if not log.is_file():return "HOLD_EDITOR_DID_NOT_WRITE_LOG"
    with log.open("rb") as f:
        f.seek(max(0,log.stat().st_size-4*1024*1024));s=f.read().decode("utf8","replace")
    if LICENSE_FAILURE.search(s):return "HOLD_EDITOR_ACTIVATION"
    if COMPILE_FAILURE.search(s):return "HOLD_NATIVE_COMPILATION"
    if PACKAGE_FAILURE.search(s):return "HOLD_PACKAGE_RESOLUTION"
    if GRAPHICS_FAILURE.search(s):return "HOLD_GRAPHICS_DEVICE"
    return "HOLD_NATIVE_TESTS_FAILED" if has_result else "HOLD_EDITOR_NO_TEST_RESULTS"
def validate_result(xml,version):
    required=set(REQUIRED_NATIVE if profile(version)=="modern" else TRANSITIONAL_NATIVE)
    required.add("R13EditorVersionTests.ExactEditorVersion")
    result=verify_xml([xml],required)
    doc=ET.parse(xml).getroot()
    if doc.tag!="test-run" or doc.get("result")!="Passed":raise ValueError("NUnit overall result not passed")
    cases=list(doc.iter("test-case"))
    if any(c.get("result")!="Passed" for c in cases):raise ValueError("NUnit contains failed or skipped cases")
    if len(cases)!=int(doc.get("total","-1")):raise ValueError("NUnit case count mismatch")
    return {"required":result["required"],"passed":result["passed"],"all_cases":len(cases)}
def write_report(path,data):
    with path.open("x",encoding="utf8") as f:json.dump(data,f,indent=2,ensure_ascii=True);f.write("\n")
def run_editor(editor,version,out):
    project=out/"fixture";build_fixture(project,version)
    xml=out/"playmode.xml";log=out/"editor.log"
    try:rc=subprocess.run(test_args(editor,project,xml,log),timeout=3600,check=False).returncode
    except subprocess.TimeoutExpired:return {"state":"HOLD_EDITOR_TIMEOUT","version":version,"native":False}
    except OSError:return {"state":"HOLD_EDITOR_LAUNCH","version":version,"native":False}
    if rc!=0 or not xml.is_file():return {"state":diagnose(log,xml.is_file()),"version":version,"native":False,"exit_code":rc}
    try:proof=validate_result(xml,version)
    except (ValueError,OSError,ET.ParseError):return {"state":"HOLD_NATIVE_EVIDENCE","version":version,"native":False,"exit_code":rc}
    return {"state":"PASS_EDITOR_PLAYMODE","version":version,"native":True,"exit_code":rc,**proof,
            "result_sha256":sha(xml)}
def sha(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def build_worker(source,work):
    # Reuse only independently pinned model bytes from the user's own R46
    # executable; it is never executed, and the output stays local.
    engine=work/"engine";identity=extract_models(source,engine,SOURCE_SHA)
    dist=work/"dist";scratch=work/"build"
    worker=ROOT/"r8/unity_runtime.py"
    cmd=[sys.executable,"-m","PyInstaller","--noconfirm","--clean","--onefile","--console","--name","UnityRuntime"]
    for name in ("r2","r5","r8"):cmd+=["--paths",str(ROOT/name)]
    cmd+=["--paths",str(ROOT.parent/"worker"),"--collect-all","ctranslate2","--collect-all","sentencepiece",
          "--distpath",str(dist),"--workpath",str(scratch),"--specpath",str(work),str(worker)]
    subprocess.run(cmd,check=True,timeout=1200)
    executable=dist/"UnityRuntime.exe"
    if not executable.is_file():raise RuntimeError("UNITY_R13_WORKER_BUILD_FAILED")
    return executable,engine,identity
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--list",action="store_true");p.add_argument("--version",choices=VERSIONS)
    p.add_argument("--editor",type=Path);p.add_argument("--out",type=Path)
    p.add_argument("--prepare-only",action="store_true")
    p.add_argument("--activation-only",action="store_true",help="Execute a minimal real Editor smoke, without graphical or player certification")
    p.add_argument("--standalone",action="store_true",help="Also build real Windows Mono and IL2CPP fixtures after PlayMode passes")
    p.add_argument("--servidor-r46",type=Path,help="Your exact verified R46 Servidor.exe; required for real OPUS standalone tests")
    a=p.parse_args(argv)
    if a.list:
        found=available_editors() if os.name=="nt" else {}
        print(json.dumps({"os_supported":os.name=="nt","profiles":[{"version":v,"installed":v in found} for v in VERSIONS]},indent=2))
        return 0
    if not a.version or not a.out or (a.prepare_only and (a.standalone or a.activation_only)) or (a.activation_only and a.standalone) or (a.standalone and not a.servidor_r46):
        p.error("version and out required; standalone requires exact R46 source")
    out=a.out.absolute()
    if out.exists() or out.is_symlink():p.error("output must be a new directory")
    if a.prepare_only:
        out.mkdir(parents=True);build_fixture(out/"fixture",a.version)
        write_report(out/"report.json",{"state":"PREPARED_ONLY","version":a.version,"native":False})
        print("UNITY_R13_PREPARED_ONLY");return 0
    if os.name!="nt":print("UNITY_R13_HOLD_WINDOWS_EDITOR_REQUIRED");return 2
    try:editor=select_editor(a.version,a.editor)
    except ValueError:print("UNITY_R13_HOLD_EDITOR_NOT_INSTALLED");return 2
    if a.standalone and profile(a.version)!="modern":
        print("UNITY_R13_HOLD_STANDALONE_PROFILE_NOT_PREPARED");return 2
    out.mkdir(parents=True)
    activation=run_activation(editor,a.version,out)
    write_report(out/"activation-report.json",activation)
    if a.activation_only or not activation["activated_editor_executed"]:
        write_report(out/"report.json",activation)
        print("UNITY_R13_"+activation["state"])
        return 0 if activation["activated_editor_executed"] else 2
    report=run_editor(editor,a.version,out)
    report["activated_editor_executed"]=True
    report["activation_receipt_sha256"]=activation["activation_receipt_sha256"]
    report["standalone"]={"mono":"not-requested","il2cpp":"not-requested"}
    if a.standalone:
        report["standalone"]={"mono":"blocked","il2cpp":"blocked"}
        if report["native"]:
            try:
                # Local temp models/worker are deleted after both tests.
                with tempfile.TemporaryDirectory(prefix="unity-r13-worker-") as d:
                    worker,engine,identity=build_worker(a.servidor_r46.resolve(strict=True),Path(d))
                    report["model_identity"]=identity
                    from windows_acceptance import run
                    for backend in ("mono","il2cpp"):
                        try:
                            run(editor,worker,engine,a.version,backend,out/(backend+".json"))
                            report["standalone"][backend]="passed"
                        except Exception:
                            report["standalone"][backend]="failed"
            except Exception:report["standalone_build"]="failed"
    write_report(out/"report.json",report)
    print("UNITY_R13_"+report["state"])
    return 0 if report["native"] and (not a.standalone or all(x=="passed" for x in report["standalone"].values())) else 2
if __name__=="__main__":raise SystemExit(main())
