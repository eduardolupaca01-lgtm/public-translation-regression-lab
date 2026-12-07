# R54 Fix6 — consistent typed Japanese name validation

The installed Fix5 plugin SHA was matched against the user archive. Local SQLite inspection confirmed that otherwise structurally valid OPUS results altered romanized names. The legacy worker persisted these outputs before the JS name gate rejected them. Repeating the same request therefore replayed the defective SQLite key.

- Versioned, negotiated RPG-only typed-name envelope over the existing authenticated single/batch bridge. The envelope is decoded before neural inference; existing model files remain unchanged.
- Require the same protected names at N-best selection, worker output validation and SQLite lookup. New typed requests cannot hit the legacy untyped SQLite keys. Existing databases are not deleted or rewritten.
- Bounded alternative uses distinct numeric identities, exact occurrence checks and restoration to the original verified name; no fuzzy name replacement.
- Explicit first-person name/age/university-year grammar is handled only when the entire input matches, preserving both quantities and identity.
- Ordinary prose, controls, input fields, native event lists and unrelated engine adapters are not modified.
- New unit and synthetic native first-paint tests, plus real pinned OPUS fixtures. No user dialogue, game files, cache contents, credentials or proprietary assets are included in the public repository.
- Remaining semantic errors are possible. Passing a laboratory fixture does not certify the user's game or establish 100% coverage.