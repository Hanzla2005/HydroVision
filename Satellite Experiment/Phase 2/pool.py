from base import *
import sys
out=root/"pool"
out.mkdir(exist_ok=True)
for group,full in df.groupby(["country","parameter"]):
    year=2022 if group[0]=="India" else 2023
    for n in [3,7,21]:
        data=[];labels=[];masks=[];results=[];scales=[];starts=[]
        for i,g in full.groupby("id"):
            g=g.set_index("date")
            s,y,t,v,e,r=task(g,n,year)
            if t.sum()<100 or v.sum()<20 or e.sum()==0:continue
            z=s.to_numpy()[t]
            scale=max(np.percentile(z,75)-np.percentile(z,25),1.)
            center=np.median(z)
            ok=t|v|e
            X=features((s-center)/scale,n).loc[ok].copy()
            X["station"]=i
            data.append(X);masks.append(t[ok]);results.append(r)
            labels.append((y[ok]-s.to_numpy()[ok])/scale)
            scales.extend([scale]*len(r))
            starts.extend(s[v|e].tolist())
        X=pd.get_dummies(pd.concat(data),columns=["station"],dtype=float).reset_index(drop=True)
        t=np.concatenate(masks)
        y=np.concatenate(labels)
        r=pd.concat(results)
        assert len(r)==(~t).sum()
        for every in [1,5]:
            take=t.copy()
            take[np.flatnonzero(t)[np.arange(t.sum())%every!=0]]=False
            pred=fit("LGB",X,y,take,~t,rounds=120)
            r[f"pool{every}"]=np.maximum(0,starts+pred*np.array(scales))
        r.reset_index().to_parquet(out/f"{group[0]}_{group[1]}_{n}.parquet",index=False)
        print(group,n,len(y),flush=True)
