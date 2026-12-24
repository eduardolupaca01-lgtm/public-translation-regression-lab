# WOLF V34 — legacy native read path (development)

V33 materialized text in private resources but a persisted value, a memory
match, or an open file handle does not establish native presentation. This
revision separates executable identification, read-only resource observation,
and the actual native reader/rendering contract. It does not activate a
binary patch or inject code into any game.

## Confirmed structural changes

- Parse x86/x64 PE and version-resource metadata; no game-specific offsets.
- Read-only memory scans rotate across committed regions and bind to the
  exact executable and process generation. Keep totals by observation method.
- An exact handle, a resident path, and an isolated basename are different
  strengths of evidence. Weak names never supersede a confirmed active path.
- A closed straight-line legacy common-event flow may expose a local literal
  only when its uses are proven to be direct dialogue/text-picture presentation.
  Unknown commands, branching, calls, file reads, comparisons, indirect
  operands, and unknown controls exclude the flow.
- Short verified CP932 labels may be sampled for residency; no claim of draw.
- A neutral late-binding planner can construct a reader/presentation pair
  and a bounded fallback/translation payload. It is not wired into production.

## Windows laboratory

The isolated CI job uses the official WOLF RPG Editor 2.2961 archive,
https://www.silversecond.com/WolfRPGEditor/Data/WolfRPGEditor_22961.zip.
The package is used only in a temporary test directory, not redistributed
with the product and not downloaded by end users. A neutral event is
appended only to a fully parsed sample map, with byte-exact reversal checks.
The test attempts native consumption of two unique marker files in the
same process. Run 154 (WOLF 2.2961 x86) confirmed a same-process file change using trigger 2. The next test checks a newly authored common event and its local string variable separately. A successful readback proves the file reader, **not** the
rendered message or an arbitrary game's compatibility. A failure is a
failed/unconfirmed lab, not a reason to activate the bridge.

Release gate: verify actual native presentation and layout on a supported
WOLF 2.x profile, including choices, text pictures and database-backed
notifications. No production late binding or success metric until proven.
Original game resources, other engines, and NEXUS are out of scope.

## Visual validation stage

Run 155 also confirmed the isolated common-event local string reader. The
next Windows experiment requires two OCR observations of each neutral phrase
inside the native process window before and after atomically replacing a file.
The picture tests cover a map-level string and a separate local common-event
string; the standard-dialogue experiment requires the next message to be
visible after advancing the neutral dialogue. OCR is an isolated QA oracle,
not a dependency, overlay, or translation mechanism of the installer. No
images leave the lab. The official archive is checked against the hash observed
in the earlier successful run. A blank graphics surface or missing native
message is a failed presentation gate, regardless of memory readback.

Run 157 established native source and target presentation in the same process
for both map and common-event text pictures; two independent frame observations
per phrase. Native dialogue displayed the source but the target was not
confirmed after Return. The following dialogue test therefore uses two
explicit sequential native read/show pairs and tests WOLF's neutral decision
keys with a foreground-window check. It separately reports whether the old
message persists and whether the target reaches process memory.

Run 158 passed all three actual native-window presentation trials: map
text picture, common-event local-variable text picture, and a normal
common-event message after native decision input (Z). Both phrases were
confirmed from the rendered window in the same process, not just memory.

## V34 pilot packaging scope

The Windows packaging job is gated on passing the visual lab for this pilot,
then runs the existing WOLF regressions and the authentic integrated build.
The runtime observer now includes structurally parsed legacy x86 map
resources even without a title-specific mixed-page contract, recognizes
strict CP932/UTF-8/UTF-16 paths, and distinguishes same-basename files when
a handle provides an exact private path. The writer prioritizes only these
already indexed candidates; loaded static databases remain deferred and
original assets remain untouched. Map and resource observations are not
counted as native replacements.

This test build contains the production observer/classification corrections;
the experimental late-binding reader is **not enabled** in arbitrary games.
The official 2.2961 x86 proof is not an end-to-end verification of 2.291,
custom choice renderers, dynamic database strings, or every menu/notification.
An installer or game-specific compatibility failure must remain explicit.

Run 159 caught a real sharing collision (WinError 5) while the engine was
re-reading the local marker. The pilot now uses the same bounded atomic
resource writer in the native lab and in the production WOLF flush routine.
A staged file is retried without changing its bytes or truncating the existing
resource. Exhausted sharing retries preserve the old complete file and remain
a diagnostic error. Other engines continue using their original writer.
