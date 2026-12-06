"""Publish course report downloads and their shared SVG gallery."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

import fitz

from src.course_reports import WORK, SOURCE, REPORT_ART, PRINT_REFINEMENTS
from src.course_site import site_files
from src.project_paths import ROOT, REPORT_NAMES, REPORTS
from src.research.pages_release import API, WEB, REPO, BRANCH, SITE, ALLOWED_ASSETS, credential, encoded, git_blob

EDITIONS=('index.html','workbench.html','workbench.js','workbench.css','course-reports.css','airport.js')
TEXT=('README.md','.gitignore','requirements.txt','docs/course/submission.md','docs/reproduce.md',
      'src/course_reports.py','src/course_word.py','src/course_site.py','src/course_release.py','src/course_chart_details.py',
      'src/import_course_reports.py','src/research/edition.py','src/research/pages_release.py',
      'scripts/update-publication.ps1','tests/verify_course_reports.py','tests/verify_course_site.py',
      'tests/verify_landing.py','tests/verify_workbench.py','tests/verify_final_study.py',
      'src/research/final_study.py','docs/publication/final-study/artwork.json',
      'docs/publication/final-study-body.tex','docs/publication/editorial-study.tex','docs/publication/final-study/README.md')


def checksum(data): return hashlib.sha256(data).hexdigest()


def workbench_files():
    p=ROOT/'web/edition'
    files={('assets/' if file.endswith(('.js','.css')) else '')+file:(p/file).read_bytes() for file in EDITIONS}
    for key in ALLOWED_ASSETS:
        if key!='catalog.js' and f'assets/{key}' not in files:
            files[f'assets/{key}']=(SITE/'assets'/key).read_bytes()
    return files


def public_files(*, labs_only=False):
    files=site_files()
    reports={}
    if labs_only:
        files={p:b for p,b in files.items() if p not in {'assets/final-plates.js', 'assets/course-reports.css'}
               and not p.startswith('docs/publication/course-reports/covers/05-')}
    else:
        files.update(workbench_files())
    names=REPORT_NAMES[:4] if labs_only else REPORT_NAMES
    for i,name in enumerate(names,1):
        key=f'{i:02}'
        stem=WORK/'public'/key if labs_only else REPORTS/name
        pdf=stem.with_suffix('.pdf').read_bytes();docx=stem.with_suffix('.docx').read_bytes()
        with fitz.open(stream=pdf) as doc:
            if 'dvipdfmx' not in doc.metadata['producer']: raise ValueError(f'Uncompiled report {key}')
            cover_refs=doc[0].get_images(full=True)
            if len(cover_refs)!=1: raise ValueError(f'Expected public cover: {key}')
            public_cover=doc.extract_image(cover_refs[0][0])['image']
            if checksum(public_cover)!=checksum((SOURCE/'covers'/f'{key}-front.jpg').read_bytes()):
                raise ValueError(f'Unverified public cover: {key}')
            if key=='05' and not any('阶段研究图证' in row[1] for row in doc.get_toc()):
                raise ValueError('The fifth report lacks the merged plates')
            p=f'publication/{key}.pdf'
            pages=len(doc)
        w=f'reports/{name}.docx'
        reports[str(i)]=dict(path=p,pages=pages,sha256=checksum(pdf),word=w,word_sha256=checksum(docx))
        files[p]=files[f'reports/{name}.pdf']=pdf
        files[w]=docx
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


def publish(files, reports, *, labs_only=False):
    request=api_request(credential()); get=lambda p:request('GET',p); post=lambda p,d:request('POST',p,d)
    pages=get('pages')
    if pages.get('source')!={'branch':BRANCH,'path':'/'} or pages['html_url']!=WEB: raise ValueError('Unexpected public Pages source')
    branch=f'git/refs/heads/{BRANCH}'; head=get(branch)['object']['sha']
    old_tree=get(f'git/commits/{head}')['tree']['sha']
    old=get(f'git/trees/{old_tree}?recursive=1');assert not old['truncated']
    old_files={row['path']:row['sha'] for row in old['tree'] if row['type']=='blob'}
    def read_old(p): return base64.b64decode(get(f'git/blobs/{old_files[p]}')['content'])
    manifest=json.loads(read_old('publication/manifest.json'))
    if labs_only:
        files['course-reports.html']=keep_final_gallery(read_old('course-reports.html'),files['course-reports.html'])
    manifest['reports'].update(reports)
    catalog=read_old('assets/catalog.js')
    catalog,n=re.subn(rb'window\.REPORT_FILES=.*?;\s*$',b'window.REPORT_FILES='+encoded(manifest['reports'])+b';\n',catalog,flags=re.S)
    if n!=1: raise ValueError('Expected the existing report navigation metadata')
    files['assets/catalog.js']=catalog
    manifest['files'].update({p:checksum(data) for p,data in files.items()})
    manifest.pop('release',None);manifest['release']=checksum(encoded(manifest))[:16]
    files['publication/manifest.json']=encoded(manifest)+b'\n'
    if labs_only:
        for p in ('src/course_reports.py','src/course_word.py','src/course_release.py',
                  'src/course_chart_details.py','tests/verify_course_reports.py'):
            files[p]=(ROOT/p).read_bytes()
        for p in [SOURCE/'README.md',SOURCE/'course-layout.tex',SOURCE/'heatmap-colors.json',
                  *(SOURCE/f'0{i}.json' for i in range(1,5)),
                  *sorted((SOURCE/'chart-data').glob('*.json')),
                  *(REPORT_ART/f'{key}.svg' for key in PRINT_REFINEMENTS)]:
            files[p.relative_to(ROOT).as_posix()]=p.read_bytes()
    else:
        for p in TEXT:
            files[p]=(ROOT/p).read_bytes()
        for p in EDITIONS:
            files['web/edition/'+p]=(ROOT/'web/edition'/p).read_bytes()
        for p in SOURCE.rglob('*'):
            if p.is_file(): files[p.relative_to(ROOT).as_posix()]=p.read_bytes()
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
    message=('Publish reflowed experiment reports and editable Word companions' if labs_only
             else 'Publish final study and synchronize all five report downloads')
    commit=post('git/commits',dict(message=message,tree=target,parents=[head]))['sha']
    response=request('PATCH',branch,dict(sha=commit,force=False))
    if response['object']['sha']!=commit:raise RuntimeError('Unexpected branch head after publication')
    print(f'Updated GitHub main: {commit}',flush=True)
    return commit,manifest


def verify_web(manifest, attempts=21):
    revision='?course='+manifest['release']; check=['index.html','workbench.html','course-reports.html','assets/course-routes.js','assets/final-plates.js','assets/workbench.css','assets/workbench.js',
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
    a=parser.parse_args()
    files,reports=public_files(labs_only=a.labs_only)
    if a.push:
        commit,manifest=publish(files,reports,labs_only=a.labs_only)
        receipt=WORK/'receipt.json'; payload=dict(commit=commit,pages=False,manifest=manifest)
        receipt.write_bytes(encoded(payload))
        payload['pages']=verify_web(manifest);receipt.write_bytes(encoded(payload))
        if not payload['pages']:raise SystemExit('GitHub main was updated; Pages has not been verified yet.')
        print(f'Verified all five pairs of Pages downloads and all 86 shared SVGs: {WEB}course-reports.html',flush=True)
    else: print(f'{len(files)} public assets verified; use --push to update GitHub')


if __name__=='__main__':main()
