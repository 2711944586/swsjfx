"""HTML and shared URL map for the four course reports (same SVGs as the PDF)."""
from html import escape
import json
from pathlib import Path
import shutil
from urllib.parse import quote

from src.course_reports import SOURCE, WORK
from src.project_paths import ROOT, LAB_REPORT_NAMES

ASSET_ROOT='docs/publication/course-reports'
KEYS=('01','02','03','04')
SHORT=('数据采集','数据预处理','统计分析','数据挖掘')


def site_files():
    reports=[json.loads((SOURCE/f'{key}.json').read_text(encoding='utf-8')) for key in KEYS]
    sections=[]; nav=[]; mapping={}
    for key,short,report in zip(KEYS,SHORT,reports):
        title=escape(report['title']); nav.append(f'<a href="#report-{key}">{key}　{short}</a>')
        figures=[f for f in report['body'] if f['kind']=='figure']; mapping[str(int(key))]={f['ref']:f['id'] for f in figures if f['ref']}
        cards=[]
        for f in figures:
            ident=f['id']; num=escape(f['number']); description=escape(f['caption']); url=f'{ASSET_ROOT}/figures/{ident}.svg'
            cards.append(f'''<figure id="{ident}">
  <a class="art" href="{url}" target="_blank" rel="noopener" aria-label="打开第{key}册{num}的 SVG 原图"><img src="{url}" width="{round(f['width'])}" height="{round(f['height'])}" alt="第{key}册　{num}：{description.split('。')[0]}" loading="lazy" decoding="async"></a>
  <figcaption><strong>{num}</strong>　{description}</figcaption>
  <a class="full" href="#{ident}" aria-label="第{key}册{num}的永久链接">定位到此图</a>
</figure>''')
        word=quote(LAB_REPORT_NAMES[int(key)-1]+'.docx')
        sections.append(f'''<section class="report" id="report-{key}" aria-labelledby="title-{key}">
  <div class="report-intro"><img class="cover" src="{ASSET_ROOT}/covers/{key}-front.jpg" width="768" height="1024" alt="{title}封面" loading="lazy">
    <div><div class="serial">第 {key} 册 · {len(cards)} 幅图</div><h2 id="title-{key}">{title}</h2>
      <p class="summary">{escape(report['abstract'][0])}</p>
      <div class="actions"><a href="publication/{key}.pdf">阅读 PDF</a><a href="reports/{word}">下载 Word</a></div>
    </div></div><div class="grid">{''.join(cards)}</div>
</section>''')
    html=f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>商务数据分析与应用｜实验报告与图册</title><link rel="stylesheet" href="assets/course-reports.css"></head>
<body><header class="open"><div class="wrap"><a class="brand" href="index.html">← 返回研究首页</a><div class="eyebrow">东北大学 · 商务数据分析与应用</div>
<h1>实验报告与图册</h1><p>从公开档案、样本预处理，到延误统计与周转挖掘。按册查阅摘要、报告和与正文一致的 SVG 原图。</p>
</div></header><nav class="toc" aria-label="实验报告目录"><div class="wrap">{''.join(nav)}</div></nav>
<main class="wrap">{''.join(sections)}</main><footer><div class="wrap"><a href="workbench.html#report=5">进入期末研究交互工作台 →</a></div></footer></body></html>'''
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
    files={'course-reports.html':html.encode('utf-8'), 'assets/course-reports.css':(ROOT/'web/edition/course-reports.css').read_bytes(),
           'assets/course-routes.js':route.encode('utf-8')}
    for file in sorted(SOURCE.glob('figures/*.svg'))+sorted(SOURCE.glob('covers/*.jpg')):
        files[file.relative_to(ROOT).as_posix()]=file.read_bytes()
    return files


def generate_site(site):
    for relative,data in site_files().items():
        dest=site/relative;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(data)
    for key,name in zip(KEYS,LAB_REPORT_NAMES):
        for ext,rel in [('pdf',f'publication/{key}.pdf'),('docx',f'reports/{name}.docx')]:
            source=WORK/'public'/f'{key}.{ext}'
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
