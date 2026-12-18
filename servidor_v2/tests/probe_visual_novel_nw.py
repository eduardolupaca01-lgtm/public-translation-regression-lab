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
from visual_novel_probe_cleanup import wait_for_file_release

ENGINE = """window.Renderer=function(){};window.Renderer_Canvas=function(){};"""
SCENE = r"""
// com.degica.vnm.default Component_MessageTextRenderer commandShowChoice commandShowChoices
(function(){
var fs = nw.require("fs"), path = nw.require("path");
var file = path.join(path.dirname(process.execPath), "vnm-result.json");
function report(value) {
    fs.writeFileSync(file, JSON.stringify(value), "utf8");
    nw.App.quit();
}
window.onerror = function(msg, src, line) {
    report({ok:false, code:String(msg).slice(0,160), line:line});
};
window.addEventListener("unhandledrejection",function(e) {
    report({ok:false,code:String(e.reason).slice(0,160)});
});
setTimeout(function(){ report({ok:false,code:"VNM_CALLBACK_TIMEOUT"}); }, 35000);
window.vn = {};
window.lcsm = function (value) { return value; };
var options = [{text: "Open the door.", action: 17}, {text: "Close the door.", action: 23}];
window.SceneManager = {scene: {choices: options}};
var spoken = "";
function finish(ok) {
    var state = window.__IA_VISUAL_NOVEL_LIVE__ || {};
    var stats = state.status ? state.status() : state;
    report({
        ok: ok, translated: stats.translated, failed: stats.failed, code: stats.lastError,
        dialogue: spoken, choices: options.map(function(c) { return c.text; })
    });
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
})();
"""

def prepare(root, archive):
    # The Go test owns this newly created, empty temporary directory.
    if not root.is_dir() or any(root.iterdir()):
        raise ValueError("IA_VNM_NW_FIXTURE_NOT_EMPTY")
    with qa_directory("vnm-nw-") as tmp:
        runtime, _ = get_runtime(tmp, archive)
        for f in runtime.iterdir():
            shutil.move(str(f), str(root / f.name))
    print("IA_VNM_NW_RUNTIME_BYTES", (root / "nw.dll").stat().st_size)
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
    status=root/"IA Traductora/.local/VisualNovel/engine/worker.status"
    deadline=time.monotonic()+65
    try:
        while proc.poll() is None:
            if status.is_file():
                state=json.loads(status.read_text("utf8")).get("code","")
                if state and state not in {"IA_VISUAL_NOVEL_WORKER_VALIDADO","IA_VISUAL_NOVEL_SESSION_READY"}:
                    raise subprocess.TimeoutExpired("startup",0)
            if time.monotonic()>=deadline:
                raise subprocess.TimeoutExpired("renderer",65)
            time.sleep(.25)
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"], capture_output=True)
        status=root/"IA Traductora/.local/VisualNovel/engine/worker.status"
        code=json.loads(status.read_text("utf8"))["code"] if status.exists() else "NO_STATUS"
        report=root/"vnm-result.json"
        print("IA_VNM_NW_STATUS",code,report.read_text("utf8")[:260] if report.exists() else "NO_CALLBACK")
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
    engine = root / "IA Traductora/.local/VisualNovel/engine"
    # Do not race the OPUS bootloader or Chromium's renderer cleanup when the
    # Go integration test restores the installation and removes its fixture.
    wait_for_file_release((engine/"IATraductora.exe", engine/"worker.log",
                           root/"Visual Novel IA.exe", root/"Game.exe",
                           root/"nw.dll", root/"node.dll"))
    print("IA_VNM_NW_WORKER_FILES_RELEASED")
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
