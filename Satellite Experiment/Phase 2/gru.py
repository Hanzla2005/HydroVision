import torch as t,numpy as np
from torch import nn
from pathlib import Path
t.set_num_threads(2)
t.backends.cudnn.benchmark=False
t.backends.cudnn.deterministic=True
out=Path(__file__).resolve().parent/"neural"
d=np.load(out/"input.npz")
X,Y,M,I=[t.tensor(d[k],device="cuda") for k in ["X","Y","M","I"]]
class GRU(nn.Module):
    def __init__(self):
        super().__init__()
        self.seq=nn.GRU(4,32,batch_first=True)
        self.loc=nn.Embedding(4,4)
        self.fc=nn.Sequential(nn.Linear(40,32),nn.ReLU(),nn.Linear(32,3))
    def forward(self,x,i):
        return self.fc(t.cat([self.seq(x)[1][0],self.loc(i),x[:,-1]],1))
train=t.where((M==1).any(1))[0]
val=t.where((M==2).any(1))[0]
for seed in [11,23,42,67,101]:
    t.manual_seed(seed)
    model=GRU().cuda()
    opt=t.optim.Adam(model.parameters(),lr=.003)
    hist=[];best=1e9
    for epoch in range(28):
        model.train()
        for ix in train[t.randperm(len(train),device="cuda")].split(512):
            opt.zero_grad()
            err=(model(X[ix],I[ix])-Y[ix]).abs()
            loss=err[M[ix]==1].mean()
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(),5.)
            opt.step()
        model.eval()
        with t.no_grad():
            err=(model(X[val],I[val])-Y[val]).abs()
            score=float(t.stack([err[(I[val]==i)[:,None]&(M[val]==2)].mean() for i in range(4)]).mean())
        hist.append(score)
        if score<best:
            best=score;step=epoch
            t.save(model.state_dict(),out/f"gru{seed}.pt")
        if epoch-step>=5:break
    model.load_state_dict(t.load(out/f"gru{seed}.pt",weights_only=True))
    with t.no_grad():
        pred=t.cat([model(X[ix],I[ix]) for ix in t.arange(len(X),device="cuda").split(1024)]).cpu().numpy()
    np.savez(out/f"pred{seed}.npz",pred=pred,validation=hist)
    print(seed,step,best,flush=True)
