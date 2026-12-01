"""Stage the R49 Unity interaction on top of the exact R48/R47 overlay."""
import argparse
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r47"))
from stage_r47 import stage as stage_r47, verify_copy_route


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("R49_STAGE_MARKER:" + old[:100])
    return text.replace(old, new, 1)


def prune_unused_go_imports(text):
    """Remove imports unused after a staged test is replaced (single or grouped Go imports)."""
    declarations = []
    for match in re.finditer(r"(?m)^import[ \t]*", text):
        start = match.start()
        cursor = match.end()
        if cursor < len(text) and text[cursor] == "(":
            close = text.find(")", cursor + 1)
            if close < 0:
                raise ValueError("R49_GO_IMPORT_UNCLOSED")
            raw = text[cursor + 1:close]
            end = close + 1
        else:
            newline = text.find("\n", cursor)
            end = len(text) if newline < 0 else newline
            raw = text[cursor:end]
        declarations.append((start, end, raw))
    if not declarations:
        return text

    outside_parts = []
    last = 0
    for start, end, _ in declarations:
        outside_parts.append(text[last:start])
        last = end
    outside_parts.append(text[last:])
    outside = "\n".join(outside_parts)

    replacements = []
    for start, end, raw in declarations:
        specs = []
        for piece in re.split(r"[;\n]+", raw):
            piece = piece.strip()
            if not piece or piece.startswith("//"):
                continue
            item = re.match(
                r'(?:(?P<alias>[A-Za-z_][A-Za-z0-9_]*|\.)[ \t]+)?(?P<path>"(?:\\.|[^"\\])*")',
                piece,
            )
            if item is None:
                raise ValueError("R49_GO_IMPORT_UNPARSEABLE:" + piece[:80])
            alias = item.group("alias")
            path = item.group("path")[1:-1]
            qualifier = alias or path.rsplit("/", 1)[-1]
            if qualifier in ("_", ".", "C") or re.search(
                r"\b" + re.escape(qualifier) + r"\s*\.", outside
            ):
                specs.append(piece)
        replacement = "" if not specs else "import (\n\t" + "\n\t".join(specs) + "\n)"
        replacements.append((start, end, replacement))

    for start, end, replacement in reversed(replacements):
        text = text[:start] + replacement + text[end:]
    return text



def remove_test(text, name):
    marker = "func " + name + "("
    if text.count(marker) != 1:
        raise ValueError("R49_TEST_MARKER:" + name)
    start = text.index(marker)
    end = text.find("\nfunc ", start + len(marker))
    if end == -1:
        raise ValueError("R49_TEST_END:" + name)
    return prune_unused_go_imports(text[:start] + text[end + 1:])

def stage(source, dest, worker):
    stage_r47(source, dest, worker)
    folder = Path(dest) / "cmd" / "servidor"
    main = folder / "ui_windows.go"
    text = main.read_text(encoding="utf8")
    text = once(text, "    unityPilotState,unityPendingPilot,unityPilotResult string",
                "    unityPilotState,unityPendingPilot,unityPilotResult string\n"
                "    unityIdentityText,unityOperationNote,unityMode string\n"
                "    unityDetailsLabel uintptr")
    text = once(text, "Servidor R47 — Unity R47", "Servidor R47 — Unity R49")
    text = once(text, "Servidor R47 · Unity R47", "Servidor R47 · Unity R49")
    verify_copy_route(text)
    main.write_text(text, encoding="utf8")

    theme = folder / "ui_theme_windows.go"
    text = theme.read_text(encoding="utf8")
    text = once(text, 'case iaCmdUnityInspect: text="2. ANALIZAR UNITY"',
                'case iaCmdUnityInspect: text="Estado de IA Traductora"')
    theme.write_text(text, encoding="utf8")

    overlay = folder / "unity_ui_windows.go"
    text = overlay.read_text(encoding="utf8")
    text = once(text, 'ui.unityPilot = iaControl(h, "BUTTON", "INSTALAR IA TRADUCTORA", 0, 230, 302, 782, 59, iaCmdUnityPilot)',
                'ui.unityPilot = iaControl(h, "BUTTON", "INSTALAR IA TRADUCTORA", iaWSDisabled, 230, 302, 382, 59, iaCmdUnityPilot)')
    text = once(text, 'ui.unityCheck = iaControl(h, "STATIC", "Estado de IA Traductora", 0, 230, 379, 760, 31, 0)',
                'ui.unityCheck = iaControl(h, "BUTTON", "Estado de IA Traductora", iaWSDisabled, 630, 302, 382, 59, iaCmdUnityInspect)\n'
                '\tui.unityDetailsLabel = iaControl(h, "STATIC", "Estado de instalación:", 0, 230, 379, 760, 31, 0)')
    text = once(text, "Selecciona un videojuego Unity para analizarlo.", "Selecciona un videojuego Unity.")
    text = once(text, "[IA_UNITY_R47] Informe detallado preparado. El inventario se ejecuta al seleccionar el EXE.",
                "[IA_UNITY_R49] Selecciona el juego. El informe detallado se abre desde Estado de IA Traductora.")
    text = once(text, "ui.unityCheck, ui.unityLogs, ui.unityStatus, ui.unityRestore,",
                "ui.unityCheck, ui.unityDetailsLabel, ui.unityLogs, ui.unityStatus, ui.unityRestore,")
    text = once(text, '{ui.unityPilot, ui.unityActive && !ui.busy && pilotAllowed(ui.unityPilotState, "install")},',
                '{ui.unityPilot, ui.unityActive && !ui.busy && ui.unityFile != ""},\n'
                '\t\t{ui.unityCheck, ui.unityActive && !ui.busy && ui.unityFile != ""},')
    # Only the three obsolete automatic-flow functions are at this tail.
    if text.count("func iaUnitySelect(") != 1 or text.count("func iaUnityFinish(") != 1:
        raise ValueError("R49_UI_FLOW_MARKER")
    tail = text[text.index("func iaUnitySelect("):]
    if re.findall(r'(?m)^func (\w+)\(', tail) != ["iaUnitySelect","iaUnityStart","iaUnityFinish"]:
        raise ValueError("R49_UI_FLOW_UNEXPECTED_FUNCTION")
    overlay.write_text(text[:text.index("func iaUnitySelect(")], encoding="utf8")

    pilot = folder / "pilot_ui_windows.go"
    text = pilot.read_text(encoding="utf8")
    if text.count("func iaPilotStart(") != 1:
        raise ValueError("R49_PILOT_FLOW_MARKER")
    tail = text[text.index("func iaPilotStart("):]
    if re.findall(r'(?m)^func (\w+)\(', tail) != ["iaPilotStart","iaPilotFinish"]:
        raise ValueError("R49_PILOT_FLOW_UNEXPECTED_FUNCTION")
    pilot.write_text(text[:text.index("func iaPilotStart(")], encoding="utf8")
    shutil.copyfile(HERE / "flow_windows.go.txt", folder / "unity_r49_flow_windows.go")
    shutil.copyfile(HERE / "flow_windows_test.go.txt", folder / "unity_r49_flow_windows_test.go")

    # These old behavior tests are replaced, not disabled: R49 asserts
    # the new flow and fresh admission. Historical sources stay unmodified.
    old_ui = folder / "unity_ui_windows_test.go"
    old_ui.write_text(remove_test(old_ui.read_text(encoding="utf8"),
                                  "TestUnityR37SelectionAutomaticallyRunsReadOnlyReport"), encoding="utf8")
    old_pilot = folder / "pilot_ui_windows_test.go"
    old_pilot.write_text(remove_test(old_pilot.read_text(encoding="utf8"),
                                     "TestUnityR36IndependentDispatch"), encoding="utf8")
    print("UNITY_R49_EXPLICIT_DIAGNOSTIC_AND_FRESH_INSTALL_STAGED", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("source", "dest", "worker"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    stage(args.source, args.dest, args.worker)
