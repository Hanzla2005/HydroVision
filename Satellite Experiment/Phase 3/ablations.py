"""Matched direct tree controls across modalities. Calendar terms always included."""
from pathlib import Path
import sys
home=Path(__file__).resolve().parent
sys.path.insert(0,str(home.parent/"Phase 2"))
from fusion import *
pred=[]
for i in ["chashma","mangla","tarbela"]:
    g=df[(df.id==i)&(df.parameter==lev)].set_index("date")
    old=pd.read_parquet(home/"flow0"/(i+".parquet"))
    T,A,_,_=sensors([i],g.index,2023)
    W=met(i,g.index)
    for n in [3,7,21]:
        y=g.y.shift(-n).to_numpy()
        tr=(g.index+pd.Timedelta(days=n)<=pd.Timestamp("2020-09-30"))&np.isfinite(y)
        cal=features(g.y,n).iloc[:,:4]
        for lag in [0,1,3,7,14,21]:
            X=features(g.y.shift(lag),n)
            mask=tr&g.y.shift(lag).notna().to_numpy()
            t=old[(old.lead==n)&(old.delay==lag)&(old.role=="eval")].copy()
            use=g.index.isin(t.date)
            assert np.array_equal(y[use],t.actual)
            t=t[["id","date","lead","delay","actual","history","met","area"]]
            # Same training dates across all arms for this delay.
            for name,Z in [("W",cal.join(W)),("S",cal.join(T).join(A)),("HS",X.join(T).join(A)),("WS",cal.join(W).join(T).join(A))]:
                t[name]=fit("LGB",Z,y,mask,use)
            pred.append(t.rename(columns={"history":"H","met":"HW","area":"HWS"}))
        print(i,n,flush=True)
d=pd.concat(pred)
d.to_parquet(home/"ablation_predictions.parquet",index=False)
cols=["H","W","S","HW","HS","WS","HWS"]
assert np.isfinite(d[cols]).all().all()
d[cols]=d[cols].sub(d.actual,axis=0).abs()
d.groupby(["id","delay","lead"])[cols].mean().to_csv(home/"ablation_scores.csv")
