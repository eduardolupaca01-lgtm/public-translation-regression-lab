"""Package pinned upstream UE4SS, separate GPL decoder and their licenses."""
from pathlib import Path
import sys,zipfile,re,hashlib,json
import pefile
HERE=Path(__file__).resolve().parent
archive=Path(sys.argv[1]);out=Path(sys.argv[2]);out.mkdir(exist_ok=True,parents=True)
with zipfile.ZipFile(archive) as src:
    names=src.namelist();result={}
    for base in ("UE4SS.dll","dwmapi.dll","UE4SS-settings.ini"):
        matches=[n for n in names if n.rsplit("/",1)[-1].lower()==base.lower()]
        if len(matches)!=1:raise ValueError("UE4SS_RELEASE_FILE:"+base+str(matches))
        data=src.read(matches[0])
        if base.endswith(".dll"):
            pe=pefile.PE(data=data,fast_load=True);assert pe.FILE_HEADER.Machine==0x8664
            expected={"UE4SS.dll":"8ac18fbffc1ef96b0662d4a2d537b3f224c26d65caaba7989a9404c566102b26","dwmapi.dll":"ce596412befa68c30b7f88f65beb77d9bdad55e9b96a276a5a9cf690c63f24bb"}
            if hashlib.sha256(data).hexdigest()!=expected[base]:raise ValueError("UE4SS_RELEASE_HASH:"+base)
        else:
            text=data.decode("utf-8-sig")
            for k,v in {"ConsoleEnabled":"0","GuiConsoleEnabled":"0","GuiConsoleVisible":"0","UseCache":"0","EnableHotReloadSystem":"0","bUseUObjectArrayCache":"false"}.items():
                text=re.sub(r"(?im)^(\s*"+re.escape(k)+r"\s*=\s*)[^\r\n;]+",lambda m:m[1]+v,text)
            data=text.encode()
        result[base]=data
    result["LICENSE"]=(HERE/"thirdparty/ue4ss/LICENSE").read_bytes()
with zipfile.ZipFile(out/"ue4ss_payload.zip","w",zipfile.ZIP_DEFLATED) as z:
    for n,data in result.items():z.writestr(n,data)
with zipfile.ZipFile(out/"ooz-source.zip","w",zipfile.ZIP_DEFLATED) as z:
    for p in sorted((HERE/"thirdparty/ooz").iterdir()):
        if p.is_file():z.write(p,p.name)
    z.writestr("BUILD.txt","g++ -O2 -msse4.1 -static -static-libgcc -static-libstdc++ -o decoder.exe decoder_main.cpp kraken.cpp lzna.cpp bitknit.cpp\n")
print("UE4SS_3_0_1_DEPENDENCIES",json.dumps({k:hashlib.sha256(v).hexdigest() for k,v in result.items()}),flush=True)
