"""Verify the real published-game input and all original hashes around QA actions."""
import argparse,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
for name in ("r8","r14","r16"):sys.path.insert(0,str(HERE.parent/name))
from player import digest
from release_probe import download,extract
from menu_table import archive_menu,MENU_SUFFIX
def inventory(root):
    return {p.relative_to(root).as_posix():digest(p) for p in root.rglob("*") if p.is_file() and "IA Traductora" not in p.relative_to(root).parts}
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--verify",action="store_true");a=p.parse_args()
    if a.verify:
        before=json.loads((a.out/"originals.json").read_text(encoding="utf8"))
        if before!=inventory(a.out/"player"):raise RuntimeError("UNITY_R18_ORIGINALS_CHANGED")
        print("UNITY_R18_REAL_ORIGINALS_UNCHANGED")
    else:
        a.out.mkdir()
        archive=download("x64",a.out/"release.zip")
        extract(archive,"x64",a.out/"player")
        (a.out/"player"/MENU_SUFFIX).write_bytes(archive_menu(archive))
        (a.out/"originals.json").write_text(json.dumps(inventory(a.out/"player")),encoding="utf8")
if __name__=="__main__":main()
