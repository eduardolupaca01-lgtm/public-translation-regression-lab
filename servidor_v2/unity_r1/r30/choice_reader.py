"""R30 short-word QA reader. Preserve R28 transport and isolation.
Only add the single-word/raw-line segmentation modes, without language
whitelists, expected-answer dictionaries or a changed confidence gate.
"""
import csv,subprocess,tempfile,time
from pathlib import Path
from visual_ocr import VisualReader,MAX_PIXELS,MAX_TSV,LANGUAGE,valid_tsv

class ChoiceReader(VisualReader):
    def read(self,img,psm,deadline,name):
        if psm in (6,7,11):
            return super().read(img,psm,deadline,name)
        if not 0<img.width*img.height<=MAX_PIXELS or psm not in (8,13):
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
