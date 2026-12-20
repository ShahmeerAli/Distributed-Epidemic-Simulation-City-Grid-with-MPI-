"""Create report figures from the existing simulation evidence; no new timings."""
import json
import os
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/report_work/assets'
OUT.mkdir(parents=True, exist_ok=True)
os.environ['MPLCONFIGDIR'] = str(OUT / '.matplotlib')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
from matplotlib.colors import ListedColormap
plt.rcParams.update({'font.family':'Times New Roman', 'font.size':11, 'figure.dpi':180,
                     'axes.spines.top':False, 'axes.spines.right':False})
records=json.loads((ROOT/'output/benchmarks/benchmark.json').read_text())['records']
palette=['#245888','#33855b','#b16728']

for metric, ylabel, title, name in [('speedup','Speed-up relative to serial','Strong scaling: fixed city size','strong_speedup'),
                                    ('efficiency','Efficiency, S / ranks','Strong-scaling efficiency','strong_efficiency')]:
    fig,ax=plt.subplots(figsize=(7.4,4.3),layout='constrained')
    for j,n in enumerate((256,512,1024)):
        for mode,style in [('blocking','-'),('nonblocking','--')]:
            rows=sorted([r for r in records if r['experiment']=='strong' and r['rows']==n and r['mode']==mode],key=lambda r:r['ranks'])
            ax.plot([r['ranks'] for r in rows],[r[metric] for r in rows],style,marker='o',color=palette[j],label=f'{n} x {n}, {mode}')
    if metric=='efficiency': ax.axhline(1,color='gray',linestyle=':',linewidth=1)
    ax.set(xlabel='MPI ranks',ylabel=ylabel,title=title,xticks=[1,2,4,8]);ax.grid(axis='y',alpha=.2);ax.legend(fontsize=9,ncol=2)
    fig.savefig(OUT/f'{name}.png');plt.close(fig)

fig,axes=plt.subplots(1,2,figsize=(8,3.6),layout='constrained')
for mode,color in [('blocking',palette[0]),('nonblocking',palette[1])]:
    rows=sorted([r for r in records if r['experiment']=='weak' and r['mode']==mode],key=lambda r:r['ranks'])
    axes[0].plot([r['ranks'] for r in rows],[r['seconds'] for r in rows],'o-',label=mode,color=color)
    axes[1].plot([r['ranks'] for r in rows],[r['weak_efficiency']*100 for r in rows],'o-',label=mode,color=color)
axes[0].set(title='Weak-scaling runtime',ylabel='Median seconds',xlabel='MPI ranks',xticks=[1,2,4,8])
axes[1].set(title='Weak-scaling efficiency',ylabel='Efficiency (%)',xlabel='MPI ranks',xticks=[1,2,4,8])
for ax in axes: ax.grid(axis='y',alpha=.2);ax.legend(fontsize=9)
fig.savefig(OUT/'weak_scaling.png');plt.close(fig)

fig,ax=plt.subplots(figsize=(7.4,3.6),layout='constrained')
selected=[r for r in records if r['experiment']=='strong' and r['rows']==1024 and r['ranks']==8]
bottom=np.zeros(2)
for phase,label,color in [('compute','Compute','#245888'),('halo_post_wait','Exposed halo post/wait','#b16728'),('statistics','Statistics','#33855b'),('final_gather','Final packing/gather','#777777')]:
    vals=[r[phase] for r in selected];ax.bar([r['mode'] for r in selected],vals,bottom=bottom,label=label,color=color,width=.5);bottom+=vals
ax.set(ylabel='Seconds',title='1024 x 1024, eight ranks: separate phase medians');ax.set_xlim(-.5,2.4);ax.legend(fontsize=9,loc='center right');ax.grid(axis='y',alpha=.15)
fig.savefig(OUT/'phase_breakdown.png');plt.close(fig)

def box(ax,x,y,w,h,text,color='#e9eff5'):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.015',facecolor=color,edgecolor='#526779',linewidth=1))
    ax.text(x+w/2,y+h/2,text,ha='center',va='center',fontsize=10)

fig,ax=plt.subplots(figsize=(8,3.6));ax.set(xlim=(0,1),ylim=(-.08,1));ax.axis('off')
box(ax,.36,.73,.28,.20,'Config + model.py\nShared state-update rules')
box(ax,.05,.40,.27,.20,'serial.py\nOne-process reference')
box(ax,.68,.40,.27,.20,'mpi_sim.py\nDistributed row strips')
box(ax,.15,.06,.29,.20,'verify.py\nExact output comparisons')
box(ax,.56,.06,.29,.20,'benchmark.py\nMeasured scaling evidence')
for start,end in [((.43,.73),(.19,.60)),((.57,.73),(.81,.60)),((.19,.40),(.25,.26)),((.76,.40),(.38,.26)),((.84,.40),(.72,.26)),((.27,.40),(.63,.26))]:
    ax.annotate('',xy=end,xytext=start,arrowprops={'arrowstyle':'->','color':'#526779'})
ax.text(.5,-.055,'support.py provides CLI, output files and repeated-run summaries to both implementations.',ha='center',fontsize=10)
fig.savefig(OUT/'architecture.png',bbox_inches='tight');plt.close(fig)

fig,ax=plt.subplots(figsize=(7.5,4));ax.set(xlim=(0,10),ylim=(0,10));ax.axis('off')
for idx,(name,low,high,color) in enumerate([('Rank 0',0,4,'#dce8f4'),('Rank 1',5,8,'#dfefe4'),('Rank 2',9,12,'#f4e9da'),('Rank 3',13,16,'#e8e2f1')]):
    y=8-idx*2
    ax.add_patch(Rectangle((.7,y),4.1,1.5,facecolor=color,edgecolor='#526779'))
    ax.text(2.75,y+.75,f'{name}: global rows {low}-{high}\nAll 19 columns',ha='center',va='center',fontsize=11)
    if idx<3: ax.annotate('',xy=(2.75,y-.5),xytext=(2.75,y),arrowprops={'arrowstyle':'<->','color':'#526779','shrinkA':0,'shrinkB':0,'mutation_scale':7})
ax.text(6.1,8.8,'Rank 1 local rows',fontsize=12,weight='bold')
for i,(text,color) in enumerate([('0: halo, global row 4','#eeeeee'),('1: owned, global row 5','#dfefe4'),('2: owned, global row 6','#dfefe4'),('3: owned, global row 7','#dfefe4'),('4: owned, global row 8','#dfefe4'),('5: halo, global row 9','#eeeeee')]):
    y=7.65-i*.85;ax.add_patch(Rectangle((5.7,y),3.9,.75,facecolor=color,edgecolor='#b5c0c9'));ax.text(7.65,y+.375,text,ha='center',va='center',fontsize=10)
fig.savefig(OUT/'decomposition.png',bbox_inches='tight');plt.close(fig)

fig,ax=plt.subplots(figsize=(8,2.8));ax.set(xlim=(0,10),ylim=(0,3));ax.axis('off')
ax.text(.05,2.45,'Blocking',weight='bold');ax.text(.05,1.1,'Non-blocking',weight='bold')
for x,w,text,color in [(1.8,2.4,'Halo exchange','#e6c9a6'),(4.2,2.5,'Interior','#bdd5e9'),(6.7,1.4,'Boundary','#badac4')]:
    ax.add_patch(Rectangle((x,2.1),w,.65,facecolor=color,edgecolor='white'));ax.text(x+w/2,2.425,text,ha='center',va='center',fontsize=10)
for x,y,w,text,color in [(1.8,.95,3.5,'Messages in flight','#e6c9a6'),(2,.2,2.5,'Interior work','#bdd5e9'),(4.5,.2,.8,'Wait','#eeeeee'),(5.3,.2,1.5,'Boundary','#badac4')]:
    ax.add_patch(Rectangle((x,y),w,.65,facecolor=color,edgecolor='white'));ax.text(x+w/2,y+.325,text,ha='center',va='center',fontsize=10)
ax.text(8.3,1.45,'Schematic only;\nnot measured durations.',ha='center',fontsize=10)
fig.savefig(OUT/'overlap.png',bbox_inches='tight');plt.close(fig)

with np.load(ROOT/'output/demo/snapshots.npz',allow_pickle=False) as saved:
    frames=saved['frames'];steps=saved['steps'];indices=[0,len(steps)//4,len(steps)//2,len(steps)-1]
fig,axes=plt.subplots(1,4,figsize=(8,2.8),layout='constrained')
cmap=ListedColormap(['#425978','#ff806b','#5fd7c0'])
for ax,idx in zip(axes,indices):
    ax.imshow(frames[idx],cmap=cmap,vmin=0,vmax=2,interpolation='nearest');ax.set_title(f'Step {steps[idx]}',fontsize=10);ax.axis('off')
fig.savefig(OUT/'snapshots.png');plt.close(fig)
print('Created report assets:',len(list(OUT.glob('*.png'))))
