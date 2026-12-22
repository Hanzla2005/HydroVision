"""Matched-complexity sensitivity: fixed direct trees, delay to data delivery and sham 365-day features."""
from fusion import *
rows=[]
for i in ["chashma","mangla","tarbela"]:
    g=df[(df.id==i)&(df.parameter==lev)].set_index("date")
    W=met(i,g.index)
    Y=g.y.shift(-7).to_numpy()
    t=g.index+pd.Timedelta(days=7)
    train=t<=pd.Timestamp(2020,9,30)
    use=(g.index.year>=2023)&np.isfinite(Y)
    for lag in [0,7,30,90]:use&=g.y.shift(lag).notna().to_numpy()
    for lag in [30,90]:
        s=g.y.shift(lag)
        tr=train&np.isfinite(Y)&s.notna().to_numpy()
        X=features(s,7).join(W)
        pred=fit("LGB",X,Y,tr,use)
        for delay in [1,3,7]:
            T,A,_,fresh=sensors([i],g.index,2023,delay)
            r=pd.DataFrame({"date":g.index[use],"id":i,"lag":lag,"delivery":delay,"actual":Y[use],"base":pred,"fresh":fresh[use].to_numpy()})
            r["quality"]=fit("LGB",X.join(T),Y,tr,use)
            r["area"]=fit("LGB",X.join(T).join(A),Y,tr,use)
            r["sham"]=fit("LGB",X.join(T).join(A.shift(365)),Y,tr,use)
            r.loc[~r.fresh,["quality","area","sham"]]=np.repeat(pred[~r.fresh.to_numpy(),None],3,axis=1)
            rows.append(r)
        print(i,lag,flush=True)
a=pd.concat(rows)
a.to_parquet(root/"scores/sensitivity.parquet",index=False)
for c in ["base","quality","area","sham"]:a[c]=(a[c]-a.actual).abs()
a.groupby(["id","lag","delivery"])[["base","quality","area","sham","fresh"]].mean().to_csv(root/"scores/sensitivity.csv")
