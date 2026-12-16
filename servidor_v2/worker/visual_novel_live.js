(function (root) {
  "use strict";
  if (root.__IA_VISUAL_NOVEL_LIVE__) return;
  var state = root.__IA_VISUAL_NOVEL_LIVE__ = {
    schema: "ia-visual-novel-live-v1",
    active: false, hooked: false, opusConnected: false, dialogueCalls: 0, choiceCalls: 0, choicePending: 0, choiceDuplicates: 0, dialoguePending: 0, dialogueDuplicates: 0, uiTextCalls: 0, uiTextPending: 0, uiTextTranslated: 0, uiTextDuplicates: 0, requestQueue: Promise.resolve(),
    translated: 0, failed: 0, lastError: "", source: "auto",
    installedAt: Date.now()
  };
  var MAX_TEXT = 1800, MAX_BATCH = 6, BRIDGE_REL = "data/IATraductora/bridge.json";
  var fs, path, contentRoot, nativeRequire, nativeHTTP = false;
  var pendingChoiceLists = typeof WeakSet === "function" ? new WeakSet() : null;
  var pendingMessages = typeof WeakSet === "function" ? new WeakSet() : null;
  var uiTextCache = Object.create(null), translatedValues = Object.create(null);
  var pendingUIText = Object.create(null), uiTextQueue = [], uiTextFlushScheduled = false;
  try {
    var proc = root.process || (typeof root.require === "function" ? root.require("process") : null);
    if (root.nw && typeof root.nw.require === "function") {
      nativeRequire = root.nw.require.bind(root.nw);
    } else if (proc && proc.versions && proc.versions.electron && typeof root.require === "function") {
      // Electron is supported only when its main process enables Node integration.
      nativeRequire = root.require;
    } else {
      throw new Error("NATIVE_RUNTIME_NOT_AVAILABLE");
    }
    fs = nativeRequire("fs");
    path = nativeRequire("path");
    proc = proc || nativeRequire("process");
    if (root.nw && typeof root.nw.require === "function") {
      contentRoot = proc.execPath ? path.dirname(proc.execPath) : proc.cwd();
    } else {
      if (!proc.resourcesPath || !proc.versions || !proc.versions.electron) {
        throw new Error("ELECTRON_RESOURCES_PATH_UNAVAILABLE");
      }
      contentRoot = path.resolve(proc.resourcesPath, "app");
    }
    nativeHTTP = true;
  } catch (_) { state.lastError = "NATIVE_RUNTIME_NOT_AVAILABLE"; return; }

  function readSession() {
    var file = path.resolve(contentRoot, BRIDGE_REL);
    var parent = path.resolve(contentRoot, "data/IATraductora");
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
      /\{[A-Za-z]{1,12}:[^{}]{1,512}\}/g,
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
    for (var i = 0; i < values.length; i++) {
      var marker = "__VNM_KEEP_" + i + "__";
      var count = out.split(marker).length - 1;
      if (count !== 1) return null;
      out = out.split(marker).join(values[i]);
    }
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
  function translateBatchAsync(values, timeoutMs) {
    return new Promise(function (resolve, reject) {
      if (!Array.isArray(values) || !values.length || values.length > MAX_BATCH)
        return reject(new Error("TRANSLATION_BATCH_INVALID"));
      var clean = values.map(function (v) { return protect(v); });
      var session;
      try { session = readSession(); } catch (_) { session = null; }
      if (!session) return reject(new Error("WORKER_SESSION_NOT_READY"));
      var source = sourceFor(values.join(" "));
      var xhr = null, request = null;
      var body = JSON.stringify({source:source, target:"es", texts:clean.map(function(x) { return x.text; })});
      var finished = false;
      var timeout = root.setTimeout(function () {
        if (finished) return;
        finished = true;
        try { if (request) request.destroy(); if (xhr) xhr.abort(); } catch (_) {}
        reject(new Error("TRANSLATION_TIMEOUT"));
      }, Math.max(500, Math.min(timeoutMs || 12000, 30000)));
      function fail(error) {
        if (finished) return;
        finished = true; root.clearTimeout(timeout); state.opusConnected = false;
        reject(error instanceof Error ? error : new Error("TRANSLATION_FAILED"));
      }
      function complete(status, reply) {
        if (finished) return;
        if (status !== 200) return fail(new Error("TRANSLATION_HTTP_" + status));
        try {
          var payload = JSON.parse(reply);
          if (!payload || !Array.isArray(payload.results) || payload.results.length !== values.length)
            throw new Error("TRANSLATION_RESPONSE_INVALID");
          var results = payload.results.map(function (row, i) {
            var translated = row && row.translated;
            if (typeof translated !== "string" || !translated.trim() || translated.length > MAX_TEXT) {
              var reason = row && typeof row.error === "string" ? row.error : "TRANSLATION_ITEM_INVALID";
              reason = String(reason).replace(/[^A-Za-z0-9_.:-]/g, "_").slice(0, 64) || "TRANSLATION_ITEM_INVALID";
              return {ok:false, translated:values[i], error:"TRANSLATION_ITEM_REJECTED:" + reason};
            }
            var restored = restore(translated, clean[i].values);
            if (restored === null)
              return {ok:false, translated:values[i], error:"TRANSLATION_CONTROL_TOKEN_INVALID"};
            return {ok:true, translated:restored, error:""};
          });
          finished = true; root.clearTimeout(timeout); state.opusConnected = true; resolve(results);
        } catch (error) { fail(error); }
      };
      // NW.js and Electron use their native Node HTTP client for the authenticated
      // loopback session; no browser CORS or security flags are relaxed.
      try {
        if (nativeHTTP) {
          request = nativeRequire("http").request({
            hostname:"127.0.0.1", port:session.port, method:"POST", path:"/translate_batch",
            agent:false, headers:{"Content-Type":"application/json; charset=utf-8",
              "Content-Length":nativeRequire("buffer").Buffer.byteLength(body), "X-IA-Token":session.token}
          }, function(response) {
            var data = "";
            response.setEncoding("utf8");
            response.on("error", function() { fail(new Error("TRANSLATION_NETWORK_ERROR")); });
            response.on("data", function(chunk) {
              if (data.length + chunk.length > 131072) {
                fail(new Error("TRANSLATION_RESPONSE_TOO_LARGE")); request.destroy(); return;
              }
              data += chunk;
            });
            response.on("end", function() { complete(response.statusCode, data); });
          });
          request.on("error", function() { fail(new Error("TRANSLATION_NETWORK_ERROR")); });
          request.end(body);
        } else {
          xhr = new root.XMLHttpRequest();
          xhr.open("POST", "http://127.0.0.1:" + session.port + "/translate_batch", true);
          xhr.setRequestHeader("Content-Type", "application/json; charset=utf-8");
          xhr.setRequestHeader("X-IA-Token", session.token);
          xhr.onload = function() { complete(xhr.status, xhr.responseText); };
          xhr.onerror = function() { fail(new Error("TRANSLATION_NETWORK_ERROR")); };
          xhr.send(body);
        }
      } catch (error) { fail(error); }
    });
  }
  function translateBatchAsyncChunked(values, timeoutMs) {
    var result = [];
    var chain = Promise.resolve();
    for (var start = 0; start < values.length; start += MAX_BATCH) {
      (function (batch) {
        chain = chain.then(function () {
          return translateBatchAsync(batch, timeoutMs).then(function (rows) {
            Array.prototype.push.apply(result, rows);
          });
        });
      })(values.slice(start, start + MAX_BATCH));
    }
    return chain.then(function () { return result; });
  }

  function rememberTranslated(source, translated) {
    if (typeof source === "string" && typeof translated === "string") {
      uiTextCache[source] = translated;
      translatedValues[translated] = true;
    }
  }
  function resolveUIText(value) {
    var result = value;
    try {
      if (typeof root.lcsm === "function") result = root.lcsm(value);
      else if (typeof root.lcs === "function") result = root.lcs(value);
    } catch (_) { return ""; }
    if (typeof result === "string") return result;
    if (result != null && typeof result.toString === "function") return result.toString();
    return "";
  }
  function fitUITextFont(behavior, object, text, font, originalSize) {
    var rect = object && object.dstRect;
    var width = Number(rect && rect.width), height = Number(rect && rect.height);
    if (!(width > 0) || !(height > 0) || !(originalSize > 0) ||
        !font || typeof font.measureText !== "function") return;
    var padding = behavior.padding || {};
    var maxWidth = Math.max(1, width - (Number(padding.left) || 0) - (Number(padding.right) || 0));
    var maxHeight = Math.max(1, height - (Number(padding.top) || 0) - (Number(padding.bottom) || 0));
    var renderer = object.textRenderer;
    var minimum = Math.max(8, Math.floor(originalSize * 0.55));
    function measure() {
      if (object.formatting && renderer && typeof renderer.measureFormattedText === "function")
        return renderer.measureFormattedText(text, object.wordWrap !== false);
      if (renderer && typeof renderer.measureText === "function")
        return renderer.measureText(text);
      var lines = String(text).split("\n"), measured = {width:0,height:0};
      lines.forEach(function(line) {
        var size = font.measureText(line);
        measured.width = Math.max(measured.width, Number(size && size.width) || 0);
        measured.height += Number(size && size.height) || Number(font.lineHeight) || originalSize;
      });
      return measured;
    }
    for (var attempt = 0; attempt < 12; attempt++) {
      var size;
      try { size = measure(); } catch (_) { return; }
      if (size && isFinite(Number(size.width)) && isFinite(Number(size.height)) &&
          Number(size.width) <= maxWidth + 1 && Number(size.height) <= maxHeight + 1) return;
      var current = Number(font.size);
      if (!(current > minimum)) return;
      var next = Math.max(minimum, Math.floor(current * 0.88));
      if (next >= current) next = current - 1;
      if (next < minimum) return;
      try { font.size = next; } catch (_) { return; }
      if (Number(font.size) >= current) return;
    }
  }
  function redrawTranslatedUIText(behavior, original, translated) {
    var object = behavior && behavior.object;
    var previousText = behavior.text;
    var previousObjectText = object && object.text;
    var font = object && (object.font || behavior.font);
    var previousFontSize = font && Number(font.size);
    try {
      behavior.text = translated;
      if (object) {
        object.text = translated;
        if (!object.font && behavior.font) object.font = behavior.font;
        // Keep the original dstRect. refreshSize would let sizeToFit enlarge
        // translated controls over neighbouring game UI.
        if (typeof behavior.refreshBitmap === "function") behavior.refreshBitmap();
        fitUITextFont(behavior, object, translated, font, previousFontSize);
        if (!object.srcRect && object.dstRect && typeof root.Rect === "function") {
          behavior.srcRect = new root.Rect(0, 0, object.dstRect.width, object.dstRect.height);
          object.srcRect = behavior.srcRect;
        }
      }
      return original.call(behavior);
    } finally {
      if (font && isFinite(previousFontSize) && previousFontSize > 0) {
        try { font.size = previousFontSize; } catch (_) {}
      }
      behavior.text = previousText;
      if (object) object.text = previousObjectText;
    }
  }
  function scheduleUITextFlush() {
    if (uiTextFlushScheduled) return;
    uiTextFlushScheduled = true;
    root.setTimeout(flushUIText, 0);
  }
  function flushUIText() {
    uiTextFlushScheduled = false;
    var keys = uiTextQueue.splice(0, MAX_BATCH);
    if (!keys.length) return;
    var request = state.requestQueue.then(function () {
      return translateBatchAsync(keys, 12000);
    });
    state.requestQueue = request.catch(function () {});
    request.then(function (translated) {
      keys.forEach(function (source, index) {
        var entries = pendingUIText[source] || [];
        delete pendingUIText[source];
        state.uiTextPending = Math.max(0, state.uiTextPending - entries.length);
        var item = translated[index];
        if (!item || !item.ok) {
          state.failed += entries.length;
          state.lastError = String(item && item.error || "TRANSLATION_ITEM_INVALID").slice(0, 80);
          return;
        }
        rememberTranslated(source, item.translated);
        entries.forEach(function (behavior) {
          if (!behavior || !behavior.object || resolveUIText(behavior.text) !== source) return;
          try {
            redrawTranslatedUIText(behavior, behavior.__iaVnmOriginalRedraw, item.translated);
            state.uiTextTranslated++;
            state.translated++;
          } catch (error) {
            state.failed++;
            state.lastError = String(error && error.message || "UI_TEXT_RENDER_FAILED").slice(0, 80);
          }
        });
      });
    }).catch(function (error) {
      keys.forEach(function (source) {
        var entries = pendingUIText[source] || [];
        delete pendingUIText[source];
        state.uiTextPending = Math.max(0, state.uiTextPending - entries.length);
        state.failed += entries.length;
      });
      state.lastError = String(error && error.message || "UI_TEXT_TRANSLATION_FAILED").slice(0, 80);
    }).then(function () {
      if (uiTextQueue.length) scheduleUITextFlush();
    });
  }
  function queueUIText(behavior, source, original) {
    if (pendingUIText[source]) {
      if (pendingUIText[source].indexOf(behavior) < 0) {
        pendingUIText[source].push(behavior);
        state.uiTextPending++;
        state.uiTextDuplicates++;
      }
    } else {
      pendingUIText[source] = [behavior];
      uiTextQueue.push(source);
      state.uiTextPending++;
    }
    behavior.__iaVnmOriginalRedraw = original;
    scheduleUITextFlush();
  }
  function patchUITextRenderer() {
    var proto = root.gs && root.gs.Component_TextBehavior && root.gs.Component_TextBehavior.prototype;
    if (!proto || typeof proto.redraw !== "function" || proto.redraw.__iaVnm) return false;
    var original = proto.redraw;
    function wrapped() {
      var source = resolveUIText(this && this.text);
      state.uiTextCalls++;
      if (!validText(source) || translatedValues[source]) return original.call(this);
      if (Object.prototype.hasOwnProperty.call(uiTextCache, source))
        return redrawTranslatedUIText(this, original, uiTextCache[source]);
      queueUIText(this, source, original);
      // Draw immediately, then replace the bitmap when OPUS completes.
      return original.call(this);
    }
    wrapped.__iaVnm = true;
    proto.redraw = wrapped;
    state.uiTextHooked = true;
    return true;
  }

  // Defer the original message insertion until OPUS returns. The command
  // interpreter has already registered its waiting callbacks before invoking
  // showMessage, so this keeps the game command pending without blocking NW.js.
  function patchMessage() {
    var proto = root.vn && root.vn.Component_MessageBehavior &&
      root.vn.Component_MessageBehavior.prototype;
    if (!proto || typeof proto.showMessage !== "function" || proto.showMessage.__iaVnm) return false;
    var original = proto.showMessage;
    function wrapped(sender, params) {
      state.dialogueCalls++;
      var self = this;
      var scene = root.SceneManager && root.SceneManager.scene;
      var text = params && (root.lcsm ? root.lcsm(params.message) : params.message);
      if (!params || !validText(text)) return original.call(self, sender, params);
      if (pendingMessages && pendingMessages.has(self)) {
        state.dialogueDuplicates++;
        return undefined;
      }
      if (pendingMessages) pendingMessages.add(self);
      state.dialoguePending++;
      var copy = {};
      Object.keys(params).forEach(function (k) { copy[k] = params[k]; });
      var request = state.requestQueue.then(function () {
        if (scene && root.SceneManager && root.SceneManager.scene !== scene)
          throw new Error("SCENE_CHANGED");
        return translateBatchAsync([text], 12000);
      });
      state.requestQueue = request.catch(function () {});
      request.then(function (translated) {
        state.dialoguePending = Math.max(0, state.dialoguePending - 1);
        if (pendingMessages) pendingMessages.delete(self);
        if (scene && root.SceneManager && root.SceneManager.scene !== scene) return;
        if (!translated[0] || !translated[0].ok)
          throw new Error(translated[0] && translated[0].error || "TRANSLATION_ITEM_INVALID");
        copy.message = translated[0].translated;
        rememberTranslated(text, translated[0].translated);
        state.translated++;
        original.call(self, sender, copy);
      }).catch(function (err) {
        state.dialoguePending = Math.max(0, state.dialoguePending - 1);
        if (pendingMessages) pendingMessages.delete(self);
        state.failed++;
        state.lastError = String(err && err.message || "DIALOGUE_TRANSLATION_FAILED").slice(0, 80);
        if (!scene || !root.SceneManager || root.SceneManager.scene === scene)
          original.call(self, sender, params);
      });
      return undefined;
    }
    wrapped.__iaVnm = true;
    proto.showMessage = wrapped;
    state.messageHooked = true;
    state.dialogueTranslationReady = true;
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
      if (!Array.isArray(choices)) return original.call(this, callback);
      var indexes = [], values = [];
      choices.forEach(function (choice, i) {
        var value = choice && choice.text;
        if (validText(value)) { indexes.push(i); values.push(value); }
      });
      if (!values.length) return original.call(this, callback);
      var sceneIdentity = scene;
      var choiceIdentity = choices;
      var snapshot = values.slice();
      if (pendingChoiceLists && pendingChoiceLists.has(choiceIdentity)) {
        state.choiceDuplicates++;
        return undefined;
      }
      if (pendingChoiceLists) pendingChoiceLists.add(choiceIdentity);
      state.choicePending++;
      // Serialize translation requests to preserve scene order and bound
      // simultaneous work. VNM has already set interpreter.isWaiting.
      var request = state.requestQueue.then(function () {
        if (root.SceneManager && root.SceneManager.scene !== sceneIdentity)
          throw new Error("SCENE_CHANGED");
        return translateBatchAsyncChunked(snapshot, 12000);
      });
      state.requestQueue = request.catch(function () {});
      request.then(function (translated) {
        var currentScene = root.SceneManager && root.SceneManager.scene;
        if (currentScene !== sceneIdentity || currentScene.choices !== choiceIdentity) {
          state.choicePending = Math.max(0, state.choicePending - 1);
          if (pendingChoiceLists) pendingChoiceLists.delete(choiceIdentity);
          return;
        }
        translated.forEach(function (item, offset) {
          var choice = choices[indexes[offset]];
          if (!item || !item.ok) {
            state.failed++;
            state.lastError = String(item && item.error || "TRANSLATION_ITEM_INVALID").slice(0, 80);
            return;
          }
          // A script may have changed the pending list while OPUS worked.
          if (choice && choice.text === snapshot[offset]) {
            choice.text = item.translated;
            rememberTranslated(snapshot[offset], item.translated);
            state.translated++;
          }
        });
        state.choicePending = Math.max(0, state.choicePending - 1);
        if (pendingChoiceLists) pendingChoiceLists.delete(choiceIdentity);
        original.call(this, callback);
      }.bind(this)).catch(function (err) {
        state.choicePending = Math.max(0, state.choicePending - 1);
        if (pendingChoiceLists) pendingChoiceLists.delete(choiceIdentity);
        state.failed++;
        state.lastError = String(err && err.message || "CHOICE_TRANSLATION_FAILED").slice(0, 80);
        // Fail open: show original choices and keep their exact actions.
        if (root.SceneManager && root.SceneManager.scene === sceneIdentity &&
            root.SceneManager.scene.choices === choiceIdentity) {
          original.call(this, callback);
        }
      }.bind(this));
      return undefined;
    }
    wrapped.__iaVnm = true;
    proto.showChoices = wrapped;
    state.choiceHooked = true;
    return true;
  }

  function install() {
    var a = patchMessage(), b = patchChoices(), c = patchUITextRenderer();
    state.hooked = !!(state.messageHooked && state.choiceHooked && state.uiTextHooked);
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
      dialogueCalls: state.dialogueCalls, dialoguePending: state.dialoguePending, dialogueDuplicates: state.dialogueDuplicates, choiceCalls: state.choiceCalls, choicePending: state.choicePending, choiceDuplicates: state.choiceDuplicates, dialogueTranslationReady: !!state.dialogueTranslationReady, uiTextHooked: !!state.uiTextHooked,
      uiTextCalls: state.uiTextCalls, uiTextPending: state.uiTextPending, uiTextTranslated: state.uiTextTranslated, uiTextDuplicates: state.uiTextDuplicates,
      translated: state.translated, failed: state.failed, lastError: state.lastError
    };
  };

  // In-game diagnostics, independent from SIGLUS and the launcher window.
  // F10 hides/shows this Visual Novel-only panel; it never intercepts game input.
  function installDiagnosticOverlay() {
    var doc = root.document;
    if (!doc || !doc.body || doc.getElementById("ia-vnm-live-diagnostic")) return false;

    // Compact top-right indicator is the default state; F10 reveals the details.
    var badge = doc.createElement("div");
    badge.id = "ia-vnm-live-badge";
    badge.textContent = "IA Traductora | F10";
    badge.style.cssText = [
      "position:fixed", "right:10px", "top:10px", "z-index:2147483647",
      "padding:5px 12px", "min-width:170px", "text-align:center",
      "background:rgba(8,16,30,.90)", "color:#f2f6fc",
      "border:1px solid rgba(130,165,210,.65)", "border-radius:3px",
      "box-shadow:0 2px 12px rgba(0,0,0,.40)",
      "font:600 13px/1.35 Segoe UI,Arial,sans-serif",
      "white-space:nowrap", "pointer-events:none", "user-select:none"
    ].join(";");
    doc.body.appendChild(badge);

    var panel = doc.createElement("div");
    panel.id = "ia-vnm-live-diagnostic";
    panel.setAttribute("aria-live", "polite");
    panel.style.cssText = [
      "position:fixed", "right:10px", "top:10px", "z-index:2147483647",
      "max-width:390px", "min-width:290px", "padding:8px 11px",
      "background:rgba(8,16,30,.90)", "color:#f2f6fc",
      "border:1px solid rgba(130,165,210,.65)", "border-radius:3px",
      "box-shadow:0 2px 12px rgba(0,0,0,.45)",
      "font:600 13px/1.42 Segoe UI,Arial,sans-serif",
      "white-space:pre-line", "pointer-events:none", "user-select:none",
      "display:none"
    ].join(";");
    panel.textContent = "IA Traductora | VISUAL NOVEL LIVE\nIniciando diagnóstico...";
    doc.body.appendChild(panel);

    function refresh() {
      var session = null;
      try { session = readSession(); } catch (_) {}
      var pending = state.dialoguePending + state.choicePending;
      var lines = [
        "IA Traductora | VISUAL NOVEL LIVE",
        "Hook: " + (state.hooked ? "Activo" : "Preparando"),
        "OPUS: " + (state.opusConnected ? "Conectado" : (session ? "Sesión lista" : "Esperando conexión")),
        "Capturados: " + (state.dialogueCalls + state.choiceCalls),
        "Mostrados: " + state.translated,
        "Diálogos: " + state.dialogueCalls + " llamados / " + state.dialoguePending + " pendientes",
        "Opciones: " + state.choiceCalls + " llamadas / " + state.choicePending + " pendientes",
        "Textos UI: " + state.uiTextTranslated + " traducidos / " + state.uiTextPending + " pendientes",
        "Pendientes: " + (pending + state.uiTextPending),
        "Errores: " + state.failed
      ];
      if (state.lastError) lines.push("Último error: " + state.lastError);
      panel.textContent = lines.join("\n");
    }

    state.overlayVisible = false;
    state.overlay = panel;
    state.overlayBadge = badge;
    panel.style.display = "none";
    badge.style.display = "block";
    refresh();
    state.overlayTimer = root.setInterval(refresh, 500);
    if (typeof root.addEventListener === "function") {
      root.addEventListener("keydown", function (event) {
        if (event && (event.key === "F10" || event.keyCode === 121) && !event.repeat) {
          state.overlayVisible = !state.overlayVisible;
          panel.style.display = state.overlayVisible ? "block" : "none";
          badge.style.display = state.overlayVisible ? "none" : "block";
          if (event.preventDefault) event.preventDefault();
        }
      });
    }
    state.refreshOverlay = refresh;
    return true;
  }
  function startDiagnosticOverlay() {
    if (installDiagnosticOverlay()) return;
    if (root.document && typeof root.document.addEventListener === "function") {
      root.document.addEventListener("DOMContentLoaded", installDiagnosticOverlay, { once: true });
    }
  }
  startDiagnosticOverlay();

  state.timer = root.setInterval(install, 250);
  install();
})(window);
