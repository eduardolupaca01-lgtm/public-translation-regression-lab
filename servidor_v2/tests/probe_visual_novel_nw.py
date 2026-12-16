"""Use a real Windows NW.js renderer with a neutral Visual Novel scene.

The real installer, worker and launcher are exercised by the package round-trip
test. This probe runs the installed bridge in Chromium and checks what the two
game callbacks actually receive. No game files are imported.
"""
from pathlib import Path
import argparse
import json
import secrets
import shutil
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from probe_r51_nw_runtime import get_runtime, qa_directory

ENGINE = """window.Renderer=function(){};window.Renderer_Canvas=function(){};"""
SCENE = r"""
// com.degica.vnm.default Component_MessageTextRenderer commandShowChoice commandShowChoices
window.vn = {};
window.lcsm = function (value) { return value; };
var options = [{text: "Open the door.", action: 17}, {text: "Close the door.", action: 23}];
window.SceneManager = {scene: {choices: options}};
var spoken = "";
function finish(ok) {
    var stats = window.__IA_VISUAL_NOVEL_LIVE__.status();
    require("fs").writeFileSync("vnm-result.json", JSON.stringify({
        ok: ok, translated: stats.translated, failed: stats.failed, code: stats.lastError,
        dialogue: spoken, choices: options.map(function(c) { return c.text; })
    }));
    nw.App.quit();
}
vn.Component_GameSceneBehavior = function () { this.object = SceneManager.scene; };
vn.Component_GameSceneBehavior.prototype.showChoices = function (callback) {
    document.getElementById("choices").textContent = this.object.choices.map(function(c) {
        return c.text;
    }).join(" / ");
    callback(this.object.choices[1].action);
};
vn.Component_MessageBehavior = function () {};
vn.Component_MessageBehavior.prototype.showMessage = function (sender, params) {
    spoken = lcsm(params.message);
    document.getElementById("line").textContent = spoken;
    new vn.Component_GameSceneBehavior().showChoices(function(action) {
        finish(params.characterId === 7 && action === 23 && options[0].action === 17);
    });
};
window.addEventListener("load", function () {
    new vn.Component_MessageBehavior().showMessage(null, {
        message: "Thank you for helping me.", characterId: 7
    });
});
"""

def prepare(root, archive):
    # The Go test owns this newly created, empty temporary directory.
    if not root.is_dir() or any(root.iterdir()):
        raise ValueError("IA_VNM_NW_FIXTURE_NOT_EMPTY")
    with qa_directory("vnm-nw-") as tmp:
        runtime, _ = get_runtime(tmp, archive)
        for f in runtime.iterdir():
            shutil.move(str(f), str(root / f.name))
    print("IA_VNM_NW_RUNTIME", {p.name: p.stat().st_size for p in root.iterdir() if p.is_file()})
    (root / "nw.exe").rename(root / "Game.exe")
    (root / "package.json").write_text(json.dumps({
        "name": "ia-vnm-test-" + secrets.token_hex(6), "main": "index.html",
        "window": {"width": 720, "height": 400}, "chromium-args": "--disable-gpu"
    }), encoding="utf8")
    (root / "data/lib").mkdir(parents=True)
    (root / "data/lib/boot.js").write_text("// test", "utf8")
    (root / "data/lib/live2d.min.js").write_text("// test", "utf8")
    (root / "data/ENGINE.js").write_text(ENGINE, "utf8")
    (root / "data/SCRIPTS.js").write_text(SCENE, "utf8")
    (root / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><body><p id="line"></p><p id="choices"></p>'
        '<script src="data/ENGINE.js"></script><script src="data/lib/boot.js"></script>'
        '<script src="data/SCRIPTS.js"></script></body>', "utf8")

def exercise(root):
    proc = subprocess.Popen([str(root / "Visual Novel IA.exe")], cwd=root)
    try:
        proc.wait(timeout=100)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"], capture_output=True)
        raise RuntimeError("IA_VNM_NW_LAUNCH_TIMEOUT") from None
    result = json.loads((root / "vnm-result.json").read_text("utf8"))
    if (not result["ok"] or result["failed"] or result["translated"] != 3
            or "gracias" not in result["dialogue"].lower()
            or not all("puerta" in label.lower() for label in result["choices"])):
        raise RuntimeError("IA_VNM_NW_DIALOGUE_OR_CHOICES_FAILED " + str(result))
    bridge = root / "data/IATraductora/bridge.json"
    for _ in range(100):
        if not bridge.exists():
            break
        time.sleep(.1)
    if bridge.exists():
        raise RuntimeError("IA_VNM_NW_SESSION_NOT_WITHDRAWN")
    print("IA_VNM_NW_RENDERER_DIALOGUE_AND_CHOICES_PASS", json.dumps(result))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("--prepare",type=Path)
    args = parser.parse_args()
    if args.prepare:
        prepare(args.root, args.prepare)
    else:
        exercise(args.root)
