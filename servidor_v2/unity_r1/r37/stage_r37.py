"""Stage the R37 Unity UI over R36 in a disposable tree only."""
import argparse
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r36"))
from stage_r36 import stage as stage_r36

def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("r37-stage-marker:" + old[:80])
    return text.replace(old, new, 1)

def stage(source, dest, worker):
    stage_r36(source, dest, worker)
    folder = dest / "cmd" / "servidor"

    # Replace only the Unity UI overlay in this temporary build tree.
    shutil.copyfile(HERE / "unity_ui_windows.go", folder / "unity_ui_windows.go")
    shutil.copyfile(HERE / "unity_ui_windows_test.go", folder / "unity_ui_windows_test.go")

    # Refresh the complete diagnostic after install/restore so the report and
    # button states never remain stale after a successful or failed action.
    pilot = folder / "pilot_ui_windows.go"
    text = pilot.read_text(encoding="utf8")
    text = once(
        text,
        'iaSet(ui.unityStatus,"Piloto QA: "+state+". Instalación completa aún pendiente.")',
        'iaSet(ui.unityStatus,"Operación finalizada. Actualizando el informe Unity...");iaUnityStart(ui)',
    )
    pilot.write_text(text, encoding="utf8")

    theme = folder / "ui_theme_windows.go"
    text = theme.read_text(encoding="utf8")
    text = text.replace("INSTALAR PERFIL UNITY", "INSTALAR IA TRADUCTORA")
    text = text.replace("RESTAURAR UNITY", "Restaurar Unity")
    theme.write_text(text, encoding="utf8")

    main = folder / "ui_windows.go"
    text = main.read_text(encoding="utf8")
    text = text.replace(
        "Servidor R47 — UNITY diagnóstico (QA)",
        "Servidor R47 — Unity R37",
    )
    text = text.replace("Servidor R47 · QA", "Servidor R47 · Unity")
    main.write_text(text, encoding="utf8")

    print("UNITY_R37_UNIFIED_REPORT_SINGLE_INSTALL_ACTION_STAGED", flush=True)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("source", "dest", "worker"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    stage(args.source, args.dest, args.worker)
