"""Compare matched frozen and tuned last-block ResNet18 heads. No network requests."""
import numpy as np,torch,torchvision,hashlib,csv,copy
from torch import nn
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
home=Path(__file__).resolve().parent
d=next((home.parents[1]/"Datasets/Satellite Dataset").glob("Expanded*ROI"))
rows=list(csv.DictReader((home/"samples.csv").open()))
assert len(rows)==3038
ids=np.array([r["observation"] for r in rows])
torch.set_num_threads(2)
torch.backends.cudnn.deterministic=True
torch.backends.cudnn.benchmark=False
weight=Path.home()/".cache/torch/hub/checkpoints/resnet18-f37072fd.pth"
assert hashlib.sha256(weight.read_bytes()).hexdigest().startswith("f37072fd")
net=torchvision.models.resnet18(weights=None)
net.load_state_dict(torch.load(weight,map_location="cpu",weights_only=True))
net=net.eval().cuda()
stem=nn.Sequential(*list(net.children())[:-3],net.layer4[0]).eval()
cache=home/"stage4.npy"
def load(o):
    site,date,sensor,_=o.split("_")
    with Image.open(d/site/sensor/date[:4]/"Colorful Image"/(o+".png")) as im:
        return np.asarray(im.resize((224,224),Image.Resampling.BILINEAR))
if not cache.exists():
    feat=[]
    with ThreadPoolExecutor(3) as pool,torch.no_grad():
        for i in range(0,len(rows),48):
            x=torch.tensor(np.stack(list(pool.map(load,ids[i:i+48]))),device="cuda").permute(0,3,1,2).float()/255
            x=(x-x.new_tensor([.485,.456,.406])[None,:,None,None])/x.new_tensor([.229,.224,.225])[None,:,None,None]
            feat.append(stem(x).cpu().numpy())
            if i%480==0:print("cache",i,flush=True)
    np.save(cache,np.concatenate(feat))
    np.save(home/"cache_ids.npy",ids)
assert (np.load(home/"cache_ids.npy")==ids).all()
x=torch.as_tensor(np.load(cache),device="cuda")
z=np.load(home.parent/"Phase 2/satellite/frozen224.npz")
lookup={o:k for k,o in enumerate(z["ids"])}
with torch.no_grad():
    regenerated=torch.cat([net.layer4[1](b).mean((2,3)) for b in x.split(48)]).cpu().numpy()
    diff=np.abs(regenerated-z["features"][[lookup[o] for o in ids]])
    print("embedding MAE / max",diff.mean(),diff.max(),flush=True)
    assert diff.mean()<1e-4 and diff.max()<.05
y=torch.tensor([float(r["value"]) for r in rows],device="cuda")
out=home/"tuned"
out.mkdir(exist_ok=True)
preds=[]
for site,sensor in sorted(set((r["id"],r["sensor"]) for r in rows)):
    def subset(role):
        return torch.tensor([i for i,r in enumerate(rows) if r["id"]==site and r["sensor"]==sensor and r["role"]==role],device="cuda")
    tr,va,te=map(subset,["train","val","eval"])
    mu,sd=y[tr].mean(),y[tr].std().clamp(min=.01)
    for seed in [11,42,101]:
        for tune in [False,True]:
            torch.manual_seed(seed)
            block=copy.deepcopy(net.layer4[1]).eval().requires_grad_(tune)
            head=nn.Linear(512,1).cuda()
            opt=torch.optim.AdamW([{"params":head.parameters(),"lr":.002},{"params":block.parameters(),"lr":.00003}],weight_decay=.001)
            def predict(ix):
                return head(block(x[ix]).mean((2,3))).flatten()
            best=float("inf")
            # Batch norm running statistics fixed throughout, including when gradients are enabled.
            for epoch in range(18):
                for ix in tr[torch.randperm(len(tr),device="cuda")].split(32):
                    opt.zero_grad()
                    loss=nn.functional.smooth_l1_loss(predict(ix),(y[ix]-mu)/sd)
                    loss.backward()
                    opt.step()
                with torch.no_grad():mae=float((predict(va)*sd+mu-y[va]).abs().mean())
                if mae<best:
                    best=mae;ep=epoch;state=copy.deepcopy((block.state_dict(),head.state_dict()))
                if epoch-ep>=4:break
            block.load_state_dict(state[0]);head.load_state_dict(state[1])
            with torch.no_grad():
                for ix in [va,te]:
                    values=(predict(ix)*sd+mu).cpu().tolist()
                    for pos,v in zip(ix.tolist(),values):
                        preds.append([ids[pos],seed,int(tune),ep+1,v])
            if tune:
                torch.save({"block":state[0],"head":state[1],"mean":float(mu),"std":float(sd),"epoch":ep+1},out/f"{site}_{sensor}_{seed}.pt")
    print(site,sensor,flush=True)
with (out/"predictions.csv").open("w",newline="") as f:
    w=csv.writer(f);w.writerow(["observation","seed","tuned","epoch","prediction"]);w.writerows(preds)
