(function (root) {
  "use strict";
  if (root.__IA_VISUAL_NOVEL_LIVE__) return;
  var state = root.__IA_VISUAL_NOVEL_LIVE__ = {
    schema: "ia-visual-novel-live-v1",
    active: false, hooked: false, dialogueCalls: 0, choiceCalls: 0,
    translated: 0, failed: 0, lastError: "", source: "auto",
    installedAt: Date.now()
  };
  var MAX_TEXT = 1800, MAX_BATCH = 6, BRIDGE_REL = "data/IATraductora/bridge.json";
  var fs, path, gameRoot;
  try {
    if (!root.nw || !root.require) throw new Error("NWJS_NOT_AVAILABLE");
    fs = root.require("fs"); path = root.require("path");
    gameRoot = root.process.cwd();
  } catch (_) { state.lastError = "NWJS_NOT_AVAILABLE"; return; }

  function readSession() {
    var file = path.resolve(gameRoot, BRIDGE_REL);
    var parent = path.resolve(gameRoot, "data/IATraductora");
    if (path.dirname(file) !== parent || !fs.existsSync(file)) return null;
    var stat = fs.lstatSync(file);
    if (!stat.isFile() || stat.isSymbolicLink() || stat.size < 16 || stat.size > 4096) return null;
    var s = JSON.parse(fs.readFileSync(file, "utf8"));
    if (s.schema !== "ia-traductora-bridge-v1" ||
        !Number.isInteger(s.port) || s.port < 1 || s.port > 65535 ||
        !/^[0-9a-f]{64}$/.test(s.token)) return null;
    return s;
  }

  // Protect VNM inline control sequences and interpolation tokens from OPUS.
  function protect(text) {
    var values = [];
    var patterns = [
      /\\[A-Za-z]+(?:\[[^\]]*\])?/g,
      /\$\{[^}]{1,160}\}/g,
      /\{\{[^}]{1,160}\}\}/g,
      /<\/?(?:color|size|b|i|u|ruby|rt)(?:\s+[^>]*)?>/gi,
      /\[[A-Z_]{2,32}(?::[^\]]{0,80})?\]/g
    ];
    var out = String(text);
    patterns.forEach(function (re) {
      out = out.replace(re, function (token) {
        var marker = "__VNM_KEEP_" + values.length + "__";
        values.push(token); return marker;
      });
    });
    return { text: out, values: values };
  }
  function restore(text, values) {
    var out = String(text);
    values.forEach(function (v, i) {
      out = out.split("__VNM_KEEP_" + i + "__").join(v);
    });
    return out;
  }
  function sourceFor(text) {
    if (state.source === "en" || state.source === "ja") return state.source;
    return /[\u3040-\u30ff\u3400-\u9fff]/.test(text) ? "ja" : "en";
  }
  function validText(value) {
    return typeof value === "string" && value.trim().length > 0 &&
      value.length <= MAX_TEXT && /[A-Za-z\u3040-\u30ff\u3400-\u9fff]/.test(value);
  }
  function translateBatch(values) {
    var clean = values.map(function (v) { return protect(v); });
    var session = readSession();
    if (!session) throw new Error("WORKER_SESSION_NOT_READY");
    var source = sourceFor(values.join(" "));
    var xhr = new root.XMLHttpRequest();
    xhr.open("POST", "http://127.0.0.1:" + session.port + "/translate_batch", false);
    xhr.setRequestHeader("Content-Type", "application/json; charset=utf-8");
    xhr.setRequestHeader("X-IA-Token", session.token);
    xhr.send(JSON.stringify({
      source: source, target: "es",
      texts: clean.map(function (x) { return x.text; })
    }));
    if (xhr.status !== 200) throw new Error("TRANSLATION_HTTP_" + xhr.status);
    var payload = JSON.parse(xhr.responseText);
    if (!payload || !Array.isArray(payload.results) || payload.results.length !== values.length)
      throw new Error("TRANSLATION_RESPONSE_INVALID");
    return payload.results.map(function (row, i) {
      var translated = row && row.translated;
      if (typeof translated !== "string" || !translated.trim() || translated.length > MAX_TEXT)
        throw new Error("TRANSLATION_ITEM_INVALID");
      return restore(translated, clean[i].values);
    });
  }
  function translateOne(value) { return translateBatch([value])[0]; }

  function patchMessage() {
    var proto = root.vn && root.vn.Component_MessageBehavior &&
      root.vn.Component_MessageBehavior.prototype;
    if (!proto || typeof proto.showMessage !== "function" || proto.showMessage.__iaVnm) return false;
    var original = proto.showMessage;
    function wrapped(sender, params) {
      state.dialogueCalls++;
      try {
        if (params && validText(root.lcsm ? root.lcsm(params.message) : params.message)) {
          var copy = {};
          Object.keys(params).forEach(function (k) { copy[k] = params[k]; });
          copy.message = translateOne(root.lcsm ? root.lcsm(params.message) : params.message);
          state.translated++;
          return original.call(this, sender, copy);
        }
      } catch (err) {
        state.failed++; state.lastError = String(err && err.message || "DIALOGUE_TRANSLATION_FAILED").slice(0, 80);
      }
      return original.call(this, sender, params);
    }
    wrapped.__iaVnm = true;
    proto.showMessage = wrapped;
    state.messageHooked = true;
    return true;
  }

  function patchChoices() {
    var proto = root.vn && root.vn.Component_GameSceneBehavior &&
      root.vn.Component_GameSceneBehavior.prototype;
    if (!proto || typeof proto.showChoices !== "function" || proto.showChoices.__iaVnm) return false;
    var original = proto.showChoices;
    function wrapped(callback) {
      var scene = root.SceneManager && root.SceneManager.scene;
      var choices = scene && scene.choices;
      state.choiceCalls++;
      try {
        if (Array.isArray(choices)) {
          var indexes = [], values = [];
          choices.forEach(function (choice, i) {
            var value = choice && choice.text;
            if (validText(value)) { indexes.push(i); values.push(value); }
          });
          for (var start = 0; start < values.length; start += MAX_BATCH) {
            var batch = values.slice(start, start + MAX_BATCH);
            var translated = translateBatch(batch);
            translated.forEach(function (value, offset) {
              // Mutate only the visible label. Keep the choice record, order,
              // action, enabled/default flags, geometry and callback untouched.
              choices[indexes[start + offset]].text = value;
              state.translated++;
            });
          }
        }
      } catch (err) {
        state.failed++; state.lastError = String(err && err.message || "CHOICE_TRANSLATION_FAILED").slice(0, 80);
      }
      return original.call(this, callback);
    }
    wrapped.__iaVnm = true;
    proto.showChoices = wrapped;
    state.choiceHooked = true;
    return true;
  }

  function install() {
    var a = patchMessage(), b = patchChoices();
    state.hooked = !!(state.messageHooked && state.choiceHooked);
    state.active = state.hooked;
    if (state.hooked && state.timer) {
      root.clearInterval(state.timer); state.timer = null;
    }
  }
  state.install = install;
  state.status = function () {
    return {
      engine: "Visual Novel Maker", runtime: "NW.js",
      active: state.active, hook: state.hooked,
      dialogueCalls: state.dialogueCalls, choiceCalls: state.choiceCalls,
      translated: state.translated, failed: state.failed, lastError: state.lastError
    };
  };
  state.timer = root.setInterval(install, 250);
  install();
})(window);
