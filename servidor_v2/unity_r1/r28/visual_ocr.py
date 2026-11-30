"""R28 QA-only bounded TSV reader. Reuse R25's process isolation.

Coordinates always refer to the original captured client frame. Nothing
here provides a translation or substitutes a failed OCR reading.
"""
import csv
import io
import os
import subprocess
import sys
import tempfile
import time
from collections import Counter,deque
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps
from evidence import locate_all

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r25_win"))
from windows_ocr import reader_paths,reader_environment

MAX_PIXELS=1_000_000
MAX_TSV=512*1024
LANGUAGE="eng+spa"
HEADER={"level","page_num","block_num","par_num","line_num","word_num",
        "left","top","width","height","conf","text"}

def frame_variants(img):
    if not 0<img.width*img.height<=MAX_PIXELS:
        raise ValueError("ocr-frame-bounds")
    grey=ImageOps.autocontrast(img.convert("L"))
    # Avoid doubling a textured 3D screen (four times the work).
    # Photometric transforms preserve the original client coordinates.
    bright=grey.point(lambda x:0 if x>=220 else 255)
    return [("grey-sparse",grey,11),("bright-ink",bright,11),
            ("grey-block",grey,6)]

def valid_tsv(text):
    if not text:
        return False
    reader=csv.DictReader(io.StringIO(text),delimiter="\t")
    if not reader.fieldnames or not HEADER.issubset(reader.fieldnames):
        return False
    return all(None not in row and all(row.get(k) is not None for k in HEADER)
               for row in reader)

def assess(tsv,expected,opposite,width,height):
    hits,wrong,ambiguous={},set(),set()
    for key,phrase in expected.items():
        matches=locate_all(tsv,phrase,width,height)
        if len(matches)==1:
            hits[key]=matches[0]
        elif len(matches)>1:
            ambiguous.add(key)
    for phrase in opposite:
        if locate_all(tsv,phrase,width,height):
            wrong.add(phrase)
    return hits,wrong,ambiguous

class VisualReader:
    def __init__(self,root,source_env,timeout=24):
        self.exe,self.data=reader_paths(source_env["R25_TESSERACT_EXE"],
                                         source_env["R25_TESSDATA_DIR"])
        self.root=Path(root).resolve(strict=True)
        if not self.root.is_dir() or not 1<=timeout<=45:
            raise ValueError("ocr-reader-config")
        self.env=reader_environment(source_env,self.exe,self.data)
        self.timeout=timeout
        self.counts=Counter()
        self.recent=deque(maxlen=24)

    def record(self,name,status,start):
        self.counts[status]+=1
        self.recent.append({"variant":name,"status":status,
                            "seconds":round(time.monotonic()-start,3)})

    def metrics(self):
        return {"transport":"file-tsv-no-pipes","language":LANGUAGE,
                "threads":1,"timeout":self.timeout,
                "counts":dict(self.counts),"recent":list(self.recent)}

    def read(self,img,psm,deadline,name):
        if not 0<img.width*img.height<=MAX_PIXELS or psm not in (6,11):
            raise ValueError("ocr-variant-bounds")
        remaining=deadline-time.monotonic()
        if remaining<1:
            return None
        with tempfile.TemporaryDirectory(prefix="ocr-",dir=self.root) as d:
            base=Path(d)
            source=base/"frame.png"
            output=base/"reading"
            img.save(source,format="PNG")
            args=[str(self.exe),str(source),str(output),"--tessdata-dir",str(self.data),
                  "-l",LANGUAGE,"--oem","1","--psm",str(psm),"tsv"]
            start=time.monotonic()
            try:
                with (base/"diagnostic.txt").open("xb") as stderr:
                    r=subprocess.run(args,env=self.env,stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,stderr=stderr,check=False,
                        timeout=min(self.timeout,max(.1,deadline-start)),
                        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            except subprocess.TimeoutExpired:
                self.record(name,"timeout",start)
                return None
            tsv=output.with_suffix(".tsv")
            if r.returncode:
                self.record(name,"process-error",start)
                return None
            if not tsv.is_file() or tsv.stat().st_size>MAX_TSV:
                self.record(name,"invalid-output",start)
                return None
            try:
                value=tsv.read_text(encoding="utf-8-sig")
                if not valid_tsv(value):
                    raise ValueError("invalid-tsv")
            except (UnicodeError,ValueError,csv.Error):
                self.record(name,"invalid-output",start)
                return None
            self.record(name,"completed",start)
            return value

def preflight(reader):
    # Synthetic transport check only. Never a native-game certification.
    img=Image.new("L",(800,240),255)
    font=ImageFont.truetype(str(Path(os.environ["SystemRoot"])/"Fonts"/"arial.ttf"),42)
    draw=ImageDraw.Draw(img)
    draw.text((40,32),"New Game",font=font,fill=0)
    draw.text((40,118),"Configuración",font=font,fill=0)
    expected={"english":"New Game","spanish":"Configuración"}
    deadline=time.monotonic()+60
    tsv=reader.read(img,6,deadline,"bilingual-preflight")
    hits,wrong,ambiguous=assess(tsv or "",expected,[],img.width,img.height)
    if tsv is None or set(hits)!=set(expected) or wrong or ambiguous:
        raise RuntimeError("ocr-bilingual-preflight-failed")
    return {"pass":True,"synthetic_only":True,"metrics":reader.metrics()}
