from base import *
out=root/"neural"
out.mkdir(exist_ok=True)
xx=[];yy=[];mm=[];ii=[];ss=[];keys=[]
for idx,i in enumerate(east):
    g=df[(df.id==i)&(df.parameter==up)].set_index("date")
    s=g.y
    z=s.loc[:"2020"].dropna()
    center=z.median()
    scale=max(z.quantile(.75)-z.quantile(.25),1.)
    a=g.index.day_of_year.to_numpy()*2*np.pi/365.25
    channels=np.stack([np.arcsinh((s.ffill(limit=2).fillna(center)-center)/scale),s.notna(),np.sin(a),np.cos(a)],axis=1)
    X=np.lib.stride_tricks.sliding_window_view(channels,30,axis=0).transpose(0,2,1)
    y=[];mask=[]
    for n in [3,7,21]:
        _,Y,t,v,e,_=task(g,n,2023)
        mask.append((t.astype(int)+v*2+e*3)[29:])
        y.append(((Y-s.to_numpy())/scale)[29:])
    M=np.stack(mask,axis=1)
    use=M.max(1)>0
    xx.append(X[use]);yy.append(np.stack(y,axis=1)[use]);mm.append(M[use]);ii.extend([idx]*use.sum())
    keys.append(pd.DataFrame({"id":i,"date":s.index[29:][use],"start":s.to_numpy()[29:][use],"scale":scale,"center":center}))
data=pd.concat(keys,ignore_index=True)
m=np.vstack(mm)
assert not ((m.max(1)>1)&(m==1).any(1)).any()
Y=np.vstack(yy)
assert np.isfinite(Y[m>0]).all()
np.savez(out/"input.npz",X=np.vstack(xx).astype("float32"),Y=np.where(m>0,Y,0).astype("float32"),M=m,I=ii)
data.to_csv(out/"keys.csv",index=False)
