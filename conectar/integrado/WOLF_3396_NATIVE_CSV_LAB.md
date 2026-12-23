# WOLF 3.396: verification of native CSV input

Scope: official WOLF Editor and Game.exe 3.396.2024.913 on disposable Windows CI, official sample only. No user game files were uploaded, and this workflow is not included in Servidor.

## Evidence
- Official archive SHA-256: `DF7EB1AFCB3D0E08BCF58D66ED5D4662FEEFBD0A16A1C43F35EF3E2FB0BB22D7`
- Editor.exe SHA-256: `FA5DD004F38E156CEDC391BBABDEEAB8B026FDACD7B49E08D3D30225582CB3B5`
- [Editor-created input, first range](https://github.com/eduardolupaca01-lgtm/public-translation-regression-lab/actions/runs/51213589618): opcode 251, operands `[0,0,0,512,1]`.
- [Editor-created input, distinct range](https://github.com/eduardolupaca01-lgtm/public-translation-regression-lab/actions/runs/51213928487): operands `[2,3,0,512,4]`. Verified UDB numeric table, record start, maximum count.
- [Runtime single-line proof](https://github.com/eduardolupaca01-lgtm/public-translation-regression-lab/actions/runs/51214877394): output, input, output; exact comparison of 38 cells, one expected replacement.
- [Runtime multiline proof](https://github.com/eduardolupaca01-lgtm/public-translation-regression-lab/actions/runs/51215259161): same official runtime, 38 cells, one replacement, two physical CRLF sequences preserved, quotes and accents.
- [WOLF isolation and three neutral regression runs](https://github.com/eduardolupaca01-lgtm/public-translation-regression-lab/actions/runs/51214549891).

Official manual: https://silversecond.com/WolfRPGEditor/Help/04ev_db.html (CSV input/output).

## Limits
This proves the official standard runtime imports an existing numeric UDB CSV command created by its official editor. It does not prove GamePro compatibility, a game's execution of a newly added map event, correct startup map selection, presentation/font geometry, or a binding between an exported JSON and an unreadable/opaque native database. Do not mark a user's game runtime/presentation as verified or fabricate the loader. Existing private-resource CSV contracts require exact numeric input direction and range. The production multiline path remains gated; the in-memory preview does not authorize writes. Do not publish a binary as a completed game-specific fix on this evidence alone.
