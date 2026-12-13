"""HTML and shared URL map for the four course reports (same SVGs as the PDF)."""
from html import escape
from hashlib import sha256

import fitz
import json
from pathlib import Path
import shutil
from urllib.parse import quote

from src.course_reports import FIGURE_SOURCE, SOURCE, WORK, split_caption
from src.course_pdf_index import PLATES
from src.project_paths import ROOT, LAB_REPORT_NAMES, FINAL_REPORT_NAME, REPORT_NAMES, REPORTS
from src.research.final_study import GROUPS, REPLACE, SUMMARY, plates
from src.research.report_charts import ADDITIONS, lab

ASSET_ROOT='docs/publication/course-reports'
KEYS=('01','02','03','04')
SHORT=('数据采集','数据预处理','统计分析','数据挖掘')
LANDSCAPE_ASSETS=('landscape.css','landscape.js')


def with_landscape_notice(html):
    head=(b'<link rel="stylesheet" href="assets/landscape.css">\n'
          b'<script defer src="assets/landscape.js"></script>\n</head>')
    if head in html:
        return html
    if html.count(b'</head>')!=1:
        raise ValueError('Expected one head in the course gallery')
    return html.replace(b'</head>',head,1)


def card(f, target, *, final=False):
    ident=f['id']; num=escape((f'第{ident[:2]}册 ' if final else '')+f['number'])
    volume=int(ident[:2]); chart=f['ref'] or PLATES[volume][ident]
    url=f'{ASSET_ROOT}/figures/{ident}.svg'
    title,note=map(escape,split_caption(f['caption']))
    description=f'<span>{note}</span>' if note else ''
    return f'''<figure id="{target}">
  <a class="art" href="{url}" target="_blank" rel="noopener" aria-label="打开{num}的 SVG 原图"><img src="{url}" width="{round(f['width'])}" height="{round(f['height'])}" alt="{num}：{title}" loading="lazy" decoding="async"></a>
  <figcaption><strong><b>{num}</b>{title}</strong>{description}</figcaption>
  <div class="figure-links"><a class="full" href="workbench.html#atlas={volume}&amp;chart={chart}" aria-label="打开{num}的交互图">打开交互图 <span aria-hidden="true">↗</span></a>
  <a class="full" href="#{target}" aria-label="{num}的永久链接">定位到此图</a></div>
</figure>'''


def site_files():
    reports=[json.loads((SOURCE/f'{key}.json').read_text(encoding='utf-8')) for key in KEYS]
    sections=[]; nav=[]; mapping={}
    for key,short,report in zip(KEYS,SHORT,reports):
        title=escape(report['title']); nav.append(f'<a href="#report-{key}"><span>{key}</span>{short}</a>')
        figures=[f for f in report['body'] if f['kind']=='figure']; mapping[str(int(key))]={f['ref']:f['id'] for f in figures if f['ref']}
        cards=[card(f,f['id']) for f in figures]
        word=quote(LAB_REPORT_NAMES[int(key)-1]+'.docx')
        sections.append(f'''<section class="report" id="report-{key}" aria-labelledby="title-{key}">
  <div class="report-intro"><img class="cover" src="{ASSET_ROOT}/covers/{key}-front.jpg" width="768" height="1024" alt="{title}封面" loading="lazy">
    <div><div class="serial">第 {key} 册 · {len(cards)} 幅图</div><h2 id="title-{key}">{title}</h2>
      <p class="summary">{escape(report['abstract'][0])}</p>
      <div class="actions"><a href="publication/{key}.pdf">阅读 PDF</a><a href="reports/{word}">下载 Word</a></div>
    </div></div><div class="grid">{''.join(cards)}</div>
</section>''')
    final_plates = plates()
    final_links = {f['ref']: f['id'] for f in final_plates if f['ref']}
    for key, (ident, _) in ADDITIONS.items():
        mapping[str(lab(key))][key] = ident
        final_links[key] = ident
    groups=[]
    for i, group in enumerate(GROUPS,1):
        selected=[f for f in final_plates if f['id'].startswith(f'{i:02}-')]
        cards=''.join(card(f,'final-'+f['id'],final=True) for f in selected)
        groups.append(f'<details class="phase" id="phase-{i}"><summary>{group}<span>{len(selected)} 幅图</span></summary><div class="grid">{cards}</div></details>')
    nav.append('<a href="#report-05"><span>05</span>期末研究</a>')
    sections.append(f'''<section class="report" id="report-05" aria-labelledby="title-05">
  <div class="report-intro"><img class="cover" src="{ASSET_ROOT}/covers/05-front.jpg" width="1055" height="1491" alt="期末研究报告封面" loading="lazy">
    <div><div class="serial">第 05 册 · 期末研究与阶段图证</div><h2 id="title-05">航班延误传播与周转缓冲配置</h2>
      <p class="summary">{SUMMARY}</p>
      <div class="actions"><a href="publication/05.pdf">阅读 PDF</a><a href="reports/{quote(FINAL_REPORT_NAME+'.docx')}">下载 Word</a><a href="workbench.html#report=5">打开交互工作台</a></div>
    </div></div>{''.join(groups)}
</section>''')
    html=f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>商务数据分析与应用｜实验报告与图册</title><link rel="stylesheet" href="assets/course-reports.css"></head>
<body><header class="open"><div class="wrap"><a class="brand" href="index.html">← 返回研究首页</a><div class="eyebrow">东北大学 · 商务数据分析与应用</div>
<h1>实验报告与图册</h1><p>从一条航段记录出发，追踪前班晚到如何影响下一班起飞。按册阅读研究结果，或从任一幅图进入工作台查看数据。</p>
</div></header><nav class="toc" aria-label="实验报告目录"><div class="wrap">{''.join(nav)}</div></nav>
<main class="wrap">{''.join(sections)}</main><footer><div class="wrap"><a href="workbench.html#report=5">进入期末研究交互工作台 →</a></div></footer><script src="assets/final-plates.js"></script></body></html>'''
    route_json=json.dumps(mapping,ensure_ascii=False,separators=(',',':'))
    route=f'''// Generated from the canonical report figure index.
(() => {{
  const map = {route_json};
  window.courseReportURL = (report, chart) => {{
    const key = String(Number(report));
    if (!Object.hasOwn(map, key)) return null;
    return 'course-reports.html#' + (Object.hasOwn(map[key], chart) ? map[key][chart] : 'report-0' + key);
  }};
  const check = () => {{
    const q = new URLSearchParams(location.hash.slice(1));
    const next = window.courseReportURL(q.get('report'), q.get('chart'));
    if (next) location.replace(next);
  }};
  check();
  addEventListener('hashchange', check);
}})();
'''
    final_map=json.dumps(final_links,ensure_ascii=False,separators=(',',':'))
    direct=json.dumps(sorted(REPLACE),separators=(',',':'))
    final_js=f'''// Generated from the canonical report figure index.
window.finalPlateIndex = {final_map};
window.finalPlateMain = {direct};
(() => {{
  function reveal() {{
    const el = document.getElementById(location.hash.slice(1));
    const panel = el?.closest('details.phase');
    if(panel) {{ panel.open = true; requestAnimationFrame(() => el.scrollIntoView({{block:'start'}})); }}
  }}
  reveal(); addEventListener('hashchange', reveal);
  const links = [...document.querySelectorAll('.toc a')];
  const sections = links.map(link => document.getElementById(link.hash.slice(1)));
  if (!links.length) return;
  let current = -1, pending = false;
  function markVolume() {{
    pending = false;
    const index = Math.max(0, sections.findLastIndex(s => s.getBoundingClientRect().top <= innerHeight * .28));
    if (index === current) return;
    links[current]?.removeAttribute('aria-current');
    const link = links[index];
    link.setAttribute('aria-current','location');
    const row = link.parentElement;
    if (row.scrollWidth > row.clientWidth) row.scrollLeft = link.offsetLeft - (row.clientWidth - link.offsetWidth) / 2;
    current = index;
  }}
  function schedule() {{
    if (!pending) {{ pending = true; requestAnimationFrame(markVolume); }}
  }}
  markVolume();
  addEventListener('scroll', schedule, {{passive:true}});
  addEventListener('resize', schedule);
  document.addEventListener('toggle', schedule, true);
}})();
'''
    files={'course-reports.html':with_landscape_notice(html.encode('utf-8')), 'assets/course-reports.css':(ROOT/'web/edition/course-reports.css').read_bytes(),
           'assets/course-routes.js':route.encode('utf-8'), 'assets/final-plates.js':final_js.encode('utf-8')}
    for name in LANDSCAPE_ASSETS:
        files[f'assets/{name}']=(ROOT/'web/edition'/name).read_bytes()
    for file in sorted(FIGURE_SOURCE.glob('*.svg')):
        dest=(SOURCE/'figures'/file.name).relative_to(ROOT).as_posix()
        files[dest]=file.read_bytes()
    for file in sorted(SOURCE.glob('covers/*.jpg')):
        files[file.relative_to(ROOT).as_posix()]=file.read_bytes()
    return files


def report_paths(key, name, *, public=False):
    if not public:
        return REPORTS/f'{name}.pdf', REPORTS/f'{name}.docx'
    if key == '05':
        from src.project_paths import BUILD
        job = BUILD/'research'/'editorial'/'public'
        return job/'05.pdf', job/f'{name}.docx'
    stem = WORK/'public'/key
    return stem.with_suffix('.pdf'), stem.with_suffix('.docx')


def report_metadata(*, public=False):
    reports={}
    for i,name in enumerate(REPORT_NAMES,1):
        pdf, docx = report_paths(f'{i:02}', name, public=public)
        if public and not (pdf.is_file() and docx.is_file()):
            raise FileNotFoundError(f'Missing public PDF/Word pair for volume {i:02}')
        if not (pdf.is_file() and docx.is_file()): continue
        with fitz.open(pdf) as paper:
            reports[str(i)]={'path':f'publication/{i:02}.pdf', 'pages':len(paper),
              'sha256':sha256(pdf.read_bytes()).hexdigest(), 'word':f'reports/{name}.docx',
              'word_sha256':sha256(docx.read_bytes()).hexdigest()}
    return reports


def generate_site(site, *, public=False):
    for relative,data in site_files().items():
        dest=site/relative;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
    for key,name in zip((*KEYS,'05'),REPORT_NAMES):
        sources = report_paths(key, name, public=public)
        for source, rel in zip(sources, (f'publication/{key}.pdf', f'reports/{name}.docx')):
            if source.is_file():
                dest=site/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,dest)


if __name__=='__main__':
    import sys
    dest=Path(sys.argv[1]) if len(sys.argv)>1 else WORK/'site'
    generate_site(dest)
    (dest/'assets').mkdir(parents=True,exist_ok=True)
    for file in ('index.html','workbench.html'):
        shutil.copyfile(ROOT/'web/edition'/file,dest/file)
    for file in ('workbench.css','workbench.js'):
        shutil.copyfile(ROOT/'web/edition'/file,dest/'assets'/file)
