"""Publish allowlisted report editions and their matching editable files to Pages."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

import fitz

from src.project_paths import ROOT, BUILD, REPORTS, REPORT_NAMES
from src.course_reports import SOURCE, FIGURE_SOURCE, WORK, REPORT_ART, PRINT_REFINEMENTS
from src.course_site import LANDSCAPE_ASSETS, site_files
from src.research.pages_release import ALLOWED_ASSETS, API, BRANCH, REPO, WEB, credential

SITE = BUILD / 'workbench'
FINAL_PROOF = BUILD / 'research' / 'editorial' / 'public'


def encoded(data):
    """Serialize release metadata in a stable UTF-8 form for GitHub's API."""
    return json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def git_blob(data):
    """Calculate the object ID GitHub assigns to a Git blob with these bytes."""
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()

FINAL_SOURCES=('src/word_fonts.py','README.md','docs/data-dictionary.md','src/course_release.py',
               'src/research/edition.py','src/research/edition_narrative.py','src/research/edition_workpapers.py',
               'src/research/dense_plates.py','src/research/editorial_style.py','src/research/editorial_text.py','src/research/editorial_appendix.py','src/research/final_report.py',
               'docs/publication/final-study-body.tex',
               'src/research/final_study.py','src/research/final_vectors.py','src/research/fixed_word.py',
               'src/research/report_chart_release.py','src/research/pages_release.py','docs/publication/editorial-study.tex',
               'docs/publication/final-study/README.md','tests/verify_final_study.py',
               'tests/verify_workbench.py','tests/verify_layout.py','docs/reproduce.md')

EDITIONS=('index.html','workbench.html','workbench.js','workbench.css','course-reports.css','airport.js',*LANDSCAPE_ASSETS)
TEXT=('README.md','.gitignore','requirements.txt','docs/course/submission.md','docs/reproduce.md',
      'src/course_reports.py','src/course_word.py','src/course_site.py','src/course_release.py','src/course_chart_details.py',
      'src/import_course_reports.py','src/research/edition.py','src/research/pages_release.py',
      'scripts/update-publication.ps1','tests/verify_course_reports.py','tests/verify_course_site.py',
      'tests/verify_landing.py','tests/verify_workbench.py','tests/verify_final_study.py',
      'src/research/final_study.py','docs/publication/final-study/artwork.json',
      'docs/publication/final-study-body.tex','docs/publication/editorial-study.tex','docs/publication/final-study/README.md',
      'docs/audit/editorial-review.md')


def checksum(data): return hashlib.sha256(data).hexdigest()


def workbench_files():
    p=ROOT/'web/edition'
    files={('assets/' if file.endswith(('.js','.css')) else '')+file:(p/file).read_bytes() for file in EDITIONS}
    for key in ALLOWED_ASSETS:
        if key!='catalog.js' and f'assets/{key}' not in files:
            files[f'assets/{key}']=(SITE/'assets'/key).read_bytes()
    return files


def public_files(*, labs_only=False, report_only=None):
    files={} if report_only=='05' else site_files()
    if report_only and labs_only:
        raise ValueError('Choose either --labs-only or --report-only, not both')
    if report_only and report_only!='05':
        files={p:b for p,b in files.items() if p=='course-reports.html'}
    reports={}
    if labs_only:
        keep={'assets/final-plates.js','assets/course-reports.css',*(f'assets/{name}' for name in LANDSCAPE_ASSETS)}
        files={p:b for p,b in files.items() if p not in keep
               and not p.startswith('docs/publication/course-reports/covers/05-')}
    elif not report_only:
        files.update(workbench_files())
    if report_only:
        indexes=[int(report_only)]
    else:
        indexes=range(1,5) if labs_only else range(1,6)
    for i in indexes:
        name=REPORT_NAMES[i-1]
        key=f'{i:02}'
        stem=FINAL_PROOF/key if key=='05' else WORK/'public'/key
        word_stem=FINAL_PROOF/name if key=='05' else stem
        pdf=stem.with_suffix('.pdf').read_bytes();docx=word_stem.with_suffix('.docx').read_bytes()
        with fitz.open(stream=pdf) as doc:
            if 'dvipdfmx' not in doc.metadata['producer']: raise ValueError(f'Uncompiled report {key}')
            cover_refs=doc[0].get_images(full=True)
            if len(cover_refs)!=1: raise ValueError(f'Expected public cover: {key}')
            public_cover=doc.extract_image(cover_refs[0][0])['image']
            if checksum(public_cover)!=checksum((SOURCE/'covers'/f'{key}-front.jpg').read_bytes()):
                raise ValueError(f'Unverified public cover: {key}')
            if key=='05':
                text=''.join(''.join(page.get_text().split()) for page in doc)
                from src.research.final_study import ANNEX_KEEP
                if any('补充图'+fig not in text for fig in ANNEX_KEEP):
                    raise ValueError('The fifth report lacks the integrated vector supplements')
                back_refs=doc[-1].get_images(full=True)
                if len(back_refs)!=1 or checksum(doc.extract_image(back_refs[0][0])['image'])!=checksum((SOURCE/'covers/05-back.jpg').read_bytes()):
                    raise ValueError('Unverified public back cover: 05')
            p=f'publication/{key}.pdf'
            pages=len(doc)
        from src.word_fonts import embedded_faces
        embedded_faces(word_stem.with_suffix('.docx'), study=(i==5))
        w=f'reports/{name}.docx'
        reports[str(i)]=dict(path=p,pages=pages,sha256=checksum(pdf),word=w,word_sha256=checksum(docx))
        files[p]=files[f'reports/{name}.pdf']=pdf
        files[w]=docx
    if not report_only:
        from src.course_pdf_index import index
        page_index = index(WORK/'public')
        for key, entry in page_index.items():
            if entry['sha256'] != reports[key]['sha256']:
                raise ValueError('Course page index refers to another PDF edition')
        files['assets/course-pdf-pages.js'] = b'window.COURSE_PDF_INDEX=' + encoded(page_index) + b';\n'
        files['web/edition/course-pdf-pages.json'] = (ROOT/'web/edition/course-pdf-pages.json').read_bytes()
    if not report_only and not labs_only:
        scan = json.loads((ROOT/'data/research/audit/scan.json').read_text(encoding='utf-8'))
        files['docs/audit/public-reports.json'] = encoded({
            'snapshot': scan['frozen_snapshot'],
            'sha256': {f'reports/{name}.pdf': reports[str(i)]['sha256']
                       for i, name in enumerate(REPORT_NAMES, 1)},
        }) + b'\n'
        for name in EDITIONS:
            files['web/edition/'+name]=(ROOT/'web/edition'/name).read_bytes()
        for name in set(TEXT + FINAL_SOURCES + ('src/course_pdf_index.py', 'src/research/report_charts.py',
                                                'tests/measure_page_density.py', 'AGENTS.md', 'src/analyze.py',
                                                'src/research/estimate.py', 'src/research/model.py', 'src/research/replay.py')):
            files[name]=(ROOT/name).read_bytes()
        for path in (SOURCE/'README.md', SOURCE/'course-layout.tex', SOURCE/'heatmap-colors.json',
                     *(SOURCE/f'0{i}.json' for i in range(1,5)),
                     *sorted((SOURCE/'chart-data').glob('*.json')), *sorted(FIGURE_SOURCE.glob('*.svg'))):
            files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    elif report_only=='05':
        for name in FINAL_SOURCES:
            files[name]=(ROOT/name).read_bytes()
    return files,reports


def api_request(token):
    base=f'{API}/repos/{REPO}/'
    headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json',
             'X-GitHub-Api-Version':'2022-11-28','User-Agent':'Course-report-publication'}
    def request(method,path,body=None):
        r=Request(base+path,data=None if body is None else encoded(body),headers=headers,method=method)
        for attempt in range(5):
            try:
                with urlopen(r,timeout=100) as response:return json.load(response)
            except HTTPError as ex:
                detail=ex.read(1500).decode('utf-8','replace')
                transient=ex.code in {429,500,502,503,504} or ex.code==403 and 'secondary rate limit' in detail
                if not transient or attempt==4: raise RuntimeError(f'{path}: GitHub HTTP {ex.code}: {detail}') from None
                time.sleep(int(ex.headers.get('Retry-After','0') or '0') or (62 if ex.code in {403,429} else 2**attempt))
            except (OSError,URLError) as ex:
                if attempt==4: raise RuntimeError(f'{path}: {ex}') from None
                time.sleep(2**attempt)
    return request


def keep_final_gallery(current, revised):
    """Change only the first four sections, retaining the already-published fifth."""
    first=b'<section class="report" id="report-01"'
    fifth=b'<section class="report" id="report-05"'
    if any(html.count(tag) != 1 for html in (current,revised) for tag in (first,fifth)):
        raise ValueError('Unexpected public gallery sections')
    prefix,current_sections=current.split(first,1)
    _,old_final=current_sections.split(fifth,1)
    _,revised_sections=revised.split(first,1)
    new_labs,_=revised_sections.split(fifth,1)
    return prefix+first+new_labs+fifth+old_final


def keep_report_section(current, revised, key):
    """Replace exactly one report card and retain every other published section."""
    marker=f'<section class="report" id="report-{key}"'.encode()
    later=f'<section class="report" id="report-{int(key)+1:02}"'.encode()
    if any(data.count(marker)!=1 for data in (current,revised)):
        raise ValueError(f'Expected one report-{key} gallery section')
    if any(data.count(later)!=1 for data in (current,revised)):
        raise ValueError(f'Expected the next report section after report-{key}')
    prefix,old=current.split(marker,1)
    old_section,tail=old.split(later,1)
    _,new=revised.split(marker,1)
    new_section,_=new.split(later,1)
    return prefix+marker+new_section+later+tail


def publish(files, reports, *, labs_only=False, report_only=None):
    request=api_request(credential()); get=lambda p:request('GET',p); post=lambda p,d:request('POST',p,d)
    pages=get('pages')
    if pages.get('source')!={'branch':BRANCH,'path':'/'} or pages['html_url']!=WEB: raise ValueError('Unexpected public Pages source')
    branch=f'git/refs/heads/{BRANCH}'; head=get(branch)['object']['sha']
    old_tree=get(f'git/commits/{head}')['tree']['sha']
    old=get(f'git/trees/{old_tree}?recursive=1');assert not old['truncated']
    old_files={row['path']:row['sha'] for row in old['tree'] if row['type']=='blob'}
    def read_old(p): return base64.b64decode(get(f'git/blobs/{old_files[p]}')['content'])
    manifest=json.loads(read_old('publication/manifest.json'))
    if report_only and report_only!='05':
        files['course-reports.html']=keep_report_section(read_old('course-reports.html'),files['course-reports.html'],report_only)
    elif labs_only:
        files['course-reports.html']=keep_final_gallery(read_old('course-reports.html'),files['course-reports.html'])
    manifest['reports'].update(reports)
    catalog=read_old('assets/catalog.js')
    catalog,n=re.subn(rb'window\.REPORT_FILES=.*?;\s*$',b'window.REPORT_FILES='+encoded(manifest['reports'])+b';\n',catalog,flags=re.S)
    if n!=1: raise ValueError('Expected the existing report navigation metadata')
    if '5' in reports:
        # The supplemental targets are physical page numbers tied to the
        # exact PDF. Change them in the very same commit as the downloads.
        from src.research.final_study import supplement_page_index
        index = supplement_page_index(FINAL_PROOF/'05.pdf', require_all=True)
        if index['sha256'] != reports['5']['sha256']:
            raise ValueError('Supplement page index refers to another PDF edition')
        prefix = b'window.FLIGHT_EDITION='
        edition, report_files = catalog.split(b'\nwindow.REPORT_FILES=', 1)
        if not edition.startswith(prefix) or not edition.endswith(b';'):
            raise ValueError('Expected the existing workbench catalogue')
        workbench = json.loads(edition[len(prefix):-1])
        workbench['finalSupplements'] = index
        catalog = prefix + encoded(workbench) + b';\nwindow.REPORT_FILES=' + report_files
    files['assets/catalog.js']=catalog
    if report_only=='01':
        for name in ('src/course_reports.py','src/course_word.py','src/course_release.py','tests/verify_course_reports.py'):
            files[name]=(ROOT/name).read_bytes()
        for p in (SOURCE/'01.json',SOURCE/'course-layout.tex'):
            files[p.relative_to(ROOT).as_posix()]=p.read_bytes()
    elif labs_only:
        for p in ('src/course_reports.py','src/course_word.py','src/word_fonts.py','src/course_site.py',
                  'src/course_release.py','src/course_chart_details.py',
                  'src/import_course_reports.py','tests/verify_course_reports.py'):
            files[p]=(ROOT/p).read_bytes()
        for p in [SOURCE/'README.md',SOURCE/'course-layout.tex',SOURCE/'heatmap-colors.json',
                  *(SOURCE/f'0{i}.json' for i in range(1,5)),
                  *sorted((SOURCE/'chart-data').glob('*.json')),
                  *sorted(FIGURE_SOURCE.glob('*.svg')),
                  *(REPORT_ART/f'{key}.svg' for key in PRINT_REFINEMENTS)]:
            files[p.relative_to(ROOT).as_posix()]=p.read_bytes()
    elif report_only == '05':
        # public_files() already added the final-report source allowlist; do not
        # copy the course-report tree or workbench during a fifth-report release.
        pass
    else:
        for p in TEXT:
            files[p]=(ROOT/p).read_bytes()
        for p in EDITIONS:
            files['web/edition/'+p]=(ROOT/'web/edition'/p).read_bytes()
        for p in SOURCE.rglob('*'):
            if p.is_file(): files[p.relative_to(ROOT).as_posix()]=p.read_bytes()
    manifest['files'].update({p:checksum(data) for p,data in files.items()})
    manifest.pop('release',None);manifest['release']=checksum(encoded(manifest))[:16]
    files['publication/manifest.json']=encoded(manifest)+b'\n'
    forbidden=('.build/','data/raw/','data/warehouse/','封面封底/')
    assert all(not p.startswith(forbidden) and len(data)<26*1024**2 for p,data in files.items())
    desired={p:git_blob(data) for p,data in files.items()}
    changed={p:files[p] for p in files if old_files.get(p)!=desired[p]}
    if not changed: return head,manifest
    by_sha={desired[p]:(p,data) for p,data in changed.items() if desired[p] not in set(old_files.values())}
    text=[]; binary=[]
    for sha,(path,data) in by_sha.items():
        if len(data)<860000 and Path(path).suffix not in {'.pdf','.docx','.jpg','.webp','.woff2'}:
            text.append((sha,path,data))
        else: binary.append((sha,path,data))
    print(f'Commit base {head[:12]}: {len(changed)} updated paths; {len(text)} text and {len(binary)} binary objects',flush=True)
    def send(record):
        sha,path,data=record
        result=post('git/blobs',dict(encoding='base64',content=base64.b64encode(data).decode('ascii')))
        if result['sha']!=sha: raise RuntimeError(f'Blob mismatch: {path}')
        print(f'Uploaded {path}',flush=True)
    def batches():
        batch=[];size=0
        for record in text:
            length=len(record[2]);
            if batch and size+length>2_200_000:
                yield batch; batch=[];size=0
            batch.append(record);size+=length
        if batch: yield batch
    def send_batch(batch):
        entries=[dict(path=str(i),mode='100644',type='blob',content=data.decode('utf-8')) for i,(_,_,data) in enumerate(batch)]
        result=post('git/trees',dict(tree=entries)); hashes={v['path']:v['sha'] for v in result['tree']}
        if any(hashes.get(str(i))!=sha for i,(sha,_,_) in enumerate(batch)): raise RuntimeError('Text object digest mismatch')
        print(f'Uploaded {len(batch)} text objects',flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs=[pool.submit(send_batch,b) for b in batches()]+[pool.submit(send,r) for r in binary]
        for job in jobs:job.result()
    tree=[dict(path=p,mode='100644',type='blob',sha=desired[p]) for p in changed]
    target=post('git/trees',dict(base_tree=old_tree,tree=tree))['sha']
    proof=get(f'git/trees/{target}?recursive=1'); observed={x['path']:x['sha'] for x in proof['tree']}
    if proof['truncated'] or any(observed.get(p)!=sha for p,sha in desired.items()):raise RuntimeError('Remote tree failed byte-for-byte verification')
    if get(branch)['object']['sha']!=head:raise RuntimeError('Remote main advanced; no files were replaced')
    message=(f'Update report {report_only} and its editable Word companion' if report_only
             else 'Publish reflowed experiment reports and editable Word companions' if labs_only
             else 'Publish final study and synchronize all five report downloads')
    commit=post('git/commits',dict(message=message,tree=target,parents=[head]))['sha']
    response=request('PATCH',branch,dict(sha=commit,force=False))
    if response['object']['sha']!=commit:raise RuntimeError('Unexpected branch head after publication')
    print(f'Updated GitHub main: {commit}',flush=True)
    return commit,manifest


def verify_web(manifest, attempts=21):
    revision='?course='+manifest['release']; check=['index.html','workbench.html','course-reports.html','assets/course-routes.js','assets/catalog.js','assets/final-plates.js','assets/workbench.css','assets/workbench.js','assets/course-pdf-pages.js',
           *[v['path'] for v in manifest['reports'].values()],*[v['word'] for v in manifest['reports'].values()],
           'docs/publication/course-reports/covers/05-front.jpg','docs/publication/course-reports/covers/05-back.jpg']
    def verify(path):
        with urlopen(WEB+quote(path)+revision,timeout=65) as r: return checksum(r.read())==manifest['files'][path]
    for attempt in range(attempts):
        try:
            with urlopen(WEB+'publication/manifest.json'+revision,timeout=15) as r:
                if json.load(r)['release']==manifest['release']:
                    with ThreadPoolExecutor(max_workers=5) as pool:
                        if all(pool.map(verify,check)) and all(pool.map(verify,sorted(p for p in manifest['files'] if p.startswith('docs/publication/course-reports/figures/')))):
                            return True
        except (OSError,ValueError,KeyError):pass
        if attempt+1<attempts:time.sleep(10)
    return False


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--push',action='store_true')
    parser.add_argument('--labs-only',action='store_true',help='Use verified --public outputs for 01–04; retain the published 05')
    parser.add_argument('--report-only',choices=['01','02','03','04','05'],help='Publish only the specified report without replacing other reports or interactive data')
    a=parser.parse_args()
    files,reports=public_files(labs_only=a.labs_only,report_only=a.report_only)
    if a.push:
        commit,manifest=publish(files,reports,labs_only=a.labs_only,report_only=a.report_only)
        receipt=WORK/'receipt.json'; payload=dict(commit=commit,pages=False,manifest=manifest)
        receipt.write_bytes(encoded(payload))
        payload['pages']=verify_web(manifest);receipt.write_bytes(encoded(payload))
        if not payload['pages']:raise SystemExit('GitHub main was updated; Pages has not been verified yet.')
        print(f'Verified all five pairs of Pages downloads and all 86 shared SVGs: {WEB}course-reports.html',flush=True)
    else: print(f'{len(files)} public assets verified; use --push to update GitHub')


if __name__=='__main__':main()
