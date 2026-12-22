from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import csv, numpy as np,sys
from PIL import Image
home=Path(__file__).resolve().parent
d=next((home.parents[1]/"Datasets/Satellite Dataset").glob("Expanded*ROI"))
out=home/"satellite"
out.mkdir(exist_ok=True)
obs=sorted(r["observation"] for r in csv.DictReader((home.parent/"01_audit/satellite_labels.csv").open()) if r["has_images"]=="True")
assert len(obs)==4276
def path(name,folder):
    site,date,sensor,_=name.split("_")
    return d/site/sensor/date[:4]/folder/(name+".png")
def area(o):
    with Image.open(path(o,"Processed Image")) as im:
        b=np.asarray(im.getchannel("B"))
    return o,(b==255).sum()*.0009
def read(o):
    with Image.open(path(o,"Colorful Image")) as im:
        return np.asarray(im.resize((size,size),Image.Resampling.BILINEAR))
with ThreadPoolExecutor(3) as pool:
    if sys.argv[1]=="area":
        with (out/"area.csv").open("w",newline="") as f:
            w=csv.writer(f)
            w.writerow(["observation","area"])
            for i,row in enumerate(pool.map(area,obs)):
                w.writerow(row)
                if i%500==0:print(i,flush=True)
    else:
        import torch,torchvision,hashlib
        torch.set_num_threads(2)
        p=Path.home()/".cache/torch/hub/checkpoints/resnet18-f37072fd.pth"
        digest=hashlib.sha256(p.read_bytes()).hexdigest()
        assert digest.startswith("f37072fd")
        model=torchvision.models.resnet18(weights=None)
        model.load_state_dict(torch.load(p,map_location="cpu",weights_only=True))
        model.fc=torch.nn.Identity()
        model=model.cuda().eval()
        with torch.inference_mode():
            for size in [224,448]:
                feats=[]
                for i in range(0,len(obs),32):
                    a=np.stack(list(pool.map(read,obs[i:i+32])))
                    x=torch.as_tensor(a,device="cuda").permute(0,3,1,2).float()/255
                    x=(x-x.new_tensor([.485,.456,.406])[None,:,None,None])/x.new_tensor([.229,.224,.225])[None,:,None,None]
                    feats.append(model(x).cpu().numpy())
                    if i%512==0:print(size,i,flush=True)
                np.savez(out/f"frozen{size}.npz",ids=obs,features=np.vstack(feats),sha=digest)
