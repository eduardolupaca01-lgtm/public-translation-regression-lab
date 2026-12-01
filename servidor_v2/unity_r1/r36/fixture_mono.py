"""Publisher-pinned metadata/data fixture, no native executable launch."""
import argparse,json
from pathlib import Path
import r36_approval as a
import quest_extension as q
import integrated as r
from release_probe import download,extract
from menu_table import archive_menu,MENU_SUFFIX
from r32_transaction import inventory
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);p.add_argument("--verify",action="store_true");v=p.parse_args()
    root=v.out/"player";receipt=v.out/"originals.json"
    if v.verify:
        if inventory(root)!=json.loads(receipt.read_text(encoding="utf8")):raise ValueError("R36_MONO_ORIGINALS")
        print("UNITY_R36_MONO_ORIGINALS_UNCHANGED");return
    v.out.mkdir();archive=download("x64",v.out/"release.zip");extract(archive,"x64",root)
    (root/MENU_SUFFIX).write_bytes(archive_menu(archive))
    for name,raw in q.archive_sources(archive).items():
        q.verify_source(raw,name);path=root/q.BASE/"Quests"/(name+".txt")
        path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists() and path.read_bytes()!=raw:raise ValueError("R36_MONO_SOURCE")
        path.write_bytes(raw)
    receipt.write_text(json.dumps(inventory(root)),encoding="utf8")
if __name__=="__main__":main()
