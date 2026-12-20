"""Reproduce the synthetic study and its figures with numpy, matplotlib and scikit-learn."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.datasets import make_moons
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(exist_ok=True)
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#b3c2c4", "text.color": "#20363b", "axes.labelcolor": "#374f58",
                     "xtick.color": "#485e66", "ytick.color": "#485e66", "pdf.fonttype": 42})
palette = ["#22867b", "#e28a34", "#465c9a", "#ba4863"]
labels = ["Logistic", "Logistic + cue", "Forest", "Forest + cue"]
levels = np.linspace(.1,.9,9)
runs = 10


def sample(n, seed, noise=.22):
    x, y = make_moons(n_samples=n, noise=noise, random_state=seed)
    u = np.random.default_rng(8000+seed).random(n)
    return x, y, u


def features(x, y, u, q):
    return np.column_stack((x, np.where(u < q, y, 1-y)))


def train(x,y,seed):
    models=[]
    for k in range(4):
        if k < 2:
            m = make_pipeline(StandardScaler(), LogisticRegression(C=1.,max_iter=1000))
        else:
            m = RandomForestClassifier(n_estimators=120,min_samples_leaf=5,random_state=seed,n_jobs=2)
        m.fit(x[:,:2+k%2], y)
        models.append(m)
    return models


def save(fig,name):
    fig.savefig(OUT/(name+".pdf"),bbox_inches="tight",pad_inches=.06,metadata={"CreationDate":None})
    plt.close(fig)


def boundaries(models, x, y):
    from matplotlib.colors import LinearSegmentedColormap
    fig,axes=plt.subplots(1,3,figsize=(8.4,2.65),layout="constrained")
    xx,yy=np.meshgrid(np.linspace(-1.7,2.7,150),np.linspace(-1.2,1.8,95))
    cmap=LinearSegmentedColormap.from_list("classes",["#158379","#f8f8f1","#ea8a35"])
    for ax,k,bit,title in zip(axes,[2,3,3],[0,0,1],["A   Forest, no cue","B   Forest, cue = 0","C   Forest, cue = 1"]):
        grid=np.c_[xx.ravel(),yy.ravel(),np.full(xx.size,bit)]
        prob=models[k].predict_proba(grid[:,:2+k%2])[:,1].reshape(xx.shape)
        ax.contourf(xx,yy,prob,levels=np.linspace(0,1,21),cmap=cmap,alpha=.69)
        ax.contour(xx,yy,prob,levels=[.5],colors="#22343c",linewidths=1.2)
        ax.scatter(*x[:180].T,s=12,c=y[:180],cmap=cmap,edgecolors="white",linewidths=.45)
        ax.set(xlim=(-1.7,2.7),ylim=(-1.2,1.8),xlabel="Feature 1")
        ax.set_title(title,loc="left",fontweight="bold")
    axes[0].set_ylabel("Feature 2")
    save(fig,"boundaries")


def curves(data):
    fig,axes=plt.subplots(1,2,figsize=(8.4,3.45),layout="constrained")
    for i,ax in enumerate(axes):
        for k in range(4):
            values=data[:,:,k,i]
            mid,sd=values.mean(0),values.std(0,ddof=1)
            ax.plot(levels,mid,color=palette[k],marker=["o","s","D","^"][k],ms=4,label=labels[k],lw=2)
            ax.fill_between(levels,mid-sd,mid+sd,color=palette[k],alpha=.16)
        ax.grid(axis="y",alpha=.23)
        ax.set_xticks(levels[::2])
        ax.set_xlabel("Test cue agreement")
        ax.set_title(["A   Accuracy","B   Brier score"][i],loc="left",fontweight="bold")
    axes[0].legend(frameon=False,fontsize=8,loc="lower right")
    save(fig,"curves")


def gaps(values):
    fig,ax=plt.subplots(figsize=(7.6,3.0),layout="constrained")
    for k in range(4):
        a=values[:,k,:].mean(0)
        ax.plot(a,[k,k],color="#c1cdd1",lw=3)
        for j in range(2):
            ax.scatter(a[j],k,s=85,color=["#108276","#e58238"][j],edgecolors="white",zorder=3)
    ax.set_yticks(range(4),labels)
    ax.set(xlim=(0,1.03),xlabel="Accuracy within each group")
    ax.grid(axis="x",alpha=.2)
    ax.invert_yaxis()
    ax.legend([ax.scatter([],[],c=c) for c in ["#108276","#e58238"]],["Cue agrees","Cue conflicts"],
              ncol=2,loc="lower left",bbox_to_anchor=(0,1),frameon=False)
    save(fig,"subgroups")


def main():
    data=np.zeros((runs,len(levels),4,2))
    groups=np.zeros((runs,4,2))
    ablation=np.zeros((runs,3,2,2))
    for seed in range(runs):
        x,y,u=sample(1600,seed)
        test,t,v=sample(4000,seed+100)
        models=train(features(x,y,u,.9),y,seed)
        if seed==0:
            boundaries(models,x,y)
        for j,q in enumerate(levels):
            z=features(test,t,v,q)
            for k,m in enumerate(models):
                p=m.predict_proba(z[:,:2+k%2])[:,1]
                pred=p>.5
                data[seed,j,k]=accuracy_score(t,pred),brier_score_loss(t,p)
                if j==4:
                    for g,mask in enumerate([v<.5,v>=.5]):
                        groups[seed,k,g]=accuracy_score(t[mask],pred[mask])
        for i,q in enumerate([.5,.7,.9]):
            fit=train(features(x,y,u,q),y,seed) if i<2 else models
            for j,rate in enumerate([.1,.9]):
                z=features(test,t,v,rate)
                for k,m in enumerate([fit[1],fit[3]]):
                    ablation[seed,i,j,k]=m.score(z,t)
    curves(data)
    gaps(groups)
    np.set_printoptions(precision=5)
    for name,v in [("metrics",data[:,::4]),("groups",groups),("ablation",ablation)]:
        print(name,"mean",v.mean(0),"sd",v.std(0,ddof=1))
    print("worst",data[:,:,:,0].mean(0).min(0))
    print("delta sd",np.std(data[:,-1,:,0]-data[:,0,:,0],axis=0,ddof=1))


if __name__=="__main__":
    main()

