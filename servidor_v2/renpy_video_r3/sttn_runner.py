"""Adapter for researchmm/STTN's actual InpaintGenerator, not an OpenCV imitation.
Requires user-installed trusted official repository and matching PyTorch environment.
"""
import sys
from pathlib import Path
import cv2,numpy as np,torch
def main():
    repo,frames,holes,out=map(Path,sys.argv[1:5])
    sys.path.insert(0,str(repo.resolve()))
    from model.sttn import InpaintGenerator
    model=InpaintGenerator(init_weights=False)
    state=torch.load(str(repo/"checkpoints/sttn.pth"),map_location="cpu",weights_only=True)
    model.load_state_dict(state["netG"],strict=True)
    device=torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
    model=model.to(device).eval()
    sources=sorted(frames.glob("*.png"));masks=sorted(holes.glob("*.png"))
    assert len(sources)==len(masks) and 1<len(sources)<=14
    ims=[cv2.imread(str(p)) for p in sources]
    hh,ww=ims[0].shape[:2]
    m=[cv2.resize(cv2.imread(str(p),0),(432,240),interpolation=cv2.INTER_NEAREST)>0 for p in masks]
    im=np.stack([cv2.cvtColor(cv2.resize(p,(432,240)),cv2.COLOR_BGR2RGB) for p in ims])
    x=torch.from_numpy(np.ascontiguousarray(im.transpose(0,3,1,2))).float().to(device)/127.5-1
    z=torch.from_numpy(np.stack(m)[:,None].astype(np.float32)).to(device)
    with torch.inference_mode():
        feats=model.encoder(x*(1-z))
        result=torch.tanh(model.decoder(model.infer(feats,z)))
        result=((result.permute(0,2,3,1).cpu().numpy()+1)*127.5).clip(0,255).astype(np.uint8)
    assert result.shape==(len(sources),240,432,3)
    for i,r in enumerate(result):
        bgr=cv2.resize(cv2.cvtColor(r,cv2.COLOR_RGB2BGR),(ww,hh),interpolation=cv2.INTER_CUBIC)
        assert cv2.imwrite(str(out/f"{i:04d}.png"),bgr)
    print("STTN official InpaintGenerator inference",device,len(result),flush=True)
if __name__=="__main__":main()
