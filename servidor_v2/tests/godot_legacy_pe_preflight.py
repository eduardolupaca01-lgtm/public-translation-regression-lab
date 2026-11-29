"""Read-only QA download of the two exact original Windows PE32 templates."""
import argparse
from pathlib import Path
from godot_legacy_windows_probe import download_templates, sha

PINS={
    "1.1":"e0c3ce251183bd3606cdfece5431e04f34e828cc53fc81490f25fa6a02837ee6",
    "2.0":"e695b6d8969747a8b7cfb460eb9bf43550705dacfc2a707ef1b3fe75a0809736",
}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    for version,expected in PINS.items():
        work=args.out/version
        work.mkdir()
        template,_=download_templates(version,work,architecture="x86")
        if sha(template)!=expected:
            raise RuntimeError("Previously observed official executable pin differs: "+version)
        print("GODOT_R112_OFFICIAL_PE32_TEMPLATE_PIN",version,expected,flush=True)

if __name__=="__main__":
    main()
