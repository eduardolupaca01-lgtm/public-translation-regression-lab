# FLASH RA05 experimental

RA05 preserves DefineText/DefineText2 type, character IDs, matrices, bounds and timeline placement records. It no longer converts these static symbols into editable fields. A build-time Latin/Spanish glyph subset is generated from hash-pinned Liberation Sans 2.1.5 (SIL OFL, renamed Servidor Sans; license included). The translated labels use a substitute typeface; unsupported styles or unfit text remain original.

Homogeneous static labels in AVM2 are included. Large SWF spans use a bounded temporary disk spool, and a compressed playback stream is generated without changing original game files. The 25-second optional preparation is retained. Untranslated static labels already loaded in the renderer cannot update in place; later sessions can benefit from memory. Counts are not visual certification.

New regression contracts check exact static symbol IDs/types, unchanged placement tags, Spanish glyph coverage and the large spool. The previous native multiline pixel proof, relative JSON proof, OPUS and restore gates remain. Numeric ActionScript error code is recorded without private logs. The explicit root-only compatibility mode remains a diagnostic, not live dynamic translation. Stage3D/BitmapData failures and commercial-game rendering still require validation. No other engine or OPUS model changed. No user game data is uploaded.

The timeline visual gate rejects desktop and startup pixels, scopes capture to each named Ruffle client window, uses the same distinctive glyph color for both labels, requires three stable samples per reference and verifies four alternating scene presentations for each AVM family. Negative controls reject solid fills and white UI pixels. Structural distinct-label checks remain mandatory.
