"""Selective integration of the supplied final-study plates into the full frozen report."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys

import fitz

from src.course_reports import SOURCE, WORK, figure_pdf, tex, word
from src.project_paths import PUBLICATION, REPORTS, FINAL_REPORT_NAME

FOLDER = PUBLICATION / 'final-study'
GROUPS = ('来源、归档与交叉核验', '状态、时钟与配对质量', '时间结构、尾部与网络负担', '周转关联、风险排序与预算回放')
# Only replace a main-text plate when its sample, denominator and statistic agree.
# A related chart can use a different aggregation, measure or display geometry.
REPLACE = {'E02': '01-01', 'E01': '01-07', 'P26': '02-13', 'P27': '04-03', 'M01': '04-06', 'P33': '04-11'}
SUMMARY = ('本报告保留完整期末研究的四步证据链：先定位延误负担，再对照同机与异机衔接，随后检验月度固定名额排序，最后比较等分钟投入。'
           '配套图证按数据采集、预处理、统计分析和数据挖掘分组，便于从结论追溯到实验口径。')


def plates():
    out = []
    index = json.loads((FOLDER / 'artwork.json').read_text(encoding='utf-8'))
    for key in ('01', '02', '03', '04'):
        report = json.loads((SOURCE / f'{key}.json').read_text(encoding='utf-8'))
        out.extend(f for f in report['body'] if f['kind'] == 'figure')
    if list(index) != [f['id'] for f in out] or len(out) != 86:
        raise ValueError('The source-package plate map must account for all 86 figures')
    if any(f['ref'] != ref for ref, key in REPLACE.items() for f in out if f['id'] == key):
        raise ValueError('The source-package plate-to-study mappings have changed')
    return out


def turn_on_layout(body):
    body = body.replace(r'\Cover{\StudyTeam}'+'\n'+r'\pagenumbering{arabic}\setcounter{page}{2}',
        r'\StudyJacket{study-front.jpg}\pagenumbering{Roman}\setcounter{page}{1}', 1)
    body = body.replace(r'\chapter{研究问题', r'\clearpage\pagenumbering{arabic}\chapter{研究问题', 1)
    return body.replace(r'\end{document}', r'\input{phase-plates.tex}'+'\n'+r'\StudyJacket{study-back.jpg}'+'\n'+r'\end{document}',1)


def install_art(job, ids):
    entries = plates()
    if not REPLACE.keys() <= set(ids):
        raise ValueError('A matched figure has no corresponding main-text chart')
    (WORK / 'figures').mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(figure_pdf, (f['id'] for f in entries)))
    dest=job / 'phase-figures'; dest.mkdir(exist_ok=True)
    for f in entries:
        name = f['id'] + '.pdf'; shutil.copyfile(WORK / 'figures' / name, dest / name)
    for side in ('front', 'back'):
        shutil.copyfile(SOURCE / 'covers' / f'05-{side}.jpg', job / f'study-{side}.jpg')
    keymap = ''.join(r'\expandafter\def\csname StudySVG'+chart+r'\endcsname{'+key+'}\n' for chart,key in REPLACE.items())
    (job / 'study-art.tex').write_text(keymap,encoding='utf-8')
    annex = [r'\chapter{阶段研究图证}',
        r'\BodyCols{本附录保留四项阶段实验的补充图证，按各稿中的原图次排列。正文已纳入的图不在此重复；原图号保留在图注中，供跨册查阅。阶段图只能按各自的观察单位和统计窗口解读。}',
        r'\noindent\textbf{与正文合并的图：} '+ '、'.join(r'\hyperref[fig:'+ref+']{'+ref+'}' for ref in REPLACE)+r'。\par']
    def plate(f):
        title, _, note = f['caption'].partition('。')
        return r'\PhasePlate{'+f['id']+'}{第'+f['id'][:2]+'册 '+tex(f['number'])+'}{'+tex(title)+'}{'+tex(note)+'}'
    for i, title in enumerate(GROUPS,1):
        annex.append(r'\Needspace{75mm}\section{'+title+'}')
        sub = [f for f in entries if f['id'].startswith(f'{i:02}-') and f['id'] not in REPLACE.values()]
        while sub:
            a = sub.pop(0)
            if sub and all(not f['wide'] and f['width'] >= 1.19*f['height'] for f in [a,sub[0]]):
                annex.append(r'\EvidencePair{}{'+plate(a)+'}{'+plate(sub.pop(0))+'}')
            else:
                annex.append(plate(a))
    (job / 'phase-plates.tex').write_text('\n'.join(annex),encoding='utf-8')


def finish(pdf, qa, *, publish=False):
    output = pdf.parent / FINAL_REPORT_NAME
    companion = output.with_suffix('.docx')
    # The largest report uses ~180 dpi, with PNG (not lossy JPEG) inside Word.
    word(pdf, companion, '期末研究报告：航班延误传播与周转缓冲配置', scale=2.5)
    qa['word_sha256'] = sha256(companion.read_bytes()).hexdigest()
    if publish:
        for source in (pdf, companion):
            target = (REPORTS / FINAL_REPORT_NAME).with_suffix(source.suffix)
            staged = target.with_suffix(source.suffix+'.tmp')
            shutil.copyfile(source,staged); staged.replace(target)
    return companion


def main():
    from src.research import edition as e
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reuse-charts',action='store_true');p.add_argument('--publish',action='store_true')
    p.add_argument('--pdf-only',action='store_true');a=p.parse_args()
    if a.pdf_only and a.publish:p.error('The PDF and Word must be updated together')
    e.BUILD.mkdir(parents=True, exist_ok=True)
    atlas=e.build_dense(e.build_review_plates(e.build_plates(e.editorialize(e.build_atlas()))))
    content,docs,ids,body=e.catalog(atlas)
    if not a.reuse_charts:e.render_charts(atlas,only=ids[5])
    snapshot=e.load(e.AUDIT/'scan.json')['frozen_snapshot']
    metrics=e.document_sources(atlas,{},body,snapshot,ids)
    qa=e.build_pdfs(atlas,{5:ids[5]},metrics)['05']
    qa.update(stage_artwork=len(plates()), main_replacements=REPLACE)
    if not a.pdf_only:finish(e.BUILD/'05.pdf',qa,publish=a.publish)
    (e.BUILD/'final-study-audit.json').write_text(json.dumps(qa,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__ == '__main__':
    main()
