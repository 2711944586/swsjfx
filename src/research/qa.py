"""Render every proof page, record PDF diagnostics and fail closed at release."""

import argparse
import csv
import re
import subprocess
import fitz
from matplotlib import font_manager
from PIL import Image, ImageChops, ImageDraw

from src.project_paths import SUPPLEMENTS
from .common import AUDIT, CLAIMS, FIGURE_REGISTRY, OUTPUT, REGISTRY, ROOT, TEX, dump, fingerprint, load, relative

MIN_PAGES=(30,30,30,30,128)
UPGRADE=ROOT/'docs'/'upgrade'
PREVIEW=OUTPUT/'visual-qa'


def read_csv(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream))


def cli(command, path, capture=True):
    p=subprocess.run([*command,str(path)],capture_output=capture,check=True)
    return p.stdout.decode('utf-8',errors='replace') if capture else ''


def contact(pages,file,title):
    cols=3
    cell_w,cell_h=310,445
    output=Image.new('RGB',(cols*cell_w,30+((len(pages)+cols-1)//cols)*cell_h),'#E6EDF1')
    draw=ImageDraw.Draw(output); draw.text((10,8),title,fill='#142B3D')
    for i,(tag,path) in enumerate(pages):
        with Image.open(path) as src:
            src.thumbnail((cell_w-18,cell_h-27))
            x=(i%cols)*cell_w+9; y=30+(i//cols)*cell_h
            output.paste(src,(x,y)); draw.text((x,y+src.height+4),str(tag),fill='#142B3D')
    output.save(file)


def report_qa(record, idx, *, render=True):
    file=ROOT/record['path']
    if fingerprint(file)!=record['sha256']:
        raise ValueError(f'Publication build and PDF do not match: {file.name}')
    info=cli(['pdfinfo'],file)
    font=cli(['pdffonts'],file)
    image=cli(['pdfimages','-list'],file)
    text=cli(['pdftotext','-layout',str(file)],'-')
    stem=f'report-{idx:02}'
    log=(TEX/f'{stem}.log').read_text(encoding='utf-8',errors='replace')
    lines=font.splitlines()[2:]
    # Poppler aligns all five trailing fields independently of the font-name length.
    font_tests=[l for l in lines if l.strip() and l.split()[-5]!='yes']
    count=int(re.search(r'^Pages:\s*(\d+)',info,re.M)[1]); boxpages=[]; blank=[]; low=[]; sizes=[]
    ids=set(re.findall(r'(?m)^\s*图\s*[A-Z.\d]+[：:]\s*([UFG]\d{2})\b',text))
    page_folder=PREVIEW/stem; page_folder.mkdir(parents=True,exist_ok=True)
    report_pages=[]
    with fitz.open(file) as pdf:
        if count!=len(pdf):
            raise ValueError(f'Page count mismatch for {file.name}')
        ids=set(re.findall(r'图\s*[A-Z.\d]+\s*[：:]\s*([UFG]\d{2})\b','\n'.join(page.get_text() for page in pdf)))|ids
        for i,p in enumerate(pdf,1):
            w,h=p.rect.br
            boxes=[tuple(g[:4]) for g in p.get_text('words')]
            if not boxes and not p.get_xobjects() and not p.get_images(): blank.append(i)
            if any(not (0<=b[0]<b[2]<=w and 0<=b[1]<b[3]<=h) for b in boxes): boxpages.append(i)
            if render:
                path=page_folder/f'{i:03}.png'
                p.get_pixmap(dpi=140,alpha=False).save(path)
                report_pages.append((f'{stem} / page {i}',path))
                with Image.open(path) as pg:
                    body=pg.convert('L').crop((0,int(pg.height*.083),pg.width,int(pg.height*.92)))
                    bbox=ImageChops.difference(body,Image.new('L',body.size,255)).point(lambda c:255 if c>45 else 0).getbbox()
                    if bbox is None or (bbox[3]-bbox[1])/body.height < .48:
                        low.append(i)
            sizes.append([round(w,2),round(h,2)])
    if report_pages:
        contact(report_pages,PREVIEW/f'{stem}-contact.png',stem+' / 140 dpi page renders')
    for name,value in [('pdfinfo',info),('pdffonts',font),('pdfimages',image),('pdftotext',text)]:
        (page_folder/f'{name}.txt').write_text(value,encoding='utf-8')
    return record | {'pages':count,'page_sizes':sorted(set(map(tuple,sizes))),'figures':sorted(ids),
           'nonembedded_fonts':font_tests,'type3':sum('Type 3' in l for l in lines),'blank_pages':blank,
           'sparse_pages':low,'outside_pdf_box':boxpages,'raster_objects':len(image.splitlines()[2:]),
           'extraction_contains_cjk':bool(re.search(r'[一-龥]',text)),'replacement_chars':text.count('\ufffd'),
           'unknown_references':bool(re.search(r'Reference .*undefined|Citation .*undefined|undefined references',log)),
           'log_warnings':re.findall(r'(?m)^.*(?:Overfull|Underfull|Warning:|Missing character).*$' ,log)}


def figure_qa(figures, *, render=True):
    dest=PREVIEW/'figures'; dest.mkdir(parents=True,exist_ok=True)
    checks=[]; images=[]
    with fitz.open() as atlas:
        fontfile=font_manager.findfont('DejaVu Sans',fallback_to_default=False)
        for record in figures:
            ident=record['figure_id']; data=ROOT/record['data']
            if fingerprint(data)!=record['source_sha256']:
                raise ValueError(f'Figure data mismatch: {ident}')
            pdf=ROOT/record['pdf']
            with fitz.open(pdf) as f:
                page=f[0]; pg=atlas.new_page(width=595.28,height=841.89)
                pg.insert_font(fontname='AtlasSans',fontfile=fontfile)
                pg.insert_text((62,65),f'{ident} / proof atlas',fontname='AtlasSans',fontsize=15,color=(.08,.17,.24))
                width=min(471.6, 638*page.rect.width/page.rect.height); height=width*page.rect.height/page.rect.width
                left=(595.28-width)/2
                pg.show_pdf_page(fitz.Rect(left,95,left+width,95+height),f,0)
                pg.insert_text((62,121+height),'Source table: '+data.name,fontname='AtlasSans',fontsize=10)
                pg.insert_text((62,137+height),'Registry: figure_registry.csv',fontname='AtlasSans',fontsize=10)
                if render:
                    path=dest/f'{ident}.png'; page.get_pixmap(dpi=144,alpha=False).save(path); images.append((ident,path))
                words=page.get_text('words')
                traces=page.get_texttrace()
                checks.append({'id':ident,'vector':not bool(page.get_images()),'text_words':len(words),
                    'min_font_pt':round(min((t['size'] for t in traces),default=0),2),
                    'out_of_bounds':sum(not page.rect.contains(fitz.Rect(w[:4])) for w in words),
                    'pdf_sha256':fingerprint(pdf),'source_sha256':record['source_sha256']})
        atlas.subset_fonts()
        target=SUPPLEMENTS/'figure-atlas.pdf'
        staged=target.with_suffix('.tmp')
        atlas.save(staged,garbage=4,deflate=True)
        staged.replace(target)
    for start in range(0,len(images),9):
        contact(images[start:start+9],PREVIEW/f'figures-{start//9+1:02}.png','Independent figure renders')
    return checks


def historical_figures():
    for r in load(REGISTRY/'figure-registry.json')['figures']:
        data=ROOT/r['源数据']
        yield {'figure_id':r['图号'], 'data':r['源数据'], 'pdf':r['PDF'], 'source_sha256':fingerprint(data)}


def markdown(out, baseline):
    page_rows=[]
    table_header='|报告|页数 / 门槛|字节|图号数|Type 3|未嵌入|栅格对象|空白页|内容偏少页（初筛）|编译警告|\n|---|---:|---:|---:|---:|---:|---:|---:|---|---:|'
    for i,(r,minimum) in enumerate(zip(out['reports'],MIN_PAGES),1):
        link=f"[{'%02d'%i}](../../{r['path']})"
        page_rows.append(f"|{link}|{r['pages']} / {minimum}|{r['bytes']:,}|{len(r['figures'])}|{r['type3']}|{len(r['nonembedded_fonts'])}|{r['raster_objects']}|{len(r['blank_pages'])}|{','.join(map(str,r['sparse_pages'])) or '无'}|{len(r['log_warnings'])}|")
    table=table_header+'\n'+'\n'.join(page_rows)
    f=len(out['embedded_vector_figures']); n=baseline['n0']; required=baseline['target']
    (UPGRADE/'pdf_visual_qa.md').write_text('# 五份研究校样的 PDF 质量核查\n\n'+table+'\n\n'+
        f"共渲染 {sum(r['pages'] for r in out['reports'])} 页及 {len(out['figures'])} 张独立图。扫描以 Poppler 的 PDF 元信息、字体、图像和文本为底稿，逐页 PNG 用 PyMuPDF 以 140 DPI 输出。原图 PDF 字体与边界单独检查。\n\n"+
        '内容偏少为主体区供人工复查的阈值筛选，不表示空白页。机器未验证语义重叠、全部图注或真实纸质印刷效果。逐页图、原图和原始工具输出见 `.build/research/visual-qa/`。\n\n'+
        '\n'.join(f"- {r['name']}：可提取汉字 {r['extraction_contains_cjk']}；替代字符 {r['replacement_chars']}；未定义引用 {r['unknown_references']}；越界页 {r['outside_pdf_box']}。" for r in out['reports'])+'\n',encoding='utf-8')
    (UPGRADE/'final_acceptance_report.md').write_text('# 项目硬性验收：未通过\n\n'+table+'\n\n'+
        f'旧报告基线为 {n} 项（{baseline["empirical_figure_count"]} 幅实证图与 {baseline["results_table_count"]} 张有独立读数的表），门槛 {required} 项。当前报告正文实际嵌入、按图号和源表指纹去重的研究矢量图为 {f} 幅。期末附录保留 {len(out["retained_frozen_figures"])} 幅冻结图，不作为新增成果。未将视觉改版、图集或跨报告重复计数。结果表未做独立验签，不计入。\n\n'+
        '|门槛|本轮判断|\n|---|---|\n|篇幅、5 倍图表|不达标，不扩写或复制凑数|\n|数据真实性|核心记录状态、部分时间／网络／周转／模型结果可复算；未做全部数字逐章验签|\n|研究质量|未通过；无中国授权逐班数据，开放聚合保持独立；复制不了真实历史发布时间和真实运营约束|\n|全部旧图重绘与印刷|未完成；只登记新绘图号，保持原有图资产|\n|排版|共享 XeLaTeX 校样；工具证据见 PDF QA，不等于完成最终学术校样|\n|工程|未更改原始数据或冻结快照；回放使用缓存边；全流程审计与完整再运行未签收|\n\n'+
        '详见 [审稿意见](final_peer_review.md)、[交付索引](FINAL_DELIVERY.md)。\n',encoding='utf-8')
    (UPGRADE/'FINAL_DELIVERY.md').write_text('# 研究升级成果索引（校样，非正式发布）\n\n'+table+'\n\n'+
        '五份当前中文 PDF 只在 `reports/`；以上文件为在审研究稿，不是正式验收版。五份 `.tex` 及各自正文在 `.build/research/publication/`，从模板及证据生成。原始基线只从固定 Git 提交读取。\n\n'+
        '|内容|位置|\n|---|---|\n|采集、处理、模型、绘图、出版、QA|`src/research/`；沿用 `src/` 的原始采集与清洗|\n|分析资产、字段与哈希|`data/research/tables/`、`data/research/audit/dataset-versions.json`|\n|绘图 PDF/SVG/PNG、源数据、图总览|`docs/figures/`、`data/figure-data/`、[图集](../supplements/figure-atlas.pdf)|\n|图表、结论登记|`docs/upgrade/figure_registry.csv`、`docs/upgrade/claim_registry.csv`|\n|编译环境和每份 PDF SHA-256|`data/research/audit/publication.json`、`pdf-qa.json`|\n|模板与复现|`docs/publication/`、[复现说明](../reproduce.md)|\n|中国数据来源、权限与对齐|`docs/china_flight_data/`、`data/manifest/china_sources.json`|\n\n'+
        '未发布、未推送，无大规模数据进 Git。\n',encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-release',action='store_true',help='Exit nonzero if any release gate is not met')
    args=parser.parse_args()
    build=load(AUDIT/'publication.json'); base=load(AUDIT/'figure-baseline.json')
    figs=read_csv(FIGURE_REGISTRY); claims=read_csv(CLAIMS)
    PREVIEW.mkdir(parents=True,exist_ok=True)
    for claim in claims:
        if fingerprint(ROOT/claim['dataset'])!=claim['dataset_sha256']:
            raise ValueError(f"Claim table changed after build: {claim['claim_id']}")
    reports=[report_qa(rec,i) for i,rec in enumerate(build['pdfs'],1)]
    historical=list(historical_figures())
    figures=figure_qa([*figs, *historical])
    included={f for r in reports for f in r['figures']}
    seen=set(); embedded=[]
    for f in figures:
        if f['id'].startswith('U') and f['id'] in included and f['vector'] and f['source_sha256'] not in seen:
            seen.add(f['source_sha256']); embedded.append(f['id'])
    checks={'pages':len(reports)==5 and all(r['pages']>=m for r,m in zip(reports,MIN_PAGES)),
            'figure_count':len(embedded)>=base['target'],
            'pdf_technical': all(not (r['nonembedded_fonts'] or r['type3'] or r['blank_pages'] or r['unknown_references'] or r['outside_pdf_box'] or r['log_warnings']) for r in reports),
            'independent_scientific_and_print_signoff':False}
    retained=sorted(included & {r['figure_id'] for r in historical})
    out={'baseline':base['n0'],'required':base['target'],'reports':reports,'figures':figures,
         'embedded_vector_figures':embedded,'retained_frozen_figures':retained,'gate_checks':checks}
    dump(AUDIT/'pdf-qa.json',out)
    markdown(out,base)
    print(f"Proof QA: pages={[r['pages'] for r in reports]}, counted figures={len(embedded)}/{base['target']}, ready={all(checks.values())}")
    if args.require_release and not all(checks.values()):
        raise SystemExit(2)


if __name__ == '__main__':
    main()
