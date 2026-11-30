"""Windows-only R25 Fix1 runner. No rerun of approved API or Linux jobs."""
import argparse,json,os,sys,tempfile,time
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"r25"))
import native_gameplay as original
from windows_ocr import FileReader,scoped_reader,LANGUAGE

SAMPLES=(
    ("en","The original tutorial is ready.\nPress F6 to open your inventory.",
     ("original tutorial","F6","inventory")),
    ("es","El tutorial está listo.\nPulsa F6 para abrir el inventario.",
     ("tutorial","F6","inventario")),
)

def preflight(reader,report):
    # Synthetic fixture verifies the actual installed OCR program and both
    # models. It is not a claim of game rendering or translation.
    font_path=Path(os.environ.get("WINDIR",r"C:\Windows"))/"Fonts/arial.ttf"
    font=ImageFont.truetype(str(font_path),30) if font_path.is_file() else ImageFont.load_default(size=30)
    for index,(language,text,anchors) in enumerate(SAMPLES):
        image=Image.new("RGB",(780,160),(156,114,67))
        ImageDraw.Draw(image).multiline_text((24,18),text,font=font,fill=(243,239,44),spacing=12)
        started=time.monotonic()
        results=reader(image,LANGUAGE)
        checks=[original.g.text_evidence(value,text,SAMPLES[1-index][1],anchors,.90) for value in results]
        accepted=any(c["accepted"] for c in checks)
        report["preflight"].append({"language":language,"pass":accepted,
            "score":max((c["ordered_token_recall"] for c in checks),default=0),
            "seconds":round(time.monotonic()-started,3)})
        if not accepted:raise RuntimeError("actual-ocr-preflight:"+language)
    print("UNITY_R25_WINDOWS_OCR_PREFLIGHT_PASS "+json.dumps(report["preflight"]),flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--platform-mode",choices=("windows-profile","windows-x86"),required=True)
    parser.add_argument("--out",required=True,type=Path)
    args=parser.parse_args()
    if os.name!="nt":raise RuntimeError("windows-required")
    out=args.out
    ocr_out=out.with_name(out.stem+"-ocr.json")
    if out.exists() or ocr_out.exists():raise ValueError("existing-evidence")
    report={"schema":"unity-r25-windows-ocr-fix1-v1","platform_mode":args.platform_mode,
        "preflight":[],"gameplay_invoked":False,"pass":False}
    reader=None
    try:
        with tempfile.TemporaryDirectory(prefix="unity-r25-win-ocr-") as d:
            reader=FileReader(os.environ["R25_TESSERACT_EXE"],os.environ["R25_TESSDATA_DIR"],
                d,original.g.readings,os.environ)
            preflight(reader,report)
            # The existing CLI accepts the same two arguments. Its original
            # transaction, screenshots, choices, checks and restore are intact.
            with scoped_reader(original.g,reader):
                report["gameplay_invoked"]=True
                original.main()
            data=json.loads(out.read_text(encoding="utf-8"))
            if data.get("pass") is not True or data.get("platform_mode")!=args.platform_mode:
                raise RuntimeError("original-gameplay-gate-not-passed")
            if [s["label"] for s in data["sessions"]]!=["original","translated","restored"]:
                raise RuntimeError("incomplete-gameplay-sequence")
            report["pass"]=True
    except BaseException as error:
        report["failure"]=type(error).__name__+":"+str(error)[:180]
        raise
    finally:
        if reader is not None:report["ocr"]=reader.metrics()
        ocr_out.write_text(json.dumps(report,indent=2,ensure_ascii=True),encoding="utf-8")
        print("UNITY_R25_WINDOWS_OCR "+json.dumps(report,ensure_ascii=True),flush=True)

if __name__=="__main__":main()
