import json, numpy as np
from scipy.stats import wilcoxon
rates=[0,10,20,30,40]; M=["kmer","gibbs","tempered"]
R={r:json.load(open(f"results/main_{r}.json")) for r in rates}
def arr(r,m,k): return np.array([d[m][k] for d in R[r]])
def wl(a,b):
    d=a-b; return int((d>0).sum()),int((d<0).sum()),int((d==0).sum())
def wp(a,b):
    d=a-b
    return 1.0 if np.all(d==0) else wilcoxon(a,b).pvalue
out=[]
for k,name in [("recovery","RECOVERY"),("exact","EXACT"),("cons","CONSENSUS")]:
    out.append(f"== {name} mean±std ==")
    for r in rates:
        out.append(f"{r:>3}% "+"  ".join(f"{m}: {arr(r,m,k).mean():.3f}±{arr(r,m,k).std(ddof=1):.3f}" for m in M))
out.append("== paired tests ==")
for r in rates:
    g,t,k=arr(r,"gibbs","recovery"),arr(r,"tempered","recovery"),arr(r,"kmer","recovery")
    out.append(f"{r}%: temp-std={np.mean(t-g):+.3f} p={wp(t,g):.3f} W/L/T(temp vs std)={wl(t,g)} | "
               f"temp-kmer={np.mean(t-k):+.3f} p={wp(t,k):.3f} WLT={wl(t,k)} | std-kmer={np.mean(g-k):+.3f} p={wp(g,k):.3f} WLT={wl(g,k)}")
out.append("== runtime (s/dataset, mean) ==")
for m in M: out.append(m+" "+" ".join(f"{np.mean([arr(r,m,'time').mean() for r in rates]):.4f}" for _ in [0]))
S=json.load(open("results/single_start_30.json"))
g=np.array([d["gibbs"]["recovery"] for d in S]); t=np.array([d["tempered"]["recovery"] for d in S])
out.append(f"== single start 30% (30 datasets) == std={g.mean():.3f} temp={t.mean():.3f} diff={np.mean(t-g):+.3f} p={wp(t,g):.3f} WLT(temp vs std)={wl(t,g)}")
open("results/summary.txt","w").write("\n".join(out)); print("\n".join(out))