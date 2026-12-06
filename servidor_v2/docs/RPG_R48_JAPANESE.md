# RPG R48 — Japanese presentation and hybrid preflight

Base: approved Godot Fix4.8, commit 4cc287e96a2ae64027766a94dd5c34ab69de20b5. Work limited to the RPG plugin, RPG detection and their tests. The seven supplied archives are represented only by aggregate observations; no game bytes, narrative, saves, names other than the user-supplied example, or third-party scripts are committed.

Six MZ projects had the same R42 plugin SHA-256 (CRLF: 6f9c75e6f8655bbc7664f1170c70b95197ea9344fc59dcac28afa70df8b835f4; LF: a7e265fb88cb5b5894bfc79a68e38875eececbb6efd179b59da4fcdd2ac9b00a). Their locale is ja_JP. In total 2,093 JSONL records were present, 2,076 Japanese source. Main fonts cover the Spanish accent set, but five MZ projects have a reduced number font missing that set. This does not establish that every reported missing accent originates in that face. The new drawing/measurement fallback is local and reversible.

R48 removes intentionally mixed Japanese-page rendering, adds bounded generation-aware first-view waiting (2.5s connected / 0.6s offline), keeps low-concurrency Japanese prefetch active during large gameplay inventories when visible requests are idle, slices live map inventory, and handles safe standalone displayed string variables without modifying stored values. Names use explicit authored readings, kana or user-supplied mapping, with no guessing of unknown kanji readings or changes to actor identity. The previous complete-page validated cache remains in use. English behavior is intentionally retained.

The seventh game uses Phaser and DOM rendering, includes selected MV logic classes, and has www/data/mv/System.json rather than a normal MV plugin host. It is recognized separately but remains installation-blocked pending a dedicated adapter. Never install an MV plugin into that layout or claim full compatibility from detection alone.

The targeted synthetic regressions do not certify the original games or every custom plugin. Unsupported controls and slow model responses may still leave an entire original page visible until a safe repaint or later presentation. Full package delivery remains encrypted and gated by existing seven-engine regressions.

## Fix1 — release identity regression (run 47703550764)

The full Windows regression stopped in `testR20CteLargeInventoryAndPhysicalF10` because F10 correctly displayed R48 but the historical test still required R42. The overlay now explicitly requires the exact R48 plugin ID and rejects the retired R42 ID. The historical base, production plugin logic, safety checks and model pins are unchanged. The complete MV/MZ test suite also runs in both contract matrix jobs before the costly package build; the original full packaging gate remains mandatory. This fixes the observed assertion, not evidence of successful real-game rendering or a completed package.
