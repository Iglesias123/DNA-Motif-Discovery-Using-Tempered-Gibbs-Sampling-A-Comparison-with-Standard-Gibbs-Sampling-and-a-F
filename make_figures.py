import json, numpy as np, csv, os
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
rates=[0,10,20,30,40]; M=["kmer","gibbs","tempered"]
lab={"kmer":"Frequent k-mer","gibbs":"Standard Gibbs (T=1)","tempered":"Tempered Gibbs"}
sty={"kmer":("#555","s","--"),"gibbs":("#1b7f79","o","-"),"tempered":("#c0392b","D","-.")}
R={r:json.load(open(f"results/main_{r}.json")) for r in rates}
def a(r,m,k): return np.array([d[m][k] for d in R[r]])
plt.rcParams.update({"font.size":9,"font.family":"serif"})
os.makedirs("figures",exist_ok=True)
for k,fn,yl,ttl in [("recovery","fig2_recovery","Recovery rate","Recovery rate vs mutation rate"),
                    ("cons","fig3_consensus","Consensus similarity","Consensus similarity vs mutation rate"),
                    ("exact","figS_exact","Exact site rate","Exact site rate vs mutation rate")]:
    fig,ax=plt.subplots(figsize=(4.2,3.1))
    for m in M:
        mu=[a(r,m,k).mean() for r in rates]; se=[a(r,m,k).std(ddof=1)/np.sqrt(len(R[r])) for r in rates]
        c,mk,ls=sty[m]; ax.errorbar(rates,mu,yerr=se,color=c,marker=mk,ls=ls,capsize=2,ms=4,label=lab[m])
    ax.set_xlabel("Mutation rate (%)"); ax.set_ylabel(yl); ax.set_xticks(rates); ax.set_ylim(0,1.05)
    ax.set_title(ttl,fontsize=9); ax.legend(frameon=False,fontsize=7); ax.grid(alpha=.25)
    fig.tight_layout(); fig.savefig(f"figures/{fn}.png",dpi=300); fig.savefig(f"figures/{fn}.pdf"); plt.close(fig)
with open("figures/table2_recovery.csv","w",newline="") as f:
    w=csv.writer(f); w.writerow(["Mutation","k-mer","Gibbs","Tempered"])
    for r in rates: w.writerow([f"{r}%"]+[f"{a(r,m,'recovery').mean():.3f} ± {a(r,m,'recovery').std(ddof=1):.3f}" for m in M])
# Fig 1
F=json.load(open("results/fig1.json")); T0,al=3.0,0.97
fig,ax=plt.subplots(1,3,figsize=(10.5,2.9))
t=np.arange(100)
ax[0].plot(t,np.maximum(1,T0*al**t),color="#c0392b",label="Tempered (T0=3, α=0.97)"); ax[0].plot(t,np.ones(100),color="#1b7f79",label="Standard (T=1)")
ax[0].set(xlabel="Sweep t",ylabel="Temperature $T_t$",title="(a) Cooling schedule"); ax[0].legend(frameon=False,fontsize=7)
k=np.arange(len(F["dist"]["1.0"]))
ax[1].plot(k,F["dist"]["1.0"],color="#1b7f79",label="T=1"); ax[1].plot(k,F["dist"]["3.0"],color="#c0392b",label="T=3")
ax[1].axvline(F["true_pos"],color="k",ls=":",label="planted site"); ax[1].set(xlabel="Window start k",ylabel="P(a_i = k)",title="(b) Sampling distribution"); ax[1].legend(frameon=False,fontsize=7)
for key,c,l in [("std","#1b7f79","Standard"),("tmp","#c0392b","Tempered")]:
    x=np.array(F[key]); mu,sd=x.mean(0),x.std(0)
    ax[2].plot(t,mu,color=c,label=l); ax[2].fill_between(t,mu-sd,mu+sd,color=c,alpha=.2)
ax[2].set(xlabel="Sweep t",ylabel="Total log-odds",title="(c) Score per sweep (10 starts)"); ax[2].legend(frameon=False,fontsize=7)
fig.tight_layout(); fig.savefig("figures/fig1_tempering.png",dpi=300); fig.savefig("figures/fig1_tempering.pdf")