"""Layout-only adjustments for legends/annotations found to intersect chart data.

The numeric series are those of the matching frozen charts. The second-volume
heatmap is deliberately based on sampled source colours, never inferred rates.
"""
from pathlib import Path
from datetime import datetime
import json
import re

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib import font_manager
from matplotlib.patches import Rectangle
from matplotlib.ticker import FixedLocator
import numpy as np
from PIL import Image

from src.course_reports import FIGURE_SOURCE, SOURCE, ROOT

FIXES={'01-13':'P38','02-05':None,'02-13':'P26','04-06':'M01','04-11':'P33','03-19':'E03','04-03':'P27','04-16':'M04'}
COLORS=['#285a80','#95713d','#268393','#536d8f']


def init():
    win=Path('C:/Windows/Fonts/simhei.ttf')
    if win.exists(): font_manager.fontManager.addfont(win)
    plt.rcParams.update({'font.family':['SimHei','DejaVu Sans'],'font.size':10,
        'figure.facecolor':'white','savefig.facecolor':'white','axes.spines.top':False,
        'axes.spines.right':False,'axes.edgecolor':'#86929c','axes.labelcolor':'#324652',
        'axes.unicode_minus':False,'xtick.color':'#3e4a54','ytick.color':'#3e4a54',
        'text.color':'#233849','svg.fonttype':'path','svg.hashsalt':'course-reports'})


def shade(ax):
    ax.set_axisbelow(True);ax.grid(axis='x',color='#e4eaee',lw=.6)


def export(key, fig):
    path=FIGURE_SOURCE/f'{key}.svg'
    fig.savefig(path,format='svg',bbox_inches='tight',pad_inches=.115,metadata={'Date':None});plt.close(fig)
    wh=re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"',path.read_text(encoding='utf-8'))
    return [float(wh[1]),float(wh[2])]


def repair(key):
    if key=='02-05':
        d=json.loads((SOURCE/'heatmap-colors.json').read_text(encoding='utf-8'))
        fig,ax=plt.subplots(figsize=(6.3,4.0))
        for y,row in enumerate(d):
            for x,rgb in enumerate(row):ax.add_patch(Rectangle((x-.5,y-.5),1,1,facecolor=np.array(rgb)/255,edgecolor='none'))
        ax.set_xlim(-.5,11.5);ax.set_ylim(14.5,-.5)
        ax.set_xticks(np.arange(12),range(1,13));ax.set_yticks(np.arange(15),range(2012,2027))
        ax.set_xticks(np.arange(-.5,12,1),minor=True);ax.set_yticks(np.arange(-.5,15,1),minor=True)
        ax.tick_params(which='both',length=0);ax.grid(which='minor',color='white',linewidth=.8)
        ax.set_xlabel('月份',labelpad=7);ax.set_ylabel('年份',labelpad=8)
        ax.add_patch(Rectangle((2.5,7.5),1,1,fill=False,edgecolor='#a64e43',lw=1.5,zorder=6))
        ax.set_title('浅 → 深：缺尾号比例由低到高    灰：未覆盖',loc='left',pad=10,fontsize=9)
        return export(key,fig)
    code=FIXES[key]
    data=json.loads((SOURCE/'chart-data'/f'{code}.json').read_text(encoding='utf-8'))
    if key=='01-13':
        fig,ax=plt.subplots(figsize=(7.1,3.55))
        for trace,color in zip(data[:3],['#a89ab6','#6094a1','#b08445']):
            x=[datetime.fromisoformat(d) for d in trace['x']]
            ax.fill(x,trace['y'],facecolor=color,edgecolor=color,alpha=.52,lw=.6,label=trace['name'])
        ax.axhline(0,color='#87929a',lw=.7);ax.grid(color='#e8ecef',lw=.6)
        ax.xaxis.set_major_locator(mdates.YearLocator(2));ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y'))
        ax.set_ylabel('相对中心（万）');ax.set_xlabel('来源月')
        ax.legend(ncol=3,loc='lower left',bbox_to_anchor=(0,1.015),frameon=False,borderaxespad=0)
    elif key=='02-13':
        fig,ax=plt.subplots(figsize=(7.1,3.8));y=np.arange(len(data[0]['y']));left=np.zeros(len(y))
        for trace,c in zip(data,['#a64e43','#317c87','#695980']):
            ax.barh(y,trace['x'],left=left,color=c,label=trace['name'],height=.64);left+=trace['x']
        ax.set_yticks(y,data[0]['y']);ax.invert_yaxis();ax.set_xlim(0,100);shade(ax)
        ax.set_xlabel('占机场候选边（%）');ax.legend(ncol=3,loc='lower left',bbox_to_anchor=(0,1.015),frameon=False,borderaxespad=0)
    elif key=='04-06':
        fig,ax=plt.subplots(figsize=(7.1,3.5));x=np.arange(21)
        for trace,c in zip(data,COLORS):ax.plot(x,trace['y'],marker='o',ms=2.8,lw=.9,c=c,label=trace['name'])
        ax.set_xticks([0,3,6,9,12,15,18,20],[data[0]['x'][i] for i in [0,3,6,9,12,15,18,20]])
        ax.set_xlim(-.35,20.35);ax.set_yticks([1,1.5,2,2.5,3,3.5,4]);ax.set_ylim(4.14,.86)
        ax.set_ylabel('覆盖名次');ax.set_xlabel('目标月');ax.grid(color='#e8ecef',lw=.6)
        ax.legend(ncol=4,loc='lower left',bbox_to_anchor=(0,1.015),frameon=False,borderaxespad=0)
    elif key=='04-11':
        fig,ax=plt.subplots(figsize=(7.1,3.55));y=np.arange(len(data[0]['y']))
        for trace,c,o in zip(data,['#268393','#95713d','#285a80'],[.24,0,-.24]):
            ax.barh(y+o,trace['x'],color=c,label=trace['name'],height=.205)
        ax.set_yticks(y,data[0]['y']);ax.invert_yaxis();ax.set_xlim(0,104);shade(ax)
        ax.axvline(100,lw=.7,color='#8d9ba4',linestyle='--');ax.set_xlabel('域内相对 MAE（%）')
        handles,labels=ax.get_legend_handles_labels()
        ax.legend(handles[::-1],labels[::-1],ncol=3,loc='lower left',bbox_to_anchor=(0,1.015),frameon=False,borderaxespad=0)
    elif key=='03-19':
        from matplotlib.lines import Line2D
        fig,ax=plt.subplots(figsize=(7.1,3.35));codes=sorted({x for a,b,n in data for x in (a,b)})
        stops=np.linspace(0,np.pi,128); maximum=max(n for a,b,n in data)
        for a,b,n in data:
            x0,x1=codes.index(a),codes.index(b);r=(x1-x0)/2; sign=np.sign(r); color='#285a80' if sign>0 else '#a64e43'
            ax.plot((x0+x1)/2-r*np.cos(stops),sign*.43+r*np.sin(stops),color=color,lw=.6+1.1*n/maximum,alpha=.72)
        ax.scatter(np.arange(len(codes)),[.43]*len(codes),color='#285a80',s=9,zorder=3)
        ax.scatter(np.arange(len(codes)),[-.43]*len(codes),color='#a64e43',s=9,zorder=3)
        for i,k in enumerate(codes):ax.text(i,0,k,ha='center',va='center',fontsize=8)
        ax.set_xlim(-.48,len(codes)-.52);ax.axis('off');ax.margins(y=.04)
        ax.legend(handles=[Line2D([0],[0],color=c,label=t) for c,t in [('#285a80','从左到右'),('#a64e43','从右到左')]],
                  ncol=2,loc='upper center',bbox_to_anchor=(.5,-.025),frameon=False,borderaxespad=0)
    elif key=='04-03':
        fig,ax=plt.subplots(figsize=(7.25,3.45));trace=data[0];y=np.arange(len(trace['r']))
        for pos,(z,label,stats) in enumerate(zip(trace['r'],trace['text'],trace['customdata'])):
            lo,hi,n=stats; color='#a64e43' if label.endswith('不利') else '#268393'
            ax.errorbar(z,pos,xerr=[[z-lo],[hi-z]],fmt='o',ms=4.8,c=color,ecolor='#77848d',elinewidth=.85,capsize=2.7)
            ax.text(40.65,pos,f'{n:,.0f}',va='center',ha='left',fontsize=8.5)
        ax.set_xlim(31.95,42.15);ax.set_xticks(np.arange(32,41));ax.set_ylim(len(y)-.45,-.66)
        ax.text(40.65,-.45,'样本量',fontsize=8.5,ha='left',va='center',color='#556571')
        ax.set_yticks(y,[f.replace('<br>',' · ') for f in trace['text']]);ax.tick_params(axis='y',length=0,pad=8)
        ax.set_xlabel('同机减异机率差（百分点）');shade(ax)
    elif key=='04-16':
        fig,ax=plt.subplots(figsize=(6.55,3.28));trace=data[0];z=np.array(trace['z']); norm=matplotlib.colors.Normalize(vmin=0,vmax=16.5)
        cmap=matplotlib.colormaps['Blues']; quad=ax.pcolormesh(np.arange(5),np.arange(4),z,cmap=cmap,norm=norm,edgecolors='white',linewidth=.65)
        for j,row in enumerate(z):
            for i,v in enumerate(row):ax.text(i+.5,j+.5,f'{v:.2f}',ha='center',va='center',color='white' if v>9.7 else '#1a3041')
        ax.set_xticks(np.arange(4)+.5,[f'{v:.2f}' for v in trace['x']]);ax.set_yticks(np.arange(3)+.5,trace['y'])
        ax.set_xlabel('代理效率');ax.set_ylabel('预算（分钟／百边）');ax.tick_params(length=0,pad=6)
        bar=fig.colorbar(quad,ax=ax,pad=.035);bar.solids.set_rasterized(False);bar.set_label('风险减均匀（代理分钟／百实际投入分钟）',fontsize=8)
    return export(key,fig)


def main():
    init(); sizes={key:repair(key) for key in FIXES}
    for i in range(1,5):
        p=SOURCE/f'{i:02}.json'; d=json.loads(p.read_text(encoding='utf-8'))
        for f in d['body']:
            if f.get('id') in sizes: f['width'],f['height']=sizes[f['id']]
            if f.get('id')=='02-02':
                f['caption']='航段事实投影的字段类型构成。字符16项、数值16项、日期1项。按存储类型归类，不按行数加权。数值型HHMM仍是当地时钟字段，须结合机场时区解释。'
            if f.get('id')=='02-03':
                f['caption']='同机重建字段缺失的月度序列。缺尾号峰值在2020-04（28.881%），异常时钟峰值在2012-07（0.000183%），缺到港延误峰值在2018-05（0.057%），缺机场编号在观测期内为0。各项须按列复核。'
        p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__': main()



