"""Run the exact LaMa ONNX model on CPU and optional DirectML; no game data."""
from __future__ import annotations
import argparse,json,time
from pathlib import Path
import numpy as np
from folder_video import HERE  # shared import paths
from device_backend import FolderLama,device_report,DML

def bench(mode):
    im=np.full((128,192,3),(70,100,140),dtype=np.uint8)
    mask=np.zeros(im.shape[:2],np.uint8);mask[40:88,72:120]=1
    im[mask>0]=255
    model=FolderLama(HERE/"models",mode)
    try:
        print("Calentando LaMa:",mode,flush=True)
        model.fill(im,mask)
        times=[]
        for _ in range(2):
            start=time.perf_counter();out=model.fill(im,mask);times.append(time.perf_counter()-start)
            if not np.array_equal(out[mask==0],im[mask==0]):raise ValueError("Cambio fuera de mascara")
        result={**model.report(),"mode":mode,"median_seconds":round(float(np.median(times)),4),"masked_mae":round(float(np.mean(np.abs(out[mask>0].astype(float)-np.array([70,100,140])))),4)}
        if result["masked_mae"]>=55:raise ValueError("Reconstruccion sintetica no supera control de calidad")
        return result
    finally:model._drop()

def main():
    p=argparse.ArgumentParser();p.add_argument("--device",choices=["cpu","gpu","hybrid"],default="hybrid");args=p.parse_args()
    runtime=device_report();print("ONNX:",runtime,flush=True)
    rows=[bench("cpu")]
    if args.device!="cpu" and DML in runtime["available_providers"]:rows.append(bench("hybrid"))
    verified=len(rows)==2 and rows[1]["lama_profile_nodes"].get(DML,0)>0 and not rows[1]["lama_fallback"] and rows[1]["lama_providers_used"]==[DML]
    out={"runtime":runtime,"benchmarks":rows,"directml_nodes_verified":bool(verified),"speedup_measured":round(rows[0]["median_seconds"]/max(.0001,rows[1]["median_seconds"]),3) if verified else None,"scope":"small_synthetic_LaMa_tile_not_full_video"}
    dest=HERE/"diagnostico-gpu.json";dest.write_text(json.dumps(out,indent=2),encoding="utf8")
    print(json.dumps(out,ensure_ascii=False,indent=2),flush=True);print("Informe:",dest,flush=True)
    return 0

if __name__=="__main__":raise SystemExit(main())
