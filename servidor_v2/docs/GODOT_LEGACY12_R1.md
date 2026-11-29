# Godot 1.x / 2.x independent native pilot

Base bff2c62: R5 integration passed all 18 jobs and R6 genuine classic OPUS QA runs separately. This new branch is deliberately not installed or released. The official 1.0, 1.1, 2.0 and 2.1.6 server builds provide the initial four missing family representatives. Exact official release assets, sizes and available upstream SHA256 are verified.

The old engine API uses engine.cfg/engine.cfb, format-0 PCK, Globals, OS.get_process_ID, Dictionary.parse_json/to_json, InputEvent value structs, Control.set_pos and set_ignore_mouse. 1.0 lacks modern File SHA256 and early versions lack HTTPRequest POST, so this pilot uses a per-session local file mailbox with token/sequence/source validation. A trusted external harness starts the original engine and the actual GodotService with controlled inference. No executable launched by the game script; production launcher integrity and lifecycle require further implementation. No external server or model transfer.

Important: official old Label::set_text calls XL_MESSAGE and stores the translated string, unlike Godot 3/4. Arbitrary scripts may read that value for gameplay. The native candidate therefore refreshes only explicit presentation-only, un-scripted Label nodes and excludes inputs, buttons, unmarked nodes, typewriter controls and placeholders. Existing native catalogues are not replaced. The fixture proves native Label count against a native reference, dynamic text, original button signal and preserved text, vertical F10, three exact translations, warm/relocated SQLite and missing-mailbox fail-open. This is an intentionally limited pilot, not general old-game compatibility. Next: safe unmarked presentation policy, native export/activation, authenticated production launcher, real OPUS and integration regression gates. Keep all release builds blocked until acceptance.

Official API sources:
https://github.com/godotengine/godot/blob/1.0-stable/core/globals.cpp
https://github.com/godotengine/godot/blob/1.0-stable/scene/gui/label.cpp
https://github.com/godotengine/godot/blob/2.1-stable/scene/gui/label.cpp
https://github.com/godotengine/godot/blob/1.0-stable/core/bind/core_bind.cpp
https://github.com/godotengine/godot/blob/1.0-stable/core/variant_call.cpp
https://github.com/godotengine/godot/blob/1.0-stable/core/os/main_loop.cpp
https://github.com/godotengine/godot/blob/2.1-stable/core/os/main_loop.cpp

## Legacy pilot correction
Run 46204255417 reached native translation, original control assertions and dynamic layout on 2.1.6 but failed closing F10. The 1.0/1.1/2.0 original server runtimes exited with signal 11 before any fixture marker. This does not prove a translator failure or the cause of the startup crash. Use original official graphical X11 builds (pinned upstream SHA256 where available, exact release asset sizes and runtime identity checks), an isolated Xvfb display and software GL. Add early startup markers and line-buffered logs. Drive both F10 events as actual X11 press/release events; official old SceneTree::input_event resets input_handled, while direct Viewport::input does not. Require both native F10 states, vertical layout, exact memory, relocation, protected surfaces and fail-open; no direct bridge-method shortcut. Source: https://github.com/godotengine/godot/blob/2.1-stable/scene/main/scene_main_loop.cpp and https://github.com/godotengine/godot/blob/2.1-stable/scene/main/viewport.cpp . This is still an isolated QA prototype, not installer support.

### Legacy R1 parser compatibility correction
Run 46204490921 exposed the previously silent startup failure: the official X11 Godot 1.0 and 2.0 engines reached the original controls, then rejected the modern inline conditional expression in bridge.gd:171. Replace both inline conditional expressions by explicit if/else blocks valid in early GDScript; leave all native and memory assertions intact. The 1.1 and 2.1.6 X11 asset verification failed before fixture execution; print the full help probe and shared-library diagnostic and try the original documented alternate help flag, still requiring a matching stable runtime identity. The cause of these two identity failures is not yet confirmed. No release or installation enabled.
