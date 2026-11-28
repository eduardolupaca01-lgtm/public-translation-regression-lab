# Godot classic adapter — independent experimental branch

Base: R4 modern matrix correction f498777. This branch is deliberately separate, and the new classic bridge is not embedded in the installer or enabled for user games yet. It must pass its native matrix, then real Windows export, installation/restoration and OPUS gates before integration. No prior translator implementation copied.

## Godot 3.0–3.6
Official 3.x code differs from Godot 4: File rather than FileAccess; Thread.start(object, method, userdata); OS.execute(blocking=false), PoolStringArray, HTTPRequest.request TLS boolean parameter, InputEventKey.scancode, Control margins, SceneTree.set_input_as_handled, and Object.set_message_translation. Use original TranslationServer native catalogue, exact source keys and existing production local IPC/SQLite worker protocol. No direct rewriting of native text or external network. A local fixture checks a preexisting translation, protected placeholders/input, native Label layout, button activation, F10, cold/reopen/moved memory and missing worker fail-open behavior. Classic RichTextLabel markup and typewriter text are not claimed. Representative official Linux server builds for all seven stable 3.x families provide native source evidence, not Windows commercial-game compatibility. Older releases without upstream checksum manifests are identified by official URL, exact asset size and actual engine version; recorded digest is not independent authentication.

## Godot 1.x/2.x
Official 1.1/2.1 use engine.cfg/engine.cfb and PCK format 0 rather than project.godot/project.binary. Their OS bindings expose execute and executable path, but not get_process_id (unlike 3.0); 1.1 also lacks the SHA256 File binding used by 3.x. Do not graft the modern worker lifecycle or autoload assumptions onto them. A separate owned launcher/parent-process lifecycle and exact legacy engine acceptance are required. Keep read-only PCK header detection; never claim installation compatibility until tested. No resource decryption or unsafe patching is required or implemented.

References:
- https://github.com/godotengine/godot/blob/3.0-stable/core/bind/core_bind.cpp
- https://github.com/godotengine/godot/blob/3.0-stable/scene/main/http_request.cpp
- https://github.com/godotengine/godot/blob/3.0-stable/scene/gui/label.cpp
- https://github.com/godotengine/godot/blob/3.6-stable/core/project_settings.cpp
- https://github.com/godotengine/godot/blob/2.1-stable/core/globals.cpp
- https://github.com/godotengine/godot/blob/1.1-stable/core/bind/core_bind.cpp
