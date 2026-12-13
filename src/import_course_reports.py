# -*- coding: utf-8 -*-
"""Import the supplied course manuscripts once; retain their text, tables and chart geometry."""
from concurrent.futures import ProcessPoolExecutor
import base64
from hashlib import sha256
from pathlib import Path
import io
import json
import re
import sys

import numpy as np
from PIL import Image, ImageChops
from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph
from docx.table import Table

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'docs/publication/course-reports'
ABSTRACTS = {
'01': (
'本实验以美国国内航班公开档案为对象，建立从来源月份、原始归档到分析分区的核验链。主样本由美国运输统计局（BTS）报告承运人版的348个可读月构成，共183,494,601条航段报告；105个月的营销承运人归档仅用于跨产品对账。未取得档案的月份不补零，两端不完整年份不与完整年直接比较。',
'采集过程保留归档长度、CSV表头和行数、散列校验值以及分区回执，并在双长度可得的453份归档中检验压缩与读取开销。CSV相对ZIP的解压倍率中位数为9.30倍。跨产品核验先取共同自然月，再按共同计划键或一致聚合单位对照；2026年9月两版共有570,265个一对一计划键。',
'T-100、机场登机量及中国民航机场吞吐量用于外部规模和单位核查，不并入BTS航段样本。实验将已取得的证据、可比较的交集和不能跨源替代的口径分开记录，为后续清洗和分析确定范围。',
'数据采集；BTS航班档案；月度分区；计划键；跨源核验'),
'02': (
'本实验对183,494,601条航段报告建立互斥状态账，在取消、备降、正常但到港结局缺失及有效正常到港之间划定边界。有效正常到港179,579,871条，取消3,482,635条，备降431,725条；取消不赋零延误，也不计入有效到港分母。',
'针对不同分析任务分别处理日期、时钟、时区和机尾号。到港率以可用结局为前提；同机周转还要求前后航段的身份、地点与日期可靠衔接。通过逐月缺失率、异常频次和变化幅度检查样本结构的漂移，将未取得资料与数据值为零明确区分。',
'在周转与气象支路，分别记录同机候选、异机匹配和气象观测的支持量。逐月表共纳入11,795,416条同机候选边，异机匹配率为80.84%。天气未配不等于晴好，异机未配也不代表后序缺失。保留各支路状态账，使加入和排除哪些记录均可追溯。',
'数据预处理；互斥状态；有效到港；时间规范化；匹配质量'),
'03': (
'本实验从月度周期、星期与计划小时、航班延误尾部以及机场网络四个层面对晚到分布进行描述。到港晚点以有效正常到港为分母；延误分钟、事件次数和规模暴露分别统计，早期覆盖缺口和局部年份不视为零。',
'按完整年和相同自然月比较时，晚点高点并不固定在同一月份。工作日与计划时段的二维格网揭示了高值时段；与单一晚点率相比，分位数及超越率进一步显示极端延误的深度和变化。机场按累计分钟和单位负担排序时，名次并不相同。',
'结合机场网络、航线班量及外部运行证据，区分网络位置、流量规模与风险强度。头部机场的份额只在明确的比较集合内解释；外部机场吞吐量和运行指标仅用于对照，不与航段到港率拼接。',
'描述性统计；到港延误；尾部风险；网络负担；航班时段'),
'04': (
'本实验考察同机前序晚到与后序结局的额外关联，并检验该关联能否为高负担场景排序与周转缓冲配置提供依据。异机匹配用于在可比支路内构造对照，按周转间隔和气象观测状态分层；观察率差不解释为因果传导。',
'排序以月度固定名额评估，使用时间、机场、承运人和联合留出检查规则的稳定性，并分开报告覆盖、平均精确率和概率校准。梯度模型在时间留出、10%名额下相对按量覆盖的月均增量为3.52个百分点，月度增量仍有波动。',
'回放将风险、均匀和按量三条规则置于同一预算、效率与容量约束。以每百条边50分钟、代理效率0.70为例，风险相对均匀的月均差为11.33代理分钟／百实际投入分钟。该增量衡量冻结样本内的代理吸收，不是实际节省分钟或可直接外推的收益。',
'周转关联；异机匹配；固定名额；风险排序；等分钟回放'),
}
# Replace editing-history prose, not any observation. Labels below are the chart identities in the input.
CAPTIONS = {
 '01': {
  3: '两类月度归档的覆盖。报告版四个年代区间各有27、96、108和117个已核验归档月，合计348个月；虚线表示营销版已保存的105个月总量，不是任一年代的分项。',
  5: '归档大小的年内跨度。深色带为第25–75分位，浅色带为最小–最大区间；1990–1999年未纳入样本。最大归档出现在2024-07，为32.8 MiB。部分年度月份不足，极差不宜直接与完整年相比。',
  9: '归档空间按产品和年代分配。柱高为取得的ZIP压缩包容量合计（MiB）。报告版在各已取得区间有实测；营销版仅包括本项目保存的近年归档。',
  12: '最近月两版计划键去向（2026-09）。中央连带与两侧蓝色部分表示570,265个双方一对一计划键；金色表示营销版独有键。键数不等同于全量报告行数。',
  14: '两源执行量的一致性检验。左图限共同键，差值约为0.04万至0.11万次；右图比较各自全量，差值量级明显更大。两面板使用不同纵轴，不能直接比较点的高度。',
  15: '中国机场旅客吞吐量：排名前七与其余机场。柱为2025年旅客吞吐量份额，折线为累计占比；前七座合计30.5%。该业务量不是美国BTS到港晚点率的分母。',
 },
 '02': {
  5: '各月缺尾号比例的相对色阶。色深只反映原图中的相对强弱，不能作为逐格的精确比率；灰色为未覆盖。已核验峰值为2020-04的28.88%。',
  6: '六组质量字段的秩次对照。两轴使用百分位秩次；点在对角线上表示相对位置相同。单独检查高秩次月份，不能把秩次差当成原始比率差。',
  8: '低频异常的月度分档。实心点大小表示月份数，空心点为零个月。缺延误字段有7个月在1–9条档、1个月在100–999条档；状态冲突有5个月在1–9条档。',
  9: '单月异常频次与环比变化。横轴是当月每十万行的异常数，纵轴是环比变化；双轴均用对称对数尺度。点的位置延续原始观察，不从图中反推精确数值。',
 10: '天气状态与异机匹配的分流。左图为候选边数（对数轴）：不利145,298条、其他观测3,547,948条、未匹配543,066条；右图按组显示异机匹配与未配份额。',
 },
 '03': {
  1: '三个完整年同月表现的对照。以自然月为横轴、有效到港ARR15为纵轴，比较2004、2019、2025年各12个月。晚点高点并不固定在同一月份。',
  3: '感恩节周边年度差值的箱线图。各相对日分别展示跨年度的中位数、四分位区间及最小–最大跨度，描述年度离散程度，不用于单一年份推断。',
  6: '计划起飞小时与到港表现。按当地计划起飞小时分列24个柱，比较相邻时段的变化；应与有分母的星期×小时格网区分解读。',
  7: '星期与计划时段的到港风险。每格为对应星期与当地计划起飞小时的有效到港ARR15；色阶用于定位高值带。',
 11: '已填报的晚到原因与取消原因。左图按原因汇总已填报的晚到分钟，前序飞机晚到约占38%，承运人约占32%；右图按取消次数汇总，天气约占35%，承运人约占26%。填报标签不是干预的因果份额。',
 23: '机场环上的班量连线。11座机场按字母序等角排列，每条边的线宽随班量变化；圆周位置不是经纬度，不用于推断物理距离。',
 24: '高负担机场的累积次序。柱为各机场晚到分钟，折线为头部15座机场内部的累计占比；前五座贡献50.2%，此处100%不代表全网。',
 },
 '04': {
  3: '气象分组的额外关联。误差条表示同机减异机率差的95%区间，点为估计值，旁注为样本量。匹配资格可能随产品与质量层变化；未匹配组不代表晴天。',
  5: '同名额逐月覆盖的偏离。四个面板按规则分别呈现真实百分点偏离，基准为该规则自身留出期的月度覆盖中位数。',
 10: '四种留出域的排序表现。分组柱比较三种规则的平均精确率（AP）；纵轴从0.70起。不同域的正类占比可能不同，优先做域内比较。',
 16: '风险规则相对均匀规则的预算响应。3个预算与4个效率组成12个已回放组合；零效率列用于校验公式。统计不确定性以逐点区间为准。',
 },
}

# Compact chart panels remain single-column; multi-panel plots, heatmaps and process maps get both columns.
WIDE = {'01': {12,13,14,15,17}, '02': {3,4,5,6,9,10,13,16},
        '03': {4,5,7,11,15,18,19,21,22,23,24,28,29,30},
        '04': {2,3,5,6,9,11,14,16,19,21,23}}


def chart(source, key, seq, dest):
    """Keep checked source pixels inside SVG rather than tracing small glyphs."""
    source = Path(source)
    asset = ROOT/'05_期末研究报告_源码文件包(1)'/'05_期末研究报告_源码文件包'/'assets'/f'{key}_{seq:02}.png'
    manifest_path = asset.parents[1]/'MANIFEST.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    expected = manifest.get(f'assets/{asset.name}', {}).get('sha256')
    source_hash = sha256(source.read_bytes()).hexdigest()
    if not expected or source_hash != expected or sha256(asset.read_bytes()).hexdigest() != expected:
        raise ValueError(f'Chart source does not match supplied asset manifest: {key}-{seq:02}')
    image = Image.open(source).convert('RGB')
    # Remove only the same surplus white border used by the original importer.
    box = ImageChops.difference(image, Image.new('RGB',image.size,'white')).point(lambda v: 255 if v>22 else 0).getbbox()
    if box:
        l,t,r,b = box
        image = image.crop((max(0,l-15),max(0,t-15),min(image.width,r+15),min(image.height,b+15)))
    data = io.BytesIO(); image.save(data, format='PNG', optimize=True)
    encoded = base64.b64encode(data.getvalue()).decode('ascii')
    dest.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{image.width}px" height="{image.height}px" '
        f'viewBox="0 0 {image.width} {image.height}" role="img" data-source-sha256="{expected}">\n'
        f'<image x="0" y="0" width="{image.width}" height="{image.height}" '
        f'href="data:image/png;base64,{encoded}"/>\n</svg>\n', encoding='utf-8')
    return image.width,image.height


def clean_caption(text):
    return re.sub(r'（(?:重绘|新增)）|\((?:重绘|新增)\)', '', text).strip()


def import_content(pkg):
    idx = json.loads((pkg/'extracted/figure_index.json').read_text(encoding='utf-8'))
    metadata = {(f['report'],f['media']):clean_caption(f['caption']) for f in idx}
    charts=[]
    for doc in sorted((pkg/'Word').glob('0[1-4]*.docx')):
        key=doc.name[:2]; d=Document(doc)
        blocks=[]; nodes=list(d.element.body); i=0; started=False
        intro=[]; take_intro=False
        while i<len(nodes):
            el=nodes[i]; i+=1
            if el.tag == qn('w:p'):
                para=Paragraph(el,d._body); text=para.text.strip()
                if text == '概览': take_intro=True; continue
                if text == '目录': take_intro=False; continue
                if not started:
                    if take_intro and text: intro.append(text)
                    if not (re.match(r'^第一章\s+',text) and any(r.font.size and r.font.size.pt>=15 for r in para.runs)): continue
                    started=True
                figs=[Path(str(d.part.related_parts[e.get(qn('r:embed'))].partname)).name for e in el.xpath('.//a:blip')]
                if figs:
                    if len(figs)!=1: raise ValueError(figs)
                    source=figs[0]; n=int(Path(source).stem[5:]); stem=f'{key}-{n:02d}'
                    raw=metadata[(key,source)]
                    parsed=re.match(r'(图\d+\.\d+)\s+(?:([A-Z]\d\d)\s+)?(.+)',raw)
                    if parsed is None: raise ValueError(raw)
                    num,ref,caption=parsed.groups()
                    caption=CAPTIONS.get(key,{}).get(n,caption)
                    f=dict(kind='figure',id=stem,number=num,ref=ref,caption=caption,wide=n in WIDE[key])
                    blocks.append(f); charts.append((pkg/'extracted'/key/'figures'/source,key,n,BASE/'print-figures'/f'{stem}.svg',f))
                    continue
                if not text or re.match(r'^图\d+\.\d+\b',text): continue
                if re.match(r'^(第[一二三四五六七八九十]+章\s|附录[A-Z]\s)',text) or text=='参考文献': kind='chapter'
                elif re.match(r'^\d+\.\d+\s',text): kind='section'
                elif re.match(r'^\[\d+\]',text): kind='reference'
                elif len(text)<40 and any(r.bold and r.font.size and r.font.size.pt == 11 for r in para.runs): kind='heading'
                else: kind='paragraph'
                blocks.append(dict(kind=kind,text=text))
            elif started and el.tag == qn('w:tbl'):
                t=Table(el,d._body)
                rows=[[c.text.strip() for c in r.cells] for r in t.rows]
                caption=''
                if i < len(nodes) and nodes[i].tag==qn('w:p'):
                    caption=Paragraph(nodes[i],d._body).text.strip()
                    if re.match(r'^表[A-Z\d]+\.\d+',caption): i+=1
                    else: caption=''
                blocks.append(dict(kind='table',rows=rows,caption=clean_caption(caption),wide=True))
        # The report title is sourced from the manuscript, not inferred from its versioned filename.
        title=next(p.text for p in d.paragraphs if '商务数据' in p.text and p.text.endswith('实验报告'))
        yield key, dict(title=title,abstract=ABSTRACTS[key],overview=intro,body=blocks), charts


def public_covers(in_dir):
    # Deliberately omit the roster pixels from all public files. Source art stays at the root.
    files=sorted(in_dir.glob('*.png'))
    if len(files)!=8: raise ValueError('Expected the four supplied front/back pairs')
    for i,source in enumerate(files):
        # Match the card number and title by inspected artwork (WeChat filenames contain no titles).
        target=BASE/'covers'/f'{i//2+1:02d}-{"front" if i%2==0 else "back"}.jpg'
        im=Image.open(source).convert('RGB')
        if i%2==0:
            w,h=im.size
            rect=(round(w*.15),round(h*.788),round(w*.85),round(h*.914))
            # Reconstruct a smooth background strip between the visible side edges; none of the
            # original pixels within this rectangle are included in the exported art.
            l,t,r,b=rect; a=np.array(im); left=a[t:b,l-2:l].mean(axis=1); right=a[t:b,r:r+2].mean(axis=1)
            mix=np.linspace(0,1,r-l)[None,:,None]; estimate=left[:,None,:]*(1-mix)+right[:,None,:]*mix
            a[t:b,l:r]=np.rint(estimate).astype('uint8'); im=Image.fromarray(a)
        im.save(target,quality=93,optimize=True,subsampling=0)


def main():
    pkg=Path(sys.argv[1]).resolve(); covers=Path(sys.argv[2]).resolve()
    content=list(import_content(pkg)); charts=content[-1][2]
    print(f'{len(charts)} charts',flush=True)
    with ProcessPoolExecutor(max_workers=6) as pool:
        jobs=[(pool.submit(chart,*task[:4]),task[-1]) for task in charts]
        for job,record in jobs:
            record['width'],record['height']=job.result()
            print(record['id'],flush=True)
    for key,report,_ in content:
        (BASE/f'{key}.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    public_covers(covers)


if __name__ == '__main__':
    main()
