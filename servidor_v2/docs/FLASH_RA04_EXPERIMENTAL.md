# FLASH RA04 — multiline and relative resources

This experimental revision is scoped to Flash. No other engine source or model is changed. User reports distinguish actual missing resources, no visible translation, and a loaded but black movie.

* Multiline homogeneous AVM1 static labels now preserve line boundaries, style/color and inferred left/center/right alignment. Conservative line fitting is limited to the original bounds, leaving unsupported mixed styles, rotations, or unfit text unchanged. A replacement count is not a rendering claim. A real Ruffle pixel regression must demonstrate that a placed translated multiline field actually paints.
* A private explicit game base URL and strictly scoped resource aliases cover root-relative versus child-relative loading. Access is still restricted to the same authenticated loopback origin, safe game paths, allowed asset types and bounded files; no arbitrary filesystem access.
* Author-provided Spanish locale rows in an exact multilingual JSON structure may be served in a private copy, keeping identifiers, keys, non-English rows and original bytes unchanged. This is not OPUS-generated Spanish. Translated values are excluded from repeated OPUS submission. Native Ruffle relative JSON regression and hostile-path tests are required.
* Safe numeric player-error categories distinguish script, unsupported-feature and Stage3D errors. No raw logs, paths, dialogue, credentials or commercial games are uploaded. A loaded SWF with no observed translation is explicitly reported, not certified.
* Root-only compatibility mode remains an explicit diagnostic; it is not dynamic translation. Stage3D, bitmap-composited text, and games that require a different root/runtime still need native integration and game-specific visual verification. This revision does not claim all seven games are fixed.
* Same encrypted single executable delivery and unchanged five existing engines and OPUS. Retain originals, memory, saves and restore checks.
