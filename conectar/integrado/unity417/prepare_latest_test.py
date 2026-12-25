from pathlib import Path
import hashlib,os,re
exe=Path(os.environ["CN_SERVER"])
pin=os.environ["CN_SERVER_SHA"]
assert re.fullmatch(r"[0-9a-f]{64}",pin)
with exe.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==pin
p=Path("cmd/servidor/conectar_test.go")
s=p.read_text("utf8")
old="371a7008581ca712b42a2f1ac669ac8d2af8534ec924ea507b10d2d295384cd8"
assert s.count(old)==1
p.write_text(s.replace(old,pin),encoding="utf8")
