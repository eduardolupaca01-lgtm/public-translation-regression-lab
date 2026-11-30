"""Prepare two genuine OPUS startup labels, without running the publisher game."""
import argparse,json,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
for name in ("r8","r14"):sys.path.insert(0,str(HERE.parent/name))
from menu_table import archive_menu,translate
from release_probe import download
from unity_runtime import NeuralClient
def main():
    p=argparse.ArgumentParser();p.add_argument("--engine",required=True,type=Path);p.add_argument("--output",required=True,type=Path);a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="unity-r16-translation-") as d:
        archive=download("x64",Path(d)/"release.zip")
        client=NeuralClient(a.engine);plan=translate(archive_menu(archive),client.infer)
        with a.output.open("x",encoding="utf8") as f:json.dump(plan,f,ensure_ascii=True,indent=2)
        print("UNITY_R16_GENUINE_MENU_PLAN",json.dumps(plan,ensure_ascii=True),flush=True)
if __name__=="__main__":main()
