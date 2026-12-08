# RPG R54 Fix4 — Japanese identity and contextual page recovery

Scope: MV/MZ native presentation, including native MV-like adapter when it loads the same plugin; shared RPG OPUS worker for exact age/course numeric equivalence. The other engine-specific renderers are not changed.

- Typed 101/401 speaker headers accept verified parenthetical channel annotations (phone, radio, thought, etc.). The channel is a role annotation, not part of the person's name.
- Retain original authored readings and owner overrides; provisional common surname readings only in typed identities or an adjacent known katakana identity. Never change actor data or input fields.
- Revalidate old cached header translations against the actual authored name and suffix; leave the journal/SQLite intact.
- Multi-line Japanese pages wrapped in a matching outer quote are sent as one contextual prose request. Restore the original quote delimiters and line count only after full validation. Do not queue independent unfinished fragments for the same contextual page.
- A previously unchanged actor 1 may be romanized at paint time only when the original actor record and an authored speaker header agree. Runtime-renamed actors are excluded.
- Exact multi-number age/course equivalence is normalized only when both values match; existing number validation is preserved.
- New synthetic tests cover phone annotations, cache contamination, name boundaries, contextual requests, untouched event commands and native first draw.
- The historical Fix3 source hash is pinned. No game assets, complete dialogues, keys, saves or cache data are included in the public repository.

CI and actual game acceptance are separate. No claim of universal semantic correctness or zero latency.