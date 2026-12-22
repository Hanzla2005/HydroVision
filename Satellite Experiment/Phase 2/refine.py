"""Equal-budget sensitivity analysis for eastern U/S only. No access to evaluation errors."""
from fusion import *
from itertools import product
configs=list(product(["direct","delta"],[7,23],[35,80,150]))
pd.DataFrame(configs,columns=["target","leaves","rounds"]).to_csv(root/"search_space.csv",index_label="candidate")
rows=[]
for i in east:
    g=df[(df.id==i)&(df.parameter==up)].set_index("date")
    sites=[p for p in parents[i] if p in india]
    T,A,E,fresh=sensors(sites,g.index,2023)
    C=context(i,g.index)
    for n in [7,3,21]:
        s,Y,tr,va,te,r=task(g,n,2023)
        X,W,G=inputs(i,g,n)
        B=pd.concat([X,W,G,C],axis=1)
        for name,Z in {"history":X,"hydromet":B,"flags":B.join(T),"water":B.join(T).join(A)}.items():
            for k,(mode,leaves,rounds) in enumerate(configs):
                model=tree("LGB",rounds=rounds).set_params(num_leaves=leaves)
                y=Y if mode=="direct" else Y-s.to_numpy()
                model.fit(Z.loc[tr],y[tr])
                pred=model.predict(Z.loc[va|te])
                if mode=="delta":pred+=s[va|te].to_numpy()
                r[f"{name}_{k}"]=pred.clip(0)
        rows.append(r.reset_index())
        print(i,n,flush=True)
pd.concat(rows).to_parquet(root/"search.parquet",index=False)
