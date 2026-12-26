# Godot Fix5.3 · Dialogic native repair (test build)
Only the Godot installer/bridge changes. The exact verified Fix5.2 server is used as a base; existing archive payload, workers, Unity catalogs and other engine launchers remain byte-identical. The published build is protected using the existing secret. No private game resources are included.

- Detect Dialogic's native Text module by exact script path and native RichTextLabel.
- Accept bounded, known presentation effects that close implicitly at the end of a message. Verify Godot's actual parsed text first.
- Resolve live dialogue spans urgently, re-render only an unchanged fully revealed surface; leave the game's raw text and script properties intact. Restore on locale changes, never increment gameplay progression or reveal early.
- Recognize v6 automatic preparation and refresh its authenticated snapshot only while the visible queue is empty for Dialogic. Enrich an existing target-bound plan with verified timeline candidates; maintain prior memory and originals.
- F10 retains purple presentation and exposes Dialogic captures, verified native applications and format omissions.
- Local native probe uses a neutral stub script at res://addons/dialogic/Modules/Text/node_dialog_text.gd (extends RichTextLabel); real game execution and full coverage remain to be tested. Unknown controls and unsupported formatting remain protected.
