"""Publisher-pinned disposable R22 fixture, no game execution in model job."""
import argparse,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r18"))
from real_fixture import inventory
# Import by exact sibling name without replacing the R18 inventory contract.
import integrated as r
from release_probe import download,extract
from menu_table import archive_menu,MENU_SUFFIX

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",required=True,type=Path);p.add_argument("--verify",action="store_true");a=p.parse_args()
    root=a.out/"player"
    if a.verify:
        if json.loads((a.out/"originals.json").read_text(encoding="utf8"))!=inventory(root):raise RuntimeError("UNITY_R22_ORIGINALS_CHANGED")
        print("UNITY_R22_REAL_ORIGINALS_UNCHANGED")
        return
    a.out.mkdir()
    archive=download("x64",a.out/"release.zip");extract(archive,"x64",root)
    (root/MENU_SUFFIX).write_bytes(archive_menu(archive))
    raw=r.quest.archive_quest(archive);r.verify_source(raw)
    path=root/r.quest.SUFFIX;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
    (a.out/"originals.json").write_text(json.dumps(inventory(root)),encoding="utf8")
    print("UNITY_R22_PINNED_TUTORIAL_INPUT",r.quest.sha(raw))

if __name__=="__main__":main()
