"""Build the coordinated five-report edition and the offline chart workbench."""

import argparse
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
from urllib.request import urlopen

import fitz
import plotly
from plotly.utils import PlotlyJSONEncoder

from src.project_paths import BUILD as PROJECT_BUILD, PUBLICATION, REPORT_NAMES, REPORTS
from src.report_cover import TEAM
from .common import AUDIT, OUTPUT, ROOT, dump, fingerprint, load, relative
from .edition_findings import findings
from .edition_narrative import FEATURE_READING, OVERVIEW, PLATE_READING, TABLE_READING, chapter_argument
from .edition_content import FINAL_INSERTS, report_content
from .edition_argument import READING, bridge, counts as bridge_counts
from .dense_plates import LAB as DENSE_LAB, FINAL as DENSE_FINAL, build_dense
from .edition_workpapers import supplement
from .edition_synthesis import INTEGRATION, REPRINTS
from .edition_extra import build_atlas
from .editorial_charts import CHAPTER_EXTRA, FINAL_EXTRA, editorialize
from .editorial_style import theme, compact
from .journal_layout import column_width
from .journal_plates import build_plates
from .review_plates import build_review_plates
from .report_charts import add_to_catalog, build_report_charts, final_destinations, lab
from .editorial_expansion import check_prose, prose, BASELINE_CJK
from .editorial_text import chapter_notes, comparison_tables, supporting_reading, weather_estimates
from .editorial_appendix import compact_tables
from .final_report import appendix_tables, body_tables, command, declarations, source_path, table
from .publication import references, tex

BUILD = OUTPUT / 'editorial'
INSERTS = {k:[*v,*FINAL_EXTRA.get(k,[])] for k,v in FINAL_INSERTS.items()}
INSERTS.update({k:v for k,v in FINAL_EXTRA.items() if k not in INSERTS})
# Keep a dedicated processing line drawing and the budget diagnostics in their primary reports.
INSERTS = {k:[i for i in v if i not in {'E04','M04','M06','B01'}] for k,v in INSERTS.items()}
INSERTS['P08']=['E11','S04']  # read the daily cycle before the full weekday-hour surface
for anchor, plates in DENSE_FINAL.items():
    INSERTS.setdefault(anchor, []).extend(plates)
CROSS_REF = {
    1: {'P02','P40'},
    2: {'P03','P21'},
    3: {'P05','P06','P07','P08','P09','P11','P15','P17','P18','P19','P20','P44','S01','S06'},
    4: {'P23','P25','P35','P36','P37','M07','P30','P31','P34'},
}
WORKBENCH = PROJECT_BUILD / 'workbench'
SHORT = ('数据采集','预处理','统计分析','数据挖掘','期末研究')
BASE = '航班延误与周转缓冲'
WIDTH = 650
PHOTO_ASSETS=tuple(f'{key}-aerial.jpg' for key in ('ord','dfw','den','den84','bos','lax','sea','atl'))
PLATE_ASSETS=tuple(name.replace('-aerial.jpg','-plate.webp') for name in PHOTO_ASSETS)
LIB = Path(plotly.__file__).parent/'package_data'/'plotly.min.js'
PLOTLY_BASIC_VERSION = '2.35.2'
PLOTLY_BASIC_SHA256 = '7beec679291a9f3297848cd8f8b535897fb510fc59218a3b7aee04373804ccda'
THREE_VERSION = '0.160.1'
CANONICAL_KIND = {
    '证据流程':'流程图','分支流程':'流程图','有向冲积图':'桑基图','标注热图':'热图',
    '发散热图':'热图','共享色标矩阵':'热图','标注转移矩阵':'热图','审计热图':'热图',
    '响应矩阵':'热图','相关矩阵':'热图','起讫矩阵':'热图','双环构成图':'环形构成图',
    '点区间响应图':'区间图','分组森林图':'森林图','极差点图':'区间图',
    '三点哑铃':'哑铃图','多维气泡图':'气泡图','双对数散点':'散点图','一致性散点':'散点图',
    '三变量散点':'散点图','散点与分组中心':'散点图','残差点图':'残差序列','滚动分位带':'分位带',
    '分组箱线图':'箱线图','剂量响应图':'点线图','分位剖面':'点线图','指数基准图':'点线图',
    '时间小多图':'时间序列','事件研究图':'时间序列','分解图':'时间序列','力导向社区图':'网络图',
    '空间网络图':'网络图','权衡坐标图':'连接散点轨迹',
    '正态概率图':'分位对分位图',
    '有序正负差值条':'发散差值条','数量级频谱':'分组计数条','变宽月份带':'变宽色阶条带',
    '镜像偏差簇':'分组差值条','校准残差齿谱':'零基准脉冲图','比率参考等值网':'散点图',
    '经验累积分布':'经验累积阶梯','生存阶梯图':'经验累积阶梯',
}


def json_text(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':'),cls=PlotlyJSONEncoder).replace('<','\\u003c')


def write(path,text):
    path.write_text(text+'\n',encoding='utf-8')


def src_path(name):
    return AUDIT/(name[1:]+'.json') if name.startswith('@') else source_path(name)


def lab_table(n):
    blocks=dict(body_tables())
    keys={1:['Crosswalk'],2:['States','TurnContracts'],3:['Recent','TailThresholds','AirportTop'],
          4:['TurnMain','Domains','Classification','ReplayMain']}[n]
    return '\n'.join(blocks[k] for k in keys)


def surface_table(p):
    if p.ident not in {'S04','M04'}:
        return ''
    t=p.data[0]
    if p.ident=='S04':
        slots=[6,12,18]
        indices=[t['x'].index(h) for h in slots]
        return table('到港风险热图的三个时点',['星期',*(f'{h:02} 时' for h in slots)],
                     [(name,*(f'{row[i]:.2f}' for i in indices)) for name,row in zip(t['y'],t['z'])],
                     '单位：有效正常到港的晚到比例（%）；小时为当地计划起飞时刻。')
    return table('风险配置减均匀配置：实际回放网格',['预算',*(f'{x:.2f}' for x in t['x'])],
                 [(y,*(f'{v:.2f}' for v in row)) for y,row in zip(t['y'],t['z'])],
                 '行：分钟／百合格边；列：代理效率；格值：代理分钟／百实际投入分钟。')


def catalog(atlas):
    content=report_content(); docs={}; ids={}
    for n,(title,subtitle,summary,chapters) in list(content.items()):
        extra={k:[*CHAPTER_EXTRA[n].get(k,[]),*DENSE_LAB[n].get(k,[])]
               for k in CHAPTER_EXTRA[n].keys()|DENSE_LAB[n].keys()}
        chapters=[(t,b,' '.join(j for i in figs.split() for j in [i,*extra.get(i,[])])) for t,b,figs in chapters]
        content[n]=(title,subtitle,summary,chapters)
        ids[n]=[i for _,_,list_ in chapters for i in list_.split() if i not in CROSS_REF[n]]
        docs[n]={'title':title,'subtitle':subtitle,'summary':summary,
                 'chapters':[{'title':t,'ids':s.split(), **chapter_argument(n,i)} for i,(t,_,s) in enumerate(chapters)]}
    body=(PUBLICATION/'final-study-body.tex').read_text(encoding='utf-8')
    docs[5]={'title':BASE,'subtitle':'时空异质性、风险排序与等预算回放',
             'summary':'延误分钟在哪里聚集，同机前后序比异机对照多出的关联有多大，事前排序能否把它变成有限名额和等分钟预算下的决策差异？各章逐一更换观察单位，比较仍在共同支持中的对象。','chapters':[]}
    ids[5]=[]
    for part in re.split(r'(?=\\chapter\{)',body):
        match=re.match(r'\\chapter\{([^}]+)\}',part)
        if not match:continue
        group=[]
        for fid in re.findall(r'\\PlatePage\{(P\d+)\}',part):group.extend([fid,*INSERTS.get(fid,[]),*REPRINTS.get(fid,())])
        if group:
            ids[5].extend(group)
            refs={'P04':['E04','B01'],'P35':['M04'],'P36':['M06']}
            web=[k for fid in group for k in [fid,*refs.get(fid,[])]]
        elif match[1].startswith('综合结论'):
            web=[]
        else:
            continue
        index=len(docs[5]['chapters'])
        heading, paragraphs = INTEGRATION[index]
        docs[5]['chapters'].append({'title':match[1],'ids':web, **chapter_argument(5,index),
            'synthesis':{'heading':heading,'paragraphs':paragraphs}})
    for doc in docs.values():
        for ch in doc['chapters']:
            if ch['anchor'] and ch['anchor'] not in ch['ids']:
                raise ValueError(f"Reading anchor {ch['anchor']} missing from {ch['title']}")
    if set(atlas)!=set().union(*map(set,ids.values())):
        raise ValueError(f'Unused or undefined chart: {set(atlas)^set().union(*map(set,ids.values()))}')
    return content,docs,ids,body


def chapter_prose(n, i):
    entry=chapter_argument(n,i)
    return '\n'+r'\EvidenceTopic{'+tex(entry['heading'])+'}\n'+r'\par '.join(map(tex,entry['paragraphs']))+r'\par'+'\n'


def section_unit(fid, atlas, analysis='', heading=True, paired=False, parts=False, exhibit=None, study=False):
    p=atlas[fid]
    reading=supporting_reading(fid) if not analysis else ''
    summary=tex(p.text)+(r'\par '+tex(reading) if reading else '')
    title,note=(p.title,p.note) if exhibit is None else (exhibit['caption'].split('。',1)+[''])[:2]
    title=re.sub(r'^图\s*\d+\.\d+\s*', '', title)
    if study:
        note = {
            'P21': '分别比较同机与异机在前序晚到和准点条件下的后序晚起飞率。',
            'P30': '每月取前10%，比较梯度提升与历史班量排序的覆盖差。点表示逐月实际差值，曲线按组内最大密度归一。',
            'P40': '2024年共同机场。按年度登机人次和累计晚到分钟分别排序。',
            'M07': '月度容量块数除以请求的块数。点为中位数，线段连接最小值和最大值。',
            'M05': '红点标示实际回放的预算与效率组合，色块和等值线显示相邻格点之间的变化方向。',
        }.get(fid, note)
    if study and fid == 'P27':
        note = '半径表示同机减异机的率差，单位为百分点。组号 1–6 对应三种来源质量层下的不利及其他已观测天气。区间和样本量列于附录。'
    if exhibit is not None and fid == 'S10':
        note = ('内圈区分吞吐量排名前七的机场与其余机场，外圈列出前七位。'
                '2025 年，前七位机场合计占旅客吞吐量的 30.5%，其余 261 个机场合计占 69.5%。')
    if exhibit is not None and fid=='P22':
        from .final_refined_art import mosaic_counts
        rows=mosaic_counts(p); totals=[sum(row) for row in rows]
        marginal='、'.join(f'{100*n/sum(totals):.1f}%' for n in totals)
        severe='、'.join(f'{100*row[2]/n:.1f}%' for row,n in zip(rows,totals))
        note=f'列宽为前序档的边数份额，每列高度为后序条件分布，面积为联合份额。前序三档依次占{marginal}；各档后序至少60分钟的比例分别为{severe}。'
    arguments='{'+fid+'}{'+tex(title)+'}{'+tex(note)+'}'
    header=(r'\section{'+tex(title)+'}') if heading and analysis else ''
    commentary=analysis or summary
    if fid == 'S10' and exhibit is not None:
        # The caption retains the whole distribution, so a repeated sentence
        # cannot be orphaned at the end of the chapter.
        commentary = ''
    if fid=='M02' and not paired:commentary=tex('零线两侧的偏差宽窄与名额覆盖衡量不同的误差。')
    from .final_study import study_column, READING
    if not analysis and fid in READING:
        commentary=tex(READING[fid])
    narrow=study_column(p,exhibit)
    chart=(r'\ColumnChart' if narrow else r'\Chart')+arguments
    if parts:
        return chart,commentary
    if paired:
        layout=(r'\StudyEvidencePair' if study else r'\EvidencePair') if narrow else r'\EvidenceBrief' if exhibit is not None and len(commentary)<90 and r'\par' not in commentary else r'\EvidenceSplit'
        row=layout+'{'+header+'}{'+chart+'}{'+commentary+'}'
    elif narrow:
        row=header+'\n'+chart+'\n'+commentary+r'\par'
    else:
        row=r'\StudyWide{\EvidenceWide{'+header+'}{'+chart+'}{'+commentary+'}}'
    supporting={'B06':lambda:comparison_tables(2)}
    table_extra=surface_table(p)
    if exhibit is not None and fid=='S04':
        table_extra=table_extra.replace('到港风险曲面的三个时点','到港风险热图的三个时点')
    if exhibit is not None and fid=='P35':
        other=p.data[1]
        table_extra+=table('同一回放网格：风险规则相对按量规则',
            ['预算',*(f'{x:.2f}' for x in other['x'])],
            [(y,*(f'{v:.2f}' for v in row)) for y,row in zip(other['y'],other['z'])],
            '行：分钟／百合格边；列：代理效率；格值：代理分钟／百实际投入分钟。保持原分析的第二个参照，不与风险减均匀相加。')
    table_extra=(supporting[fid]() if fid in supporting else '')+table_extra
    return row+(r'\StudyWide{'+table_extra+'}' if table_extra else '')


def final_body(body,atlas):
    from .final_study import REPLACE, plates, turn_on_layout
    publication_plates={f['id']:f for f in plates()}
    exhibits={fid:publication_plates[key] for fid,key in REPLACE.items()}
    reading={key: value for key, value in PLATE_READING.items() if key not in {'P07', 'P13'}}
    reading['P33']=reading['P33'].replace('热图本身','相对误差图')
    for m in reversed(list(re.finditer(r'^\\PlatePage\{(P\d+)\}',body,re.M))):
        fid=m[1]; position=m.end(); args=[]
        for _ in range(2):
            if body[position]!='{':raise ValueError(f'Missing figure argument: {fid}')
            depth=0
            for token in re.finditer(r'\\[{}]|[{}]',body[position:]):
                depth+=1 if token[0]=='{' else -1 if token[0]=='}' else 0
                if not depth:
                    args.append(body[position+1:position+token.start()]);position+=token.end();break
            else:raise ValueError(f'Unclosed figure argument: {fid}')
        rows=[]
        # The handwritten lead introduces the comparison before the figure.
        # Keep methods and numerical interpretation with the following text.
        detail=args[1].strip()
        if fid in reading:detail+=r'\par '+tex(reading[fid])
        chart,interpretation=section_unit(fid,atlas,detail,heading=False,parts=True,
                                          exhibit=exhibits.get(fid),study=True)
        plate=exhibits.get(fid)
        heading_title=(plate['caption'].partition('。')[0] if plate else atlas[fid].title)
        heading_title=re.sub(r'^图\s*\d+\.\d+\s*','',heading_title)
        heading=r'\section{'+tex(heading_title)+'}'
        rows.append(r'\StudyEvidencePair{'+heading+r'\par '+args[0]+'}{'+chart+'}{'+interpretation+'}')
        if fid=='P02':rows.append(r'\StudyWide{'+comparison_tables(1)+'}')
        for extra in INSERTS.get(fid,[]):
            chart,interpretation=section_unit(extra,atlas,heading=False,parts=True,
                                               exhibit=exhibits.get(extra),study=True)
            rows.append(r'\StudyEvidencePair{}{'+chart+'}{'+interpretation+'}')
        for added in REPRINTS.get(fid,()):
            chart,interpretation=section_unit(added,atlas,heading=False,parts=True,
                                               exhibit=exhibits.get(added),study=True)
            rows.append(r'\StudyEvidencePair{}{'+chart+'}{'+interpretation+'}')
        body=body[:m.start()]+'\n'.join(rows)+body[position:]
    for n,key in [(1,'EvidenceChain'),(2,'TurnContracts'),(3,'TailThresholds'),(4,'ReplayMain')]:
        anchor=r'\UseTable{'+key+'}'
        notes=r'\BodyCols{'+tex(chapter_notes(n,{1:0,2:2,3:1,4:3}[n]))+'}'
        comparison=r'\StudyWide{'+comparison_tables(n)+'}' if n!=1 else ''
        body=body.replace(anchor,anchor+'\n'+notes+'\n'+comparison,1)
    body=body.replace(r'\UseTable{Features}',r'\UseTable{Features}'+'\n'+r'\SideReading{'+tex(FEATURE_READING)+'}')
    start=body.index(r'\chapter{研究问题')
    body=body.replace(r'\UseTable{Decompose}',r'\UseTable{Decompose}'+ '\n'+r'\BodyCols{'+tex(TABLE_READING)+'}')
    body=body.replace(r'\[k=\lfloor NB/500\rfloor,\qquad \text{投入}=5k.\]',
                      r'\par 也就是先求 $k=\lfloor NB/500\rfloor$，投入 $5k$ 分钟。')
    result=body[start:]
    # The report uses the supplied weekday/hour heatmap, not the old surface.
    result=result.replace('小时曲面三个截点能够帮助复查图形', '按时段热图选取的三个时点可用于复查风险差异')
    result=result.replace('曲面高值', '热图高值')
    result=result.replace(r'\subsection*{', r'\section{')

    return turn_on_layout(body[:start]+re.sub(r'(?m)^}\s*\\BodyCols\{', r'\\par\n',result))


def document_sources(atlas,content,body,snapshot,ids, *, cover_mode="local"):
    ref=references().replace(r'\begin{thebibliography}{9}',r'\begin{thebibliography}{9}\fontsize{11bp}{16bp}\selectfont')
    write(BUILD/'references.tex',ref)
    blocks,metrics=declarations(atlas)
    tables=dict(body_tables())
    write(BUILD/'evidence.tex',blocks+''.join(command('Evidence'+k,v) for k,v in tables.items()))
    workpapers = ('来源归档与跨产品对账','状态、时钟及周转配对','时间、尾部与网络负担','固定名额及容量回放')
    write(BUILD/'appendices.tex',compact_tables(atlas,ids,appendix_tables,
          [tables['Recent'],tables['AirportTop'],weather_estimates()])+'\n'+
          '\n'.join(supplement(n,title) for n,title in enumerate(workpapers,1)))
    study_body=final_body(body,atlas)
    if cover_mode=='public':
        study_body=study_body.replace('study-front.png','study-front.jpg').replace('study-back.png','study-back.jpg')
    write(BUILD/'final-study-body.tex',study_body)
    shutil.copyfile(PUBLICATION/'editorial-study.tex',BUILD/'final-study.tex')
    shared=r'''\input{final-study.tex}
\usepackage{needspace}
\input{evidence.tex}
'''
    from .final_study import install_art
    install_art(BUILD, ids[5], atlas, cover_mode=cover_mode)
    write(BUILD/'05.tex',shared+r'\input{study-art.tex}'+'\n'+r'\input{final-study-body.tex}')
    for n,(title,subtitle,summary,chapters) in content.items():
        label=REPORT_NAMES[n-1].split('-',1)[-1]
        front=[r'\renewcommand{\CoverName}{'+tex(label)+'}',r'\renewcommand{\CoverTitle}{'+tex(title)+'}',
               r'\renewcommand{\CoverSubtitle}{'+tex(subtitle)+'}',r'\renewcommand{\StudyShort}{'+tex(label)+'}',
               
               r'\renewcommand{\CoverEdition}{'+f'{n:02}'+'}',r'\begin{document}',r'\Cover{\StudyTeam}',
               r'\pagenumbering{arabic}\setcounter{page}{2}',r'\chapter*{概览}',
               r'\BodyCols{'+tex(summary)+r'\par '+tex(OVERVIEW[n])+'}',r'\begingroup\let\clearpage\relax\tableofcontents\endgroup']
        for i,(ch,lead,items) in enumerate(chapters):
            front.extend([(r'\ContinuedChapter{' if (n,i) in {(1,1),(1,2),(3,1),(3,2),(3,3),(4,1),(4,2)} else r'\chapter{')+tex(ch)+'}',r'\StartFlow',r'\BodyCols{'+tex(lead)+r'\par '+tex(chapter_notes(n,i))+'}'])
            front.append(findings(n,i)+chapter_prose(n,i))
            printed=[fid for fid in items.split() if fid not in CROSS_REF[n] and not fid.startswith('D')]
            # Keep large plates out of the last, short column fragment.
            in_folio=printed if (n,i)==(3,3) else ([fid for fid in printed if fid=='P27'] if (n,i)==(4,0) else [])
            printed=[fid for fid in printed if fid not in in_folio]
            passages=re.split(r'(?m)(?=^\\EvidenceTopic)',prose(n,i))
            passages=[x for x in passages if x.strip()]
            for k,passage in enumerate(passages):
                front.append(passage)
                for fid in printed[k*len(printed)//len(passages):(k+1)*len(printed)//len(passages)]:
                    if fid=='M06':front.append(r'\vspace{-3pt}')
                    front.append(section_unit(fid,atlas))
            if not passages:front.extend(section_unit(fid,atlas) for fid in printed)
            front.append(r'\StopFlow')
            for k in range(0,len(in_folio),2):
                pair=in_folio[k:k+2]
                if len(pair)==2 and all(column_width(atlas[fid]) for fid in pair):
                    front.append(r'\EvidencePair{}{'+section_unit(pair[0],atlas)+'}{'+section_unit(pair[1],atlas)+'}')
                else:
                    front.extend(section_unit(fid,atlas,paired=True) for fid in pair)
            anchors=[fid for fid in items.split() if fid in DENSE_LAB[n]]
            if anchors:
                front.append(r'\section{分层复核}')
            for fid in anchors:
                passage=bridge(n,fid)
                if passage:front.append(r'\BodyCols{'+passage+'}')
                extra=DENSE_LAB[n][fid]
                for j in range(0,len(extra),2):
                    pair=extra[j:j+2]
                    if len(pair)==2:
                        front.append(r'\EvidencePair{}{'+section_unit(pair[0],atlas)+'}{'+section_unit(pair[1],atlas)+'}')
                    else:front.append(section_unit(pair[0],atlas,paired=True))
        front.append(supplement(n))
        front.extend([(r'\appendix\ContinuedChapter{关键数值与复算口径}' if n==1 else r'\appendix\chapter{关键数值与复算口径}'),lab_table(n),comparison_tables(n) if n!=2 else '',r'\Needspace{52mm}\begingroup\let\clearpage\relax\input{references.tex}\endgroup',r'\end{document}'])
        write(BUILD/f'{n:02}.tex',shared+'\n'.join(front))
    return metrics


def render_charts(atlas, *, only=None):
    from playwright.sync_api import sync_playwright

    out=BUILD/'charts'; out.mkdir(parents=True,exist_ok=True)
    shell=BUILD/'chart-export.html'
    write(shell,'<!doctype html><meta charset="utf-8"><style>html,body{margin:0}#plot{width:100%} @page{margin:0}</style>'
                '<div id="plot"></div><script src="plotly.min.js"></script>')
    shutil.copyfile(LIB,BUILD/'plotly.min.js')
    with sync_playwright() as pw:
        with pw.chromium.launch(headless=True,args=['--use-angle=swiftshader','--enable-unsafe-swiftshader']) as browser:
            page=browser.new_page(viewport={'width':WIDTH,'height':520},device_scale_factor=3)
            page.goto(shell.as_uri(),wait_until='load')
            for ident,p in atlas.items():
                if only and ident not in only:continue
                variants=[(ident,WIDTH,p.height,*theme(p))]
                if column_width(p):
                    d,l,h=compact(p)
                    variants.append((ident+'-column',310,h,d,l))
                for name,width,height,data,layout in variants:
                    page.set_viewport_size({'width':width,'height':height})
                    page.evaluate('''async ({data,layout,w,h})=>{
                      const node=document.getElementById('plot'); Plotly.purge(node);
                      await Plotly.newPlot(node,data,{...layout,width:w,height:h,autosize:false,
                        uniformtext:{minsize:15,mode:'hide'}},{staticPlot:!data.some(t=>t.type==='surface'),displayModeBar:false});
                      await document.fonts.ready;
                      await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
                    }''',json.loads(json_text(dict(data=data,layout=layout,w=width,h=height))))
                    path=out/f'{name}.pdf'
                    if any(t['type']=='surface' for t in data):
                        png=page.locator('#plot').screenshot()
                        with fitz.open() as doc:
                            target=doc.new_page(width=width*.75,height=height*.75)
                            target.insert_image(target.rect,stream=png)
                            doc.save(path,deflate=True)
                    else:
                        page.pdf(path=path,width=f'{width}px',height=f'{height}px',print_background=True,page_ranges='1')
                print(f'Chart {ident}',flush=True)
    if not only or 'P19' in only:shutil.copyfile(out/'P19.pdf',out/'cover.pdf')


def build_pdfs(atlas,ids,metrics):
    qa={}
    for n in ids:
        stem=f'{n:02}'
        for run in range(3):
            proc=subprocess.run(['xelatex','-interaction=nonstopmode','-halt-on-error','-file-line-error',stem+'.tex'],
                                cwd=BUILD,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            (BUILD/f'{stem}-{run+1}.txt').write_bytes(proc.stdout)
            if proc.returncode:raise RuntimeError(proc.stdout.decode('utf-8',errors='replace')[-5500:])
        log=(BUILD/f'{stem}.log').read_text(encoding='utf-8',errors='replace')
        if re.search(r'Overfull \\hbox',log):raise ValueError(f'{stem}: overfull layout; see {relative(BUILD/f"{stem}.log")}')
        qa[stem]=audit_pdf(BUILD/f'{stem}.pdf',ids[n],metrics['SnapshotID'])
        if n<5 and qa[stem]['pages']<25:raise ValueError(f'{stem}: reports 01–04 require at least 25 pages')
        print(stem,qa[stem],flush=True)
    return qa


def audit_pdf(path,ids,snapshot):
    with fitz.open(path) as d:
        jackets=path.stem=='05'
        pages=list(d)[1:-1] if jackets else list(d)
        if snapshot not in ''.join(p.get_text() for p in pages[:4]):raise ValueError(f'{path.stem}: snapshot missing from opening')
        if jackets and any(len(p.get_images(full=True))!=1 or p.get_text().strip() for p in (d[0],d[-1])):
            raise ValueError('Expected single-art front and back covers')
        text='\n'.join(p.get_text() for p in d)
        found=set(re.findall(r'图\s*\d+\.\d+\s+([PABSMED]\d{2})\b',text))
        if set(ids)!=found:raise ValueError(f'{path.stem}: captions differ {set(ids)^found}')
        sparse = [p.number+1 for p in pages if len(p.get_text().strip()) < 65]
        if sparse: raise ValueError(f'{path.stem}: sparse pages {sparse}')
        tiny=[]; outside=[]; counts=[]
        for i,p in enumerate(d,1):
            # SVG-derived charts are separate PDF forms. Check the reading
            # size of body text and captions independently of axis labels.
            if jackets:
                names=[re.escape(name.encode('ascii')) for _,name,parent,_ in p.get_xobjects() if not parent]
                if names:
                    pattern=rb'/(?:'+b'|'.join(names)+rb')\s+Do\b'
                    for xref in p.get_contents():
                        stream=d.xref_stream(xref)
                        checked=re.sub(pattern,b'',stream)
                        if checked!=stream:d.update_stream(xref,checked)
                    p=d.reload_page(p)
            pages=p.get_text('dict',flags=fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_IMAGES)
            for b in pages['blocks']:
                for line_ in b.get('lines',[]):
                    for span in line_['spans']:
                        t=span['text'].strip(); box=fitz.Rect(span['bbox'])
                        if len(t)>1 and not fitz.Rect(-2,-2,p.rect.width+2,p.rect.height+2).contains(box):outside.append((i,t))
                        # Running furniture and figure notes follow the course typography.
                        minimum = 8.4 if jackets and (box.y1 < 58 or box.y0 > 785) else 9.4 if jackets else 10.8
                        if len(t)>1 and span['size']<minimum and not re.fullmatch(r'CM(?:R|MI|SY)\d+',span['font']):
                            tiny.append((i,t,round(span['size'],2)))
            counts.append(len(p.get_text().strip()))
        if outside:raise ValueError((path.stem,outside[:10]))
        if tiny:raise ValueError(f'{path.stem}: non-math text below 10.8 pt: {tiny[:10]}')
        return dict(pages=len(d),figures=len(ids),tables=table_count(path),
                    sparse=[i for i,n in enumerate(counts,1) if n<160],small_spans=tiny[:30],small_span_count=len(tiny),
                    sha256=fingerprint(path))


def table_count(path):
    return sum(r'\@writefile{lot}' in s for s in path.with_suffix('.aux').read_text(encoding='utf-8').splitlines())


def vendor_three(site):
    asset=site/'assets'/'three.min.js'; lic=site/'assets'/'three-LICENSE.txt'
    cached=BUILD/f'three-{THREE_VERSION}.tgz'
    if not cached.exists():
        with urlopen(f'https://registry.npmjs.org/three/-/three-{THREE_VERSION}.tgz',timeout=30) as r:
            cached.write_bytes(r.read())
    with tarfile.open(cached,mode='r:gz') as t:
        asset.write_bytes(t.extractfile('package/build/three.min.js').read())
        lic.write_bytes(t.extractfile('package/LICENSE').read())


def vendor_plotly_basic(site):
    package='plotly.js-basic-dist-min'
    filename=f'{package}-{PLOTLY_BASIC_VERSION}.tgz'
    cached=BUILD/filename
    if cached.exists():
        data=cached.read_bytes()
    else:
        with urlopen(f'https://registry.npmjs.org/{package}/-/{filename}',timeout=30) as response:
            data=response.read()
    if sha256(data).hexdigest()!=PLOTLY_BASIC_SHA256:
        raise ValueError(f'Unexpected checksum for {filename}')
    if not cached.exists():
        cached.write_bytes(data)
    with tarfile.open(fileobj=BytesIO(data),mode='r:gz') as archive:
        for source,target in [('plotly-basic.min.js','plotly-basic.min.js'),('LICENSE','plotly-basic-LICENSE.txt')]:
            (site/'assets'/target).write_bytes(archive.extractfile(f'package/{source}').read())


def build_site(atlas,docs,ids,metrics,site=WORKBENCH, *, public=False):
    site.mkdir(parents=True,exist_ok=True); (site/'charts').mkdir(exist_ok=True); (site/'assets').mkdir(exist_ok=True)
    for file in ('index.html','workbench.html','landing-ambient.mp4','workbench.css','workbench.js','airport.js','surface.js','space-grotesk.woff2','jetbrains-mono.woff2','noto-sans-sc.woff2','noto-serif-sc.woff2','noto-ui-sc.woff2','font-LICENSE.txt',*PHOTO_ASSETS):
        target=site/file if file in ('index.html','workbench.html') else site/'assets'/file
        shutil.copyfile(ROOT/'web'/'edition'/file,target)
    (site/'.nojekyll').touch()
    shutil.copyfile(LIB,site/'assets'/'plotly.min.js'); vendor_three(site); vendor_plotly_basic(site)
    from PIL import Image
    for source,target in zip(PHOTO_ASSETS,PLATE_ASSETS):
        with Image.open(site/'assets'/source) as plate:
            size,quality=(960,74) if source=='ord-aerial.jpg' else (1100,81)
            plate.thumbnail((size,size),Image.Resampling.LANCZOS)
            plate.save(site/'assets'/target,quality=quality,method=5)
    figure_refs=json.loads((ROOT/'web'/'edition'/'report-figures.json').read_text(encoding='utf-8'))
    if not set(figure_refs)<=set(ids[5]) or any(not re.fullmatch(r'figure\.\d+\.\d+',dest) for dest in figure_refs.values()):
        raise ValueError('Invalid final report figure destinations')
    edition=json.loads(json_text(dict(charts=[],reports=docs,figureRefs=figure_refs,
        snapshot=metrics['SnapshotID'],records=metrics['NRecords'],months=metrics['NMonths'],arr15=metrics['ArrRate'])))
    from src.course_site import generate_site, report_metadata, report_paths
    from .final_study import supplement_page_index
    final_pdf, _ = report_paths('05', REPORT_NAMES[-1], public=public)
    if public:
        names = fitz.open(final_pdf)
        try:
            destinations_pdf = names.resolve_names()
            for key, destination in figure_refs.items():
                page_no = destinations_pdf[destination]['page']
                if not re.search(r'图\s*\d+\.\d+\s+'+key+r'\b', names[page_no].get_text()):
                    raise ValueError(f'Final PDF destination differs for {key}: {destination}')
        finally:
            names.close()
    destinations=final_destinations(final_pdf,require_all=False) if final_pdf.is_file() else {}
    if final_pdf.is_file():
        index = supplement_page_index(final_pdf, require_all=public)
        edition['finalSupplements'] = index
        chapters = edition['reports']['5']['chapters']
        listed = {key for chapter in chapters for key in chapter['ids']}
        for key, entry in index['charts'].items():
            if key not in listed:
                chapters[entry['chapter']]['ids'].append(key)
    final_charts = {key for chapter in edition['reports']['5']['chapters'] for key in chapter['ids']}
    additions=build_report_charts()
    from .final_study import READING as chart_reading
    new_rows=[]
    for ident,f in (*atlas.items(),*additions.items()):
        added=ident in additions
        kinds=list(dict.fromkeys(CANONICAL_KIND.get(k,k) for k in f.kinds))
        reports = [lab(ident)] if added else [n for n in ids if n != 5 and ident in ids[n]]
        if ident in final_charts or ident in destinations:
            reports.append(5)
        rows=new_rows if added else edition['charts']
        rows.append(dict(id=ident,title=f.title,kinds=kinds,encoding=f.kinds,sources=f.sources,
                         note=f.note,text=chart_reading.get(ident,f.text),argument={n:r[ident] for n,r in READING.items() if ident in r},reports=reports,height=f.height))
        plot=dict(zip(('data','layout'),theme(f)))
        if not added and column_width(f):
            data,layout,height=compact(f)
            plot['column']={'layout':layout,'height':height}
            if ident in {'P03','P06','P13','B01','B06','S06'}:plot['column']['data']=data
        write(site/'charts'/f'{ident}.js',f'window.registerChart({json_text(ident)},{json_text(plot)});')
    add_to_catalog(edition,new_rows,destinations)
    course_pages=json.loads((ROOT/'web'/'edition'/'course-pdf-pages.json').read_text(encoding='utf-8'))
    if set(course_pages)!={'1','2','3','4'} or any(set(entry['charts'])!={key for ch in edition['reports'][n]['chapters'] for key in ch['ids']} for n,entry in course_pages.items()):
        raise ValueError('Course PDF index differs from the interactive report order')
    write(site/'assets'/'course-pdf-pages.js','window.COURSE_PDF_INDEX='+json_text(course_pages)+';\n')
    report_files = report_metadata(public=public)
    if public and any(entry['sha256'] != report_files[n]['sha256'] for n, entry in course_pages.items()):
        raise ValueError('Rebuild the course PDF page index from this public proof')
    generate_site(site, public=public)
    write(site/'assets'/'catalog.js','window.FLIGHT_EDITION='+json_text(edition)+';\nwindow.REPORT_FILES='+json_text(report_files)+';\n')
    dump(site.parent/'workbench-chart-index.json', dict(snapshot=metrics['SnapshotID'], ids=list(atlas)))
    print(f'Workbench {site}: {len(edition["charts"])} interactive figures',flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish',action='store_true',help='Replace the final research PDF after validation')
    parser.add_argument('--site-only',action='store_true')
    parser.add_argument('--public-proofs',action='store_true',help='Include verified public report pairs in a site-only build')
    parser.add_argument('--site-directory',type=Path,default=WORKBENCH)
    parser.add_argument('--charts-only',action='store_true')
    parser.add_argument('--reuse-charts',action='store_true')
    parser.add_argument('--chart',action='append')
    args=parser.parse_args()
    if args.public_proofs and not args.site_only:parser.error('--public-proofs requires --site-only')
    if args.publish and (args.site_only or args.charts_only or args.chart):parser.error('publish requires a complete build')
    if args.chart and not args.charts_only:parser.error('--chart requires --charts-only')
    BUILD.mkdir(parents=True,exist_ok=True); atlas=build_dense(build_review_plates(build_plates(editorialize(build_atlas())))); content,docs,ids,body=catalog(atlas)
    counts=Counter(CANONICAL_KIND.get(k,k) for p in atlas.values() for k in p.kinds)
    occurrences=Counter(CANONICAL_KIND.get(k,k) for figs in ids.values() for fid in figs for k in atlas[fid].kinds)
    if any(len(v)!=len(set(v)) for v in ids.values()):raise ValueError('Repeated figure identifier within a volume')
    if len(counts)<58 or max(counts.values())>3 or max(occurrences.values())>3:raise ValueError(f'Chart repetition contract: {occurrences}')
    if sum(column_width(atlas[fid]) for fid in ids[5])*5 < len(ids[5])*4:raise ValueError('Final report requires at least 80% column-width figures')
    snapshot=load(AUDIT/'scan.json')['frozen_snapshot']; _,metrics=declarations(atlas)
    if args.charts_only:
        render_charts(atlas,only=args.chart); return
    if args.site_only:
        build_site(atlas,docs,ids,metrics,site=args.site_directory,public=args.public_proofs); return
    prose_chars=check_prose()
    if not args.reuse_charts:render_charts(atlas)
    document_sources(atlas,content,body,snapshot,ids)
    qa=build_pdfs(atlas,ids,metrics)
    paths={k:src_path(k) for p in atlas.values() for k in p.sources}
    audit=dict(snapshot=snapshot,reports=qa,kinds=sorted({CANONICAL_KIND.get(k,k) for f in atlas.values() for k in f.kinds}),
               figures=[{k:v for k,v in asdict(f).items() if k not in ('data','layout')} for f in atlas.values()],
               source_sha256={relative(p):fingerprint(p) for p in paths.values()},kind_counts=dict(counts),printed_kind_counts=dict(occurrences),single_column=sorted(fid for fid,p in atlas.items() if column_width(p)),
               final_column_count=sum(column_width(atlas[fid]) for fid in ids[5]),
               chapter_argument_cjk={n:sum(len(re.findall(r'[\u3400-\u9fff]',p)) for ch in doc['chapters'] for p in ch['paragraphs']) for n,doc in docs.items()},
               added_cjk_prose=prose_chars, interpretation_cjk=bridge_counts(),baseline_cjk_prose=BASELINE_CJK)
    dump(BUILD/'edition-audit.json',audit)
    if args.publish:
        from .final_study import finish
        finish(BUILD/'05.pdf',qa['05'],publish=True)
        target=REPORTS/(REPORT_NAMES[4]+'.pdf')
        dump(AUDIT/'edition-publication.json',dict(snapshot=snapshot,pdfs=[
            dict(name=REPORT_NAMES[4],path=relative(target),**qa['05'])
            ]))
        print('Published the final study (course reports are built independently)',flush=True)
    build_site(atlas,docs,ids,metrics)


if __name__=='__main__':main()

