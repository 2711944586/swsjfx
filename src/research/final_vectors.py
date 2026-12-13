"""Export true SVG for the study-only plots not present in the new course artwork."""
from base64 import b64decode
from io import BytesIO
from urllib.parse import unquote
import re
import shutil
import xml.etree.ElementTree as ET

from PIL import Image

SVG='http://www.w3.org/2000/svg'
XLINK='http://www.w3.org/1999/xlink'
ET.register_namespace('',SVG)
ET.register_namespace('xlink',XLINK)
TAG=lambda t: f'{{{SVG}}}{t}'


def vector_cells(raw, *, max_raster=600):
    root=ET.fromstring(raw)
    for parent in list(root.iter()):
        for i,node in enumerate(list(parent)):
            if node.tag!=TAG('image'): continue
            uri=node.get(f'{{{XLINK}}}href',node.get('href',''))
            if not uri.startswith('data:image/png;base64,'):
                raise ValueError('Non-heatmap image in study SVG')
            im=Image.open(BytesIO(b64decode(uri.split(',',1)[1]))).convert('RGBA')
            w,h=im.size
            if max(w,h)>max_raster: raise ValueError(f'Unexpected image resolution {(w,h)}')
            def length(value):
                match=re.fullmatch(r'([0-9.]+)(?:px)?',value.strip())
                if not match:raise ValueError(f'Unsupported SVG image length {value!r}')
                return float(match.group(1))
            scale=(length(node.get('width'))/w,length(node.get('height'))/h)
            group=ET.Element(TAG('g'),{k:v for k,v in node.attrib.items() if k not in ('x','y','width','height','preserveAspectRatio','style','href',f'{{{XLINK}}}href','transform')})
            group.set('transform', f"{node.get('transform','')} translate({node.get('x','0')} {node.get('y','0')}) scale({scale[0]:.10g} {scale[1]:.10g})".strip())
            group.set('shape-rendering','crispEdges')
            pixels=im.load(); active={}
            def emit(key,y0,y1):
                x0,x1,color=key
                attrs=dict(x=str(x0),y=str(y0),width=str(x1-x0),height=str(y1-y0),fill='#%02x%02x%02x'%color[:3])
                if color[3]<255: attrs['fill-opacity']=f'{color[3]/255:.5f}'
                ET.SubElement(group,TAG('rect'),attrs)
            for y in range(h):
                runs=set();x=0
                while x<w:
                    color=pixels[x,y];end=x+1
                    while end<w and pixels[end,y]==color:end+=1
                    if color[3]:runs.add((x,end,color))
                    x=end
                for key,y0 in tuple(active.items()):
                    if key not in runs:
                        emit(key,y0,y);del active[key]
                for key in runs:
                    active.setdefault(key,y)
            for key,y0 in active.items():emit(key,y0,h)
            parent.remove(node);parent.insert(i,group)
    if list(root.iter(TAG('image'))):raise ValueError('Study SVG contains raster images')
    # Plotly uses XHTML MathJax nodes via foreignObject only if math labels are in use.
    if list(root.iter(TAG('foreignObject'))):raise ValueError('Unexpected HTML in study SVG')
    return ET.tostring(root,encoding='utf-8')


def export(atlas, matches, ids, dest):
    from playwright.sync_api import sync_playwright
    from .edition import BUILD, LIB, WIDTH, compact, theme, column_width, json_text, write
    import json
    out=BUILD/'vector-export';out.mkdir(parents=True,exist_ok=True);dest.mkdir(parents=True,exist_ok=True)
    shell=out/'export.html';write(shell,'<!doctype html><meta charset="utf-8"><div id="plot"></div><script src="plotly.min.js"></script>')
    shutil.copyfile(LIB,out/'plotly.min.js')
    with sync_playwright() as pw, pw.chromium.launch() as browser:
        page=browser.new_page(viewport={'width':WIDTH,'height':650});page.goto(shell.as_uri(),wait_until='load')
        for fid in ids:
            p=atlas[fid];variants=[(fid,WIDTH,p.height,*theme(p))]
            if column_width(p):
                d,l,h=compact(p);variants.append((fid+'-column',310,h,d,l))
            for name,w,h,data,layout in variants:
                uri=page.evaluate('''async ({data,layout,w,h})=>{
                    const node=document.getElementById('plot'); Plotly.purge(node);
                    data.forEach(t=>{if(t.type==='scattergl')t.type='scatter';
                        if(t.type==='heatmap')t.zsmooth=false;});
                    await Plotly.newPlot(node,data,{...layout,width:w,height:h,autosize:false,
                        uniformtext:{minsize:15,mode:'hide'}},{staticPlot:true,displayModeBar:false});
                    await document.fonts.ready;
                    return Plotly.toImage(node,{format:'svg',width:w,height:h});
                }''',json.loads(json_text(dict(data=data,layout=layout,w=w,h=h))))
                raw=unquote(uri.split(',',1)[1]); (dest/(name+'.svg')).write_bytes(vector_cells(raw))
            print('Study SVG',fid,flush=True)
