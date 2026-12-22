from base import *
weather=pd.read_parquet(audit/"weather.parquet")
def met(i,index):
    z=weather[weather.id==i].set_index("first_issue_day").reindex(index)
    ans=pd.DataFrame(index=index)
    ans["rain"]=z.Rain
    for n in [3,7,14,30]:
        ans[f"rain{n}"]=z.Rain.rolling(n).sum()
    ans["wet14"]=z.Rain.gt(1).astype(float).where(z.Rain.notna()).rolling(14).sum()
    ans["max7"]=z.Rain.rolling(7).max()
    for col in ["RH2M","T2M"]:
        ans[col]=z[col].rolling(7).mean()
        ans[col+"diff"]=ans[col]-z[col].rolling(30).mean()
    return ans
parents={"balloki":["ranjit_sagar"],"sulemanki":["bhakra","pong"],"sidhnai":["ranjit_sagar","balloki"],"islam":["bhakra","pong","sulemanki"]}
def inputs(i,g,n):
    s=g.y.shift(1) if i in india else g.y
    X=features(s,n)
    W=met(i,g.index)
    G=pd.DataFrame(index=g.index)
    for parent in parents.get(i,[]):
        G=G.join(met(parent,g.index).add_prefix(parent+"_"))
    return X,W,G
if __name__=="__main__":
    rows=[]
    for (i,p),g in df.groupby(["id","parameter"]):
        g=g.set_index("date").sort_index()
        spec=i in east and p==up
        for n in [3,7,21]:
            X,W,G=inputs(i,g,n)
            for year in (range(2017,2024) if spec else [2022 if i in india else 2023]):
                s,y,tr,va,te,r=task(g,n,year)
                if tr.sum()<100 or va.sum()<20 or te.sum()==0:continue
                use=va|te
                A=X.join(W)
                r["local"]=s[use].to_numpy()+fit("LGB",A,y-s.to_numpy(),tr,use)
                r["local_direct"]=fit("LGB",A,y,tr,use)
                if spec:
                    r["regional"]=s[use].to_numpy()+fit("LGB",A.join(G),y-s.to_numpy(),tr,use)
                    r["regional_direct"]=fit("LGB",A.join(G),y,tr,use)
                    r["weather_only"]=fit("LGB",X.iloc[:,:4].join(W).join(G),y,tr,use)
                for col in r.columns[7:]:r[col]=r[col].clip(lower=0)
                rows.append(r.reset_index())
        print(i,p,flush=True)
    pd.concat(rows).to_parquet(root/"weather.parquet",index=False)
