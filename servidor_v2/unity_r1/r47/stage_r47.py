"""Stage the R47 detailed Unity report over the R36/R37 build in a disposable tree."""
import argparse
import hashlib
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r37"))
from stage_r37 import stage as stage_r37


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("r47-stage-marker:" + old[:80])
    return text.replace(old, new, 1)


def stage(source, dest, worker):
    source = Path(source).resolve()
    dest = Path(dest).resolve()
    worker = Path(worker).resolve()
    if not source.is_dir() or not worker.is_file():
        raise ValueError("UNITY_R47_STAGE_INPUT_INVALID")
    worker_bytes = worker.read_bytes()
    if len(worker_bytes) < 1024 or worker_bytes[:2] != b"MZ":
        raise ValueError("UNITY_R47_WORKER_INVALID")

    # Reuse the already-reviewed R36 transaction and R37 single-action UI stage.
    stage_r37(source, dest, worker)
    folder = dest / "cmd" / "servidor"
    shutil.copyfile(HERE / "unity_ui_windows.go", folder / "unity_ui_windows.go")
    shutil.copyfile(HERE / "unity_ui_windows_test.go", folder / "unity_ui_windows_test.go")

    main = folder / "ui_windows.go"
    text = main.read_text(encoding="utf8")
    text = text.replace("Servidor R47 — Unity R37", "Servidor R47 — Unity R47")
    text = text.replace("Servidor R47 · Unity", "Servidor R47 · Unity R47")
    text = once(
        text,
        'case iaCmdCopy:\n            if lparam==ui.copyBtn{\n                if ui.godotActive{',
        'case iaCmdCopy:\n            if lparam==ui.copyBtn{\n                if ui.unityActive{\n                    if err:=iaCopyDiagnostics(hwnd,ui.unityLogText);err!=nil{iaUnityLog(ui,"[IA_UNITY_COPIAR_ERROR]")}else{iaSet(ui.unityStatus,"Diagnóstico Unity copiado.")}\n                }else if ui.godotActive{',
    )
    main.write_text(text, encoding="utf8")

    embedded = folder / "unity_r10_runtime.exe"
    if not embedded.is_file():
        raise ValueError("UNITY_R47_STAGED_WORKER_MISSING")
    if hashlib.sha256(embedded.read_bytes()).digest() != hashlib.sha256(worker_bytes).digest():
        raise ValueError("UNITY_R47_STAGED_WORKER_HASH")
    if "unityR47InventoryInspect" not in (folder / "unity_ui_windows.go").read_text(encoding="utf8"):
        raise ValueError("UNITY_R47_UI_OVERLAY_MISSING")
    print("UNITY_R47_DETAILED_DIAGNOSTIC_AND_EMBEDDED_WORKER_STAGED", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("source", "dest", "worker"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    stage(args.source, args.dest, args.worker)
