from pathlib import Path
import numpy as np, pandas as pd
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
import lightgbm as lgb
from xgboost import XGBRegressor
root=Path(__file__).resolve().parent
audit=root.parent/"01_audit"
spl=root.parent/"02_splits"
h=pd.read_parquet(audit/"hydro.parquet")
h["y"]=h.value.where(h.p0_ok)
o=pd.read_parquet(spl/"origin_flags.parquet")
keys=["id","parameter","date"]
df=o.merge(h[keys+["y","country"]],on=keys,validate="1:1")
focus=["balloki","sulemanki"]
east=focus+["sidhnai","islam"]
india=["bhakra","pong","ranjit_sagar"]
up="upstream_discharge"
lev="water_level"
def split(index,n,year):
    val=pd.Timestamp(year-2,1,1)
    test=pd.Timestamp(year,1,1)
    end=pd.Timestamp(2026 if year==2023 else year+1,1,1)
    target=index+pd.Timedelta(days=n)
    train=target<val
    valid=(index>=val)&(target<test)
    ev=(index>=test)&(target<end)
    assert not (train&valid|valid&ev|train&ev).any()
    return train,valid,ev

def features(s,n,L=30):
    t=s.index+pd.Timedelta(days=n)
    a=t.day_of_year.to_numpy()*2*np.pi/365.25
    X=pd.DataFrame(dict(sin=np.sin(a),cos=np.cos(a),sin2=np.sin(2*a),cos2=np.cos(2*a),now=s),index=s.index)
    for k in (1,2,3,6,7,13,20,29,59,89):
        if k<L:
            X[f"lag{k}"]=s.shift(k)
            X[f"change{k}"]=s-s.shift(k)
    for k in [3,7,14,30,60,90]:
        if k<=L:
            w=s.rolling(k,min_periods=1)
            X[f"mean{k}"]=w.mean()
            X[f"range{k}"]=w.max()-w.min()
            X[f"std{k}"]=w.std()
            X[f"count{k}"]=w.count()
    return X

def tree(name,seed=42,rounds=75):
    args=dict(n_estimators=rounds,learning_rate=.065,n_jobs=2,random_state=seed)
    if name=="XGB":
        return XGBRegressor(**args,max_depth=4,objective="reg:absoluteerror",tree_method="hist",max_bin=63)
    return lgb.LGBMRegressor(**args,verbosity=-1,num_leaves=15,min_child_samples=35,max_bin=63,objective="regression_l1",deterministic=True,force_col_wise=True)
def fit(name,X,Y,tr,predict,seed=42,weight=None,rounds=75):
    if name=="ridge":
        model=make_pipeline(StandardScaler(),Ridge(alpha=100))
        X=X.fillna(X.loc[tr].median()).fillna(0.)
        model.fit(X.loc[tr],Y[tr])
    else:
        model=tree(name,seed,rounds)
        model.fit(X.loc[tr],Y[tr],sample_weight=weight)
    return model.predict(X.loc[predict])
def task(g,n,year):
    s=g.y.shift(1) if g.country.iloc[0]=="India" else g.y
    tr,va,te=split(g.index,n,year)
    ok=g["eligible"+str(n)].to_numpy()
    tr=tr&ok
    va=va&ok
    te=te&ok
    Y=g.y.shift(-n).to_numpy()
    assert np.isfinite(Y[tr|va|te]).all()
    out=g.loc[va|te,["id","parameter"]].copy()
    out["lead"]=n
    out["fold"]=year
    out["role"]=np.where(va[va|te],"val","eval")
    out["actual"]=Y[va|te]
    scale=np.subtract(*np.percentile(Y[tr],[75,25])) if tr.any() else 0
    out["scale"]=scale if scale>0 else max(np.abs(Y[tr]).mean(),1.) if tr.any() else 1.
    return s,Y,tr,va,te,out

def baseline(g,n,year,wide=False):
    s,y,tr,va,te,r=task(g,n,year)
    if tr.sum()<100 or va.sum()<20 or te.sum()==0:return None
    use=va|te
    past=g.y[g.index<pd.Timestamp(year-2,1,1)]
    cal=past.groupby(past.index.strftime("%m%d")).median()
    def cl(d):return cal.reindex(d.strftime("%m%d")).fillna(past.median()).to_numpy()
    a=s.loc[use].to_numpy()
    b=cl(r.index+pd.Timedelta(days=n))
    anomaly=a-cl(r.index-pd.Timedelta(days=int(g.country.iloc[0]=="India")))
    r["persist"]=a
    r["season"]=b
    r["anomaly"]=b+anomaly
    r["decay"]=b+np.exp(-n/10)*anomaly
    X=features(s,n)
    delta=y-s.to_numpy()
    r["ridge"]=a+fit("ridge",X,delta,tr,use)
    r["direct"]=fit("LGB",X,y,tr,use)
    r["delta"]=a+fit("LGB",X,delta,tr,use)
    r["xgb"]=a+fit("XGB",X,delta,tr,use)
    if wide:
        for L in [14,90]:
            r[f"lag{L}"]=a+fit("LGB",features(s,n,L),delta,tr,use)
        t=tr.copy()
        t[np.where(tr)[0][np.arange(tr.sum())%5!=0]]=False
        r["fifth"]=a+fit("LGB",X,delta,t,use)
    for col in r.columns[7:]:
        r[col]=r[col].clip(lower=0)
    return r.reset_index()

if __name__=="__main__":
    out=root/"hydro"
    out.mkdir(exist_ok=True)
    for (i,p),g in df.groupby(["id","parameter"]):
        g=g.set_index("date").sort_index()
        assert g.index.to_series().diff().dropna().eq(pd.Timedelta(days=1)).all()
        allrows=[]
        spec=i in east and p==up
        for year in (range(2017,2024) if spec else [2022 if i in india else 2023]):
            for n in (3,7,21):
                r=baseline(g,n,year,spec)
                if r is not None:allrows.append(r)
        if allrows:pd.concat(allrows).to_parquet(out/f"{i}_{p}.parquet",index=False)
        print(i,p,len(allrows),flush=True)
