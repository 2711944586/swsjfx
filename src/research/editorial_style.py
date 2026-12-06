"""Ink-and-paper design tokens and point-size-preserving print presets."""

from copy import deepcopy
import re

from .editorial_charts import INK, INKS, MONO, PAPER, RULELINE

PRINT_INK=['#245782','#a64e43','#536d8f','#9b6b27','#695688','#317987']
# Assign legacy colors by function. Unmapped colors are left intact; a global
# hue conversion would collapse independent categories and dirty light ramps.
TOKENS = dict(zip(INKS,PRINT_INK))
TOKENS.update(dict(zip(['#2668db','#d84f53','#007da8','#8056be','#a56500','#516986'],
                       [PRINT_INK[i] for i in (0,1,5,4,3,2)])))
TOKENS.update({
    '#f0f6ff':'#f1f6fc','#b4d5fe':'#c3d9ef','#568af3':'#719bc7','#253ba0':'#173e69',
    '#fff6e2':'#fdf2ed','#ffc772':'#ebc4b4','#f18167':'#cf886f','#ac316a':'#963f43',
    '#f3f1e9':'#f1f6fc','#cbd7d6':'#c3d9ef','#819fa5':'#719bc7','#3e5b64':'#173e69',
    '#f5f1e8':'#f1f6fc','#cbd4ce':'#c3d9ef','#7f9b9b':'#719bc7','#335361':'#173e69',
    '#f8f3e8':'#fdf2ed','#ded1b1':'#ebc4b4','#b48970':'#cf886f','#744941':'#963f43',
    '#f6efe3':'#fdf2ed','#d8c6a9':'#ebc4b4','#b28b75':'#cf886f','#704d49':'#963f43',
    '#192a42':'#182235','#e1e8f3':'#e3eaf3','#edf4ff':'#edf4fc','#f7f8fc':'#f8fafd',
    '#17263c':'#182235','#dce9ff':'#e1edfb','#f8dddf':'#f6dfd8',
    '#edece5':'#eff4fa','#f6f3eb':'#f8fafd','#dde5e2':'#e1edfb','#e9ddd3':'#f6dfd8',
    PAPER:'#f7f9fc',RULELINE:'#dae3ee',INK:'#202936','#53635a':'#317987',
})
COLOR = re.compile(r'^#[a-fA-F0-9]{6}$|^rgba?\(.*\)$')
FIGURE_FONT = 'Times New Roman, SimSun, Songti SC, Noto Serif CJK SC, serif'


def ink(value):
    if not isinstance(value,str) or not COLOR.fullmatch(value):return value
    v=value.lower()
    if v in TOKENS:return TOKENS[v]
    if not v.startswith('rgb'):return value
    parts=v[v.index('(')+1:-1].split(',')
    try:key='#'+''.join(f'{round(float(c)):02x}' for c in parts[:3])
    except ValueError:return value
    if key not in TOKENS:return value
    t=TOKENS[key]
    return 'rgba('+','.join(str(int(t[i:i+2],16)) for i in (1,3,5))+','+(parts[3] if len(parts)==4 else '1')+')'


def recolor(obj):
    if isinstance(obj,dict):return {k:recolor(v) if k not in ('meta','customdata','text','hovertemplate','x','y','z','theta','r') else v for k,v in obj.items()}
    if isinstance(obj,(list,tuple)):return [recolor(c) for c in obj]
    return ink(obj)


def theme(p):
    data=recolor(p.data); layout=recolor(p.layout)
    layout['font'].update(family=FIGURE_FONT,color='#202936')
    layout.update(colorway=PRINT_INK,paper_bgcolor='white')
    if p.ident in ('E10','M03'):
        polar_above(layout,p.ident,.81)
    for name,value in layout.items():
        if re.fullmatch(r'[xy]axis[0-9]*',name):
            value['gridcolor']='#e7ecf2'
            if value.get('zerolinecolor')!='#252925':value['zerolinecolor']='#a3a6ae'
    if p.ident=='E06':layout['margin'].update(l=72,r=72,t=58,b=55)
    if p.ident=='E03':
        layout_arc(data,layout)
    if p.ident=='P06':
        for trace_,color in zip(data,('#245782','#a64e43')):
            trace_['marker'].update(color=color,line=dict(color=color,width=1.1))
    for k,t in enumerate(data):
        if t.get('meta',{}).get('displayOnly'):continue
        l=t.get('line',{})
        if t.get('type')=='scatter' and l.get('width',0)>1 and 'lines' in t.get('mode','') and 'dash' not in l and t.get('showlegend') is not False and not t.get('fill'):
            l['dash']=['solid','dash','dot','dashdot'][k%4]
    return data,layout


def layout_arc(data,layout):
    nodes=data[-1];xs=nodes['x'];labels=nodes['text'];nodes.update(mode='markers',y=[0]*len(xs))
    layout['annotations']=[]
    ymin=min(y for series in data[:-1] for y in series['y']);ymax=max(y for series in data[:-1] for y in series['y'])
    layout['yaxis']['range']=[ymin-.2,ymax+.25]
    for i,(label,x) in enumerate(zip(labels,xs)):
        layout['annotations'].append(dict(x=x,y=0,yref='paper',yshift=-8-13*(i%2),yanchor='top',
            text=label,showarrow=False,font=dict(size=15),captureevents=False))
    layout['margin']=dict(l=8,r=8,t=8,b=48)


def polar_above(layout, ident, ceiling):
    layout['polar']['domain']=dict(x=[.03,.96],y=[0,ceiling])
    layout['margin'].update(t=21,b=27)
    layout['legend'].update(x=.5,xanchor='center',y=1.04,yanchor='top')
    if ident=='M03':
        layout['polar']['radialaxis'].update(tickmode='array',tickvals=[.5],ticktext=['0.50'])


def compact(p):
    """Use a genuine column composition, with fewer ticks rather than miniature text."""
    data,layout=theme(p); k=p.ident
    layout['font']['size']=15
    layout['margin']={'l':45,'r':15,'t':38,'b':44}
    layout['legend'].update(font={'size':15},y=1.02,tracegroupgap=2)
    h=max(229,min(300,int(p.height*.76)))
    shownkeys=[t for t in data if t.get('name') and t.get('showlegend') is not False]
    if len(shownkeys)>4:layout['legend'].update(entrywidthmode='fraction',entrywidth=.49)
    for key,v in layout.items():
        if re.fullmatch('[xy]axis[0-9]*',key):
            v['tickfont']={'size':15};v['automargin']=True
            if 'tickvals' not in v and 'dtick' not in v:v['nticks']=4 if key.startswith('x') else 5
            if v.get('type')=='date' or any(t.get('xaxis','x')==key.replace('axis','') and any(isinstance(x,str) and re.match(r'^20\d\d-\d\d',x) for x in t.get('x',[])[:2]) for t in data):
                if key.startswith('x'):v.update(nticks=4,tickformat='%y.%m' if k in ('P28','P29','M01','M06','M07','P07') else '%Y')
            if isinstance(v.get('title'),dict):v['title'].update(standoff=4)
    for t in data:
        bar=t.get('colorbar') or (t['marker'].get('colorbar') if isinstance(t.get('marker'),dict) else None)
        if bar:
            bar.update(thickness=8,len=.72,tickfont={'size':15},nticks=3)
            if isinstance(bar.get('title'),dict):bar['title']['font']={'size':15}
        if t['type']=='bar':t['cliponaxis']=False
        if t['type']=='sankey':
            t['node'].update(pad=15,thickness=12);t['textfont']['size']=15
            layout['margin']=dict(l=5,r=12,t=15,b=15);h=248
    if k in ('P01','P21','E04'):
        layout['margin']=dict(l=3,r=3,t=4,b=4)
        h=int(p.height)
    if k=='P06':
        h=421
        layout['margin']=dict(l=50,r=11,t=49,b=39)
        layout['legend'].update(y=1.02)
        for t in data:t['marker']['size']=[s*.58 for s in t['marker']['size']]
    if k=='P34':
        h=409
        layout['margin']=dict(l=43,r=14,t=8,b=46)
        layout['xaxis']['title']['text']='代理分钟／百投入分钟'

    if k=='P22':
        clean=[]
        for ann in layout['annotations']:
            if ann['y']>1:continue
            v=ann.copy()
            if v['y']<0:v.update(y=v['y']*1.24,text=v['text'].replace(' 分钟',''))
            if not v['text'].endswith('%') or (v['x']<.62 and .15<v['y']<.65) or v.get('textangle'):clean.append(v)
        layout['annotations']=clean
    if k=='P27':
        layout['margin']=dict(l=30,r=30,t=31,b=29)
        layout['polar']['radialaxis'].update(tickmode='array',tickvals=[0,20,40],ticktext=['0','20','40'])
        angular=layout['polar']['angularaxis']
        angular['ticktext']=[str(i+1) for i in range(len(angular['tickvals']))]
    if k=='A02':
        layout['xaxis'].update(tickmode='array',tickvals=[10,20,40,60],ticktext=['10','20','40','60'])
        layout['yaxis'].update(tickmode='array',tickvals=[100,200,500,1000],ticktext=['100','200','500','1,000'])
    if k in ('P06','B03'):
        layout['xaxis'].update(tickmode='array',tickvals=[1,3,5,7,9,12],ticktext=['1','3','5','7','9','12'],tickangle=0)
    if k=='P07':
        layout['margin']['l']=65
        for i,label in [('', '原值（%）'),('2','季节（点）'),('3','剩余（点）')]:layout['yaxis'+i]['title']['text']=label
    if k=='E03':
        layout_arc(data,layout)
        h=234
    if k=='P13':
        layout['margin'].update(l=5,r=5,t=30,b=16)
        for idx,t in enumerate(data):
            t.update(textinfo='none',showlegend=False,domain=dict(x=[.03,.47] if idx==0 else [.53,.97],y=[.28,.97]))
            seq=sorted(zip(t['values'],t['labels']),reverse=True)
            measure=sum(t['values'])
            short={'前序飞机晚到':'前序晚到','承运人原因':'承运人'}
            lab=[f'{short.get(name,name)} {100*v/measure:.0f}%' for v,name in seq[:2]]
            layout['annotations'][idx].update(x=.25+.50*idx,y=.29,xanchor='center',yanchor='top',text=('原因分钟' if idx==0 else '取消记录')+'<br>'+'<br>'.join(lab),font=dict(size=15),align='center')
    if k=='P15':
        layout['margin']['l']=56;layout['xaxis']['title']['text']='有效到港（万）· 对数'
        layout['xaxis'].update(tickmode='array',tickvals=[1,5,20,100],ticktext=['1','5','20','100'])
    if k=='P30':layout['xaxis']['title']['text']='覆盖增量（点）'
    if k=='P41':layout['xaxis']['title']['text']='OPSNET（次／千次运行）'
    if k in ('E10','M03','E11'):
        radial=layout['polar']['radialaxis']; radial.update(tickangle=0,angle=0)
        if k=='E10':
            radial.update(tickvals=[10,30],ticktext=['10%','30%'])
            polar_above(layout,k,.74)
        if k=='M03':polar_above(layout,k,.65)
        if k=='E11':radial.update(tickvals=[20**.5,40**.5],ticktext=['20%','40%'])
    if k in ('P03','B06'):
        data[0]['node']['label']=[dict(P03={'缺到港延误':'缺延误'},B06={'候选边':'候选','其他观测':'其他','未匹配':'缺测','已配异机':'已配','未配异机':'未配'})[k].get(v,v) for v in data[0]['node']['label']]
    if k in ('P16','E08'):
        layout['xaxis']['tickangle']=-30
    if k=='P38':
        layout['legend'].update(entrywidthmode='fraction',entrywidth=.49)
        for t in data:
            t['name']=t['name'].replace('版独有键','独有')
    if k=='P09':
        layout['margin']=dict(l=43,r=8,t=6,b=36)
        layout['xaxis']['title']['text']='相对同星期的差（点）'
    if k=='S10':
        layout['margin']=dict(l=0,r=0,t=1,b=1)
    if k=='S06':
        marker=data[0]['marker'];marker['sizeref'] *= (44/20)**2
        marker.update(line=dict(color='white',width=.65),opacity=.86)
    if k.startswith('D'):
        h=dict(D05=290,D07=267,D09=256,D11=277,D12=278,D14=267,D18=313,D19=278).get(k,265)
        layout['margin'].update(l=47,r=14,t=60 if k=='D18' else 43,b=47)
        if k in ('D05','D09'):layout['margin']['l']=73
        if k in ('D06','D10'):layout['legend']['entrywidth']=.48
        if k=='D10':layout['margin']['t']=62
        if k=='D18':layout['legend'].update(entrywidth=.49,y=1.16);layout['margin']['t']=90
        if k in ('D07','D19'):layout['xaxis']['tickformat']='%y.%m'
        if k=='D11':layout['legend']['entrywidth']=.31
        if k in ('D12','D14'):layout['margin']=dict(l=8,r=14,t=10,b=10)
        if k=='D09':layout['coloraxis']['colorbar'].update(tickfont=dict(size=15),nticks=3)
    if k=='E06':layout['margin'].update(l=51,r=51,t=43,b=52)
    if k=='E11':layout['margin']=dict(l=48,r=48,t=34,b=36)
    if k=='M04':layout['margin']=dict(l=0,r=12,t=9,b=8)
    h={'P27':242,'A06':210,'A01':228,'P13':270,'E08':270,'E10':249,'M03':249,'P33':266,
       'P07':335,'P09':460,'P12':295,'P16':318,'P18':352,'P25':258,'P26':350,'P29':272,'P30':325,
       'P40':346,'P42':365,'P43':338,'S06':310,'S07':301,'M02':297,'M04':259,'M05':264,'S10':300}.get(k,h)
    return data,layout,h
