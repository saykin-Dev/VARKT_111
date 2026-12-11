"""Сравнение телеметрии KSP с моделью: python compare3.py

Нужны out/ksp.csv (автопилот), out/model_cds_est.csv и out/model_cds_meas.csv
(модель с оценочным и с измеренным CdS). Пишет out/compare_3way.png, out/errors.png, errors.csv.
"""
import pandas as pd, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
k=pd.read_csv('out/ksp.csv')
me=pd.read_csv('out/model_cds_est.csv'); mm=pd.read_csv('out/model_cds_meas.csv')
plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False,
                     "axes.edgecolor":"#9c9c9c","axes.labelcolor":"#333","xtick.color":"#555","ytick.color":"#555"})
S=[(k,"KSP (телеметрия)","#257de0","-"),(mm,"модель, измеренный CdS","#00b894","--"),(me,"модель, оценка CdS","#f47230",":")]
panels=[("h",1e-3,"Высота, км",None),("v_vert",1,"Вертикальная скорость, м/с",None),("v_hor",1,"Горизонтальная скорость, м/с",None),
        ("m",1,"Масса, кг",None),("drag",1e-3,"Сопротивление, кН",130),("apo",1e-3,"Апоцентр, км",(0,120))]
fig,ax=plt.subplots(3,2,figsize=(12,11))
for a,(c,sc,lab,lim) in zip(ax.flat,panels):
    for d,n,col,ls in S:
        dd=d[d.t<=360]
        y=dd[c]*sc
        if c=="apo": y=y.clip(upper=200)
        a.plot(dd.t,y,color=col,ls=ls,lw=2,label=n)
    a.set_ylabel(lab); a.set_xlabel("Время от старта, с"); a.grid(True,color="#e6e6e6",lw=0.8)
    if c=="drag": a.set_xlim(0,130)
    if isinstance(lim,tuple): a.set_ylim(*lim)
ax[0,0].legend(frameon=False,loc="lower right")
fig.suptitle("Выведение TIROS-1: модель и KSP",fontsize=13)
fig.tight_layout(); fig.savefig("out/compare_3way.png",dpi=110)

# погрешности модели с измеренным CdS относительно KSP на активном участке и до доразгона
t=k.t[k.t<=343].to_numpy()
rows=[]
for c,lab in [("h","высота, м"),("v_vert","верт. скорость, м/с"),("v_hor","гор. скорость, м/с"),("v_orb","орб. скорость, м/с"),("m","масса, кг")]:
    for d,n in ((mm,"изм. CdS"),(me,"оценка CdS")):
        ym=np.interp(t,d.t,d[c]); yk=np.interp(t,k.t,k[c]); e=ym-yk
        rows.append((lab,n,np.max(np.abs(e)),100*np.mean(np.abs(e))/np.max(np.abs(yk))))
tab=pd.DataFrame(rows,columns=["величина","модель","макс. |модель-KSP|","средняя отн., % от макс."]).round(1)
print(tab.to_string(index=False))
tab.to_csv("errors.csv",index=False)
fig,ax=plt.subplots(1,2,figsize=(12,4))
for c,sc,lab,a in (("h",1e-3,"Высота: модель - KSP, км",ax[0]),("v_hor",1,"Гор. скорость: модель - KSP, м/с",ax[1])):
    for d,n,col,ls in S[1:]:
        a.plot(t,(np.interp(t,d.t,d[c])-np.interp(t,k.t,k[c]))*sc,color=col,ls=ls,lw=2,label=n)
    a.axhline(0,color="#9c9c9c",lw=0.8); a.set_ylabel(lab); a.set_xlabel("Время от старта, с"); a.grid(True,color="#e6e6e6",lw=0.8)
ax[0].legend(frameon=False)
fig.tight_layout(); fig.savefig("out/errors.png",dpi=110)
