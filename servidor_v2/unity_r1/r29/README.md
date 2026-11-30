# Unity R29 — dual-profile Servidor integration (QA)

R28 Fix7: commit 75cd57506625bfb7bb73ead8198c2597028b1de8, run 46530166287,
native job 142241926988. Three successful native sessions, real New Game
confirmation, pause/resume/reopen in English and Spanish, 85 original files
restored, two native save files preserved. R26 run 46484296922 previously
proved the 42-unit Daggerfall Unity Mono worker/GUI/native bridge.

R29 keeps the R22 Mono installer and adds the exact measured Chop Chop
0.8-alpha Unity 2020.3.12f1 IL2CPP x64 public build. The same staged
Win32 Unity tab and embedded worker automatically detect the profile.
The universal install button remains disabled. Unknown, protected, foreign
or changed profiles hold; no wider Unity version support is asserted.

The authorized preview preserves the four-engine data payload byte-for-byte.
A build-time approval uses the R27 and successful R28 receipts and a fresh
SHA-pinned publisher archive to bind all 85 original file hashes, the eight
OPUS label rows and the three exact R28 output resource hashes. Only this
small hash/plan JSON is embedded; no game asset is redistributed. The
product never downloads a game or model, runs OCR, creates a save, or
executes a game. First IL2CPP install uses the existing authorized OPUS
model and local SQLite queue to reproduce all eight approved rows; any
difference holds. The isolated parser reconstructs two StringTables and
three TMP components from the local verified game resources and matches
the exact R28 bundle/catalog hashes.

The journal publishes all six verified before/after payloads and its
receipt before touching game resources. The same game-local operation
lock and closed-game checks apply. An interrupted mixed state can resume
or restore without a new model load. Unknown bytes or links hold. Temporary
replacement files stay inside the sidecar, outside the original inventory.
Reinstalls use verified local backups and outputs; no save path is accessed.
Multi-file changes are recoverable, not globally atomic; the cooperative
closed-game guard is not a security boundary against concurrent external
launches or administrator modifications.

CI builds the full staged preview with the prior authorized payload,
exercises both actual GUI profiles, and reopens the embedded worker
twice with the game EXE instead of a model source to prove cache reuse.
No third-party game is launched in that job. R29 exact output hashes link
to the earlier native R28 rendering, not a new native rendering claim.
No complete EXE or game payload is published. R29 is an integration preview,
not a general installer. R30 dynamic first appearance/typography, R31
multiversion, and R32 final five-engine regressions and packaging remain.
