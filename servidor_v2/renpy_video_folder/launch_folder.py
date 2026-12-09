"""Windows launcher: choose a directory without interpolating user paths in CMD."""
from __future__ import annotations
import codecs
import hashlib
import os
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

HERE=Path(__file__).resolve().parent

def choose_folder():
    try:
        import tkinter as tk
        from tkinter import filedialog
        root=tk.Tk()
        try:
            root.withdraw()
            root.attributes("-topmost",True)
            root.update()
            return filedialog.askdirectory(parent=root,title="R3 - Selecciona la carpeta de videos (gui)",mustexist=True)
        finally:
            root.destroy()
    except Exception as exc:
        print("Selector grafico no disponible:",exc,flush=True)
        return input("Escribe solo la ruta de la carpeta (Enter cancela): ").strip().strip('"')

def validate_folder(value):
    if not value:return None
    p=Path(value).expanduser().resolve()
    if not p.is_dir() or p.parent==p:
        raise ValueError("Selecciona una carpeta existente, no un archivo ni la raiz del disco")
    if p.name.casefold().endswith(("_r3_es","_r3_fix5_en_es","_r3_fix5_ja_es","_r3_fix53_en_es","_r3_fix53_ja_es","_r3_fix54_en_es","_r3_fix54_ja_es")):
        raise ValueError("Selecciona la carpeta original, no la carpeta de resultados")
    return p

def command(python,folder,option,lang="en",device="cpu"):
    if option=="5":return [str(python),"-u",str(HERE/"gpu_probe.py"),"--device",device]
    if option in ("6","7"):return [str(python),"-u",str(HERE/"recovery_export.py"),str(folder),"--lang",lang,"--device",device,"--preview-seconds","30" if option=="6" else "0"]
    if option=="9":return [str(python),"-u",str(HERE/"fresh_preview.py"),str(folder),"--lang",lang,"--device",device,"--seconds","30"]
    if option=="8":return [str(python),"-u",str(HERE/"wide_ocr.py"),str(folder),"--lang",lang,"--device",device,"--seconds","30"]
    extra={"1":["--limit","1"],"2":["--scan-only"],"3":[],"4":["--limit","1","--backend","neural"]}
    return [str(python),"-u",str(HERE/"folder_video.py"),str(folder),*extra[option],"--lang",lang,"--device",device]

def console_write(text):
    """A legacy console must never terminate the worker for Unicode output."""
    stream=sys.stdout
    try:
        stream.write(text)
    except UnicodeEncodeError:
        encoding=getattr(stream,"encoding",None) or "ascii"
        # Escape only glyphs the console cannot represent. The log remains UTF-8.
        stream.write(text.encode(encoding,"backslashreplace").decode(encoding))
    stream.flush()

def emit(log,text):
    log.write(text);log.flush()
    console_write(text)

def logline(log,message):
    emit(log,message+"\n")

def run_logged(argv,log):
    env=os.environ.copy()
    env.update(PYTHONUTF8="1",PYTHONIOENCODING="utf-8",PYTHONUNBUFFERED="1")
    with subprocess.Popen([str(v) for v in argv],cwd=HERE,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT) as proc:
        decoder=codecs.getincrementaldecoder("utf-8")("replace")
        try:
            while True:
                data=proc.stdout.read1(4096)
                if not data:break
                s=decoder.decode(data)
                emit(log,s)
            s=decoder.decode(b"",final=True)
            if s:
                emit(log,s)
            return proc.wait()
        except KeyboardInterrupt:
            logline(log,"Cancelacion solicitada. Se espera el cierre del proceso actual.")
            # The subprocess shares the console and receives Ctrl+C itself.
            # Never delete the worker's lock or terminate unrelated processes.
            return proc.wait()

def choose(prompt,choices):
    while True:
        v=input(prompt).strip()
        if v in choices:return choices[v]
        print("Seleccion invalida.",flush=True)

def main():
    if hasattr(sys.stdout,"reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    with (HERE/"R3-ultimo-inicio.log").open("w",encoding="utf8") as log:
        try:
            logline(log,"R3 VIDEO FOLDER - Selector grafico Fix 5.4 Tracked Video GPU Hybrid")
            folder=validate_folder(choose_folder())
            if folder is None:
                logline(log,"Seleccion cancelada.");return 0
            logline(log,"Carpeta: "+str(folder))
            if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
                raise RuntimeError("FFmpeg y FFprobe deben estar en PATH; abre una terminal nueva")
            print("\nIdioma original:\n1 - Ingles\n2 - Japones",flush=True)
            lang=choose("Idioma (1/2): ",{"1":"en","2":"ja"})
            print("\nDispositivo:\n1 - CPU (no ocupa GPU)\n2 - Hibrido AMD (OCR CPU, LaMa DirectML)\n3 - GPU AMD (OCR y LaMa DirectML si son compatibles)",flush=True)
            device=choose("Dispositivo (1/2/3): ",{"1":"cpu","2":"hybrid","3":"gpu"})
            if os.name!="nt" and device!="cpu":raise RuntimeError("DirectML requiere Windows")
            req=HERE/("requirements-folder.txt" if device=="cpu" else "requirements-directml.txt")
            script=HERE/"folder_video.py"
            if not req.is_file() or not script.is_file():
                raise RuntimeError("Faltan archivos. Descomprime el ZIP completo")
            venv=HERE/(".venv-cpu-fix5" if device=="cpu" else ".venv-dml-fix5");python=venv/"Scripts"/"python.exe" if os.name=="nt" else venv/"bin"/"python"
            if not python.is_file():
                logline(log,"Creando entorno Python 3.11...")
                code=run_logged([sys.executable,"-m","venv",venv],log)
                if code or not python.is_file():raise RuntimeError("No se pudo crear el entorno")
            marker=venv/"r3-folder-requirements.sha256"
            digest=hashlib.sha256(req.read_bytes()).hexdigest()
            if not marker.is_file() or marker.read_text("ascii").strip()!=digest:
                logline(log,"Instalando o comprobando dependencias...")
                code=run_logged([python,"-m","pip","install","-r",req],log)
                if code:raise RuntimeError("Instalacion de dependencias fallo. Codigo "+str(code))
                marker.write_text(digest,encoding="ascii")
            else:logline(log,"Dependencias ya instaladas.")
            print("\n1 - Traducir SOLO 1 video (automatico: LaMa si hace falta)\n2 - Escanear todos los videos\n3 - Traducir todos los videos y subcarpetas (automatico)\n4 - Traducir SOLO 1 video con LaMa de forma mas intensiva\n5 - Diagnostico de velocidad CPU/GPU (sin procesar videos)\n6 - Recuperar MUESTRA 30 s desde OCR y traducciones guardados\n7 - Recuperar VIDEO COMPLETO PARCIAL desde cache, por bloques\n8 - Diagnostico OCR/SRT (NO genera video)\n9 - PRUEBA NUEVA: seguimiento de texto y VIDEO de 30 s\n0 - Salir",flush=True)
            while True:
                option=input("Elige una opcion: ").strip()
                if option in ("0","1","2","3","4","5","6","7","8","9"):break
                print("Elige una opcion entre 0 y 9.",flush=True)
            if option=="0":return 0
            code=run_logged(command(python,folder,option,lang,device),log)
            logline(log,"Codigo de salida: "+str(code))
            if option=="5":logline(log,"Diagnostico: "+str(HERE/"diagnostico-gpu.json"))
            elif option=="9":logline(log,"Resultados de prueba nueva: "+str(folder.with_name(folder.name+"_R3_FIX54_"+lang.upper()+"_ES")))
            else:logline(log,"Resultados: "+str(folder.with_name(folder.name+"_R3_FIX5_"+lang.upper()+"_ES")))
            return code
        except KeyboardInterrupt:
            logline(log,"Cancelado por el usuario.");return 130
        except Exception:
            logline(log,traceback.format_exc());return 1

if __name__=="__main__":raise SystemExit(main())
