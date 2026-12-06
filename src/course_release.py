"""Publish the four public course reports and SVG gallery without replacing the final study."""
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

from src.course_reports import WORK, SOURCE
from src.course_site import site_files, KEYS
from src.project_paths import ROOT, LAB_REPORT_NAMES
from src.research.pages_release import API, WEB, REPO, BRANCH, credential, encoded, git_blob

EDITIONS=('index.html','workbench.html','workbench.js','course-reports.css')
TEXT=('README.md','.gitignore','requirements.txt','docs/course/submission.md','docs/reproduce.md',
      'src/course_reports.py','src/course_site.py','src/course_release.py','src/course_chart_details.py',
      'src/import_course_reports.py','src/research/edition.py','src/research/pages_release.py',
      'scripts/update-publication.ps1','tests/verify_course_reports.py','tests/verify_course_site.py',
      'tests/verify_landing.py','tests/verify_workbench.py')


def checksum(data): return hashlib.sha256(data).hexdigest()


def workbench_files():
    p=ROOT/'web/edition'
    return {('assets/' if file.endswith(('.js','.css')) else '')+file:(p/file).read_bytes() for file in EDITIONS}


def public_files():
    files=site_files(); files.update(workbench_files())
    reports={}
    for key,name in zip(KEYS,LAB_REPORT_NAMES):
        pdf=(WORK/'public'/f'{key}.pdf').read_bytes();docx=(WORK/'public'/f'{key}.docx').read_bytes()
        with fitz.open(stream=pdf) as doc:
            if 'dvipdfmx' not in doc.metadata['producer']: raise ValueError(f'Uncompiled report {key}')
            cover_refs=doc[0].get_images(full=True)
            if len(cover_refs)!=1: raise ValueError(f'Expected public cover: {key}')
            public_cover=doc.extract_image(cover_refs[0][0])['image']
            if checksum(public_cover)!=checksum((SOURCE/'covers'/f'{key}-front.jpg').read_bytes()):
                raise ValueError(f'Unverified public cover: {key}')
            p=f'publication/{key}.pdf'; reports[str(int(key))]=dict(path=p,pages=len(doc),sha256=checksum(pdf))
        files[p]=files[f'reports/{name}.pdf']=pdf
        files[f'reports/{name}.docx']=docx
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


def publish(files, reports):
    request=api_request(credential()); get=lambda p:request('GET',p); post=lambda p,d:request('POST',p,d)
    pages=get('pages')
    if pages.get('source')!={'branch':BRANCH,'path':'/'} or pages['html_url']!=WEB: raise ValueError('Unexpected public Pages source')
    branch=f'git/refs/heads/{BRANCH}'; head=get(branch)['object']['sha']
    old_tree=get(f'git/commits/{head}')['tree']['sha']
    old=get(f'git/trees/{old_tree}?recursive=1');assert not old['truncated']
    old_files={row['path']:row['sha'] for row in old['tree'] if row['type']=='blob'}
    def read_old(p): return base64.b64decode(get(f'git/blobs/{old_files[p]}')['content'])
    manifest=json.loads(read_old('publication/manifest.json'))
    manifest['reports'].update(reports)
    catalog=read_old('assets/catalog.js')
    catalog,n=re.subn(rb'window\.REPORT_FILES=.*?;\s*$',b'window.REPORT_FILES='+encoded(manifest['reports'])+b';\n',catalog,flags=re.S)
    if n!=1: raise ValueError('Expected the existing report navigation metadata')
    files['assets/catalog.js']=catalog
    manifest['files'].update({p:checksum(data) for p,data in files.items()})
    manifest.pop('release',None);manifest['release']=checksum(encoded(manifest))[:16]
    files['publication/manifest.json']=encoded(manifest)+b'\n'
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
        if len(data)<860000 and Path(path).suffix not in {'.pdf','.docx','.jpg'}:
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
    commit=post('git/commits',dict(message='Publish the four course reports and synchronized SVG gallery',tree=target,parents=[head]))['sha']
    response=request('PATCH',branch,dict(sha=commit,force=False))
    if response['object']['sha']!=commit:raise RuntimeError('Unexpected branch head after publication')
    print(f'Updated GitHub main: {commit}',flush=True)
    return commit,manifest


def verify_web(manifest, attempts=21):
    revision='?course='+manifest['release']; check=['index.html','workbench.html','course-reports.html','assets/course-routes.js',
           *[f'publication/{k}.pdf' for k in KEYS],*[f'reports/{n}.docx' for n in LAB_REPORT_NAMES]]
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
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--push',action='store_true');a=parser.parse_args()
    files,reports=public_files()
    if a.push:
        commit,manifest=publish(files,reports)
        receipt=WORK/'receipt.json'; payload=dict(commit=commit,pages=False,manifest=manifest)
        receipt.write_bytes(encoded(payload))
        payload['pages']=verify_web(manifest);receipt.write_bytes(encoded(payload))
        if not payload['pages']:raise SystemExit('GitHub main was updated; Pages has not been verified yet.')
        print(f'Verified Pages downloads and all 86 SVGs: {WEB}course-reports.html',flush=True)
    else: print(f'{len(files)} public assets verified; use --push to update GitHub')


if __name__=='__main__':main()
