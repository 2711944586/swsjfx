"""Prepare and optionally publish the allowlisted report workbench to GitHub Pages.

Uses the configured Git credential helper without displaying the token.  Updates only
release-owned paths, with a non-forced ref update on the configured Pages source.
"""

import argparse
import base64
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import subprocess
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from src.project_paths import BUILD
from .edition import FEATURED, PHOTO_ASSETS, PLATE_ASSETS

REPO = '2711944586/swsjfx'
BRANCH = 'main'
SITE = BUILD / 'workbench'
PACKAGE = BUILD / 'pages'
AUDIT = BUILD / 'research' / 'editorial' / 'edition-audit.json'
ALLOWED_ASSETS = ('catalog.js','plotly.min.js','plotly-basic.min.js','plotly-basic-LICENSE.txt','surface.js','three-LICENSE.txt','three.min.js','workbench.css','workbench.js','airport.js','space-grotesk.woff2','jetbrains-mono.woff2','noto-sans-sc.woff2','noto-serif-sc.woff2','font-LICENSE.txt',*PHOTO_ASSETS,*PLATE_ASSETS,*(f'tile-{fid}.webp' for fid in FEATURED))
API = 'https://api.github.com'
WEB = 'https://2711944586.github.io/swsjfx/'


def encoded(data):
    return json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def git_blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


def prepare(*, from_build=False, frontend_only=False):
    audit = json.loads(AUDIT.read_text(encoding='utf-8'))
    root = audit['snapshot']
    keys = [f['ident'] for f in audit['figures']]
    script=(SITE/'assets'/'catalog.js').read_text(encoding='utf-8')
    edition=script.split('\nwindow.REPORT_FILES=',1)[0]
    published=json.loads(edition.removeprefix('window.FLIGHT_EDITION=').strip().removesuffix(';'))
    if len(keys)<88 or keys!=[row['id'] for row in published['charts']] or published['snapshot']!=root or len(set(keys))!=len(keys) or any(not re.fullmatch(r'[PABSMED]\d{2}',k) for k in keys):
        raise ValueError('Unexpected public chart identifiers')
    files = {'index.html': (SITE/'index.html').read_bytes(), 'workbench.html': (SITE/'workbench.html').read_bytes(), '.nojekyll': b''}
    for key in ALLOWED_ASSETS:
        files[f'assets/{key}'] = (SITE/'assets'/key).read_bytes()
    for key in keys:
        path = f'charts/{key}.js'
        data = (SITE/path).read_bytes()
        if any(x in data for x in (b'data/raw/', b'data/warehouse/', b'.parquet/', b'Authorization: Bearer ')):
            raise ValueError(f'Unexpected private path or credential in {path}')
        files[path] = data
    deployed = None
    if frontend_only:
        with urlopen(WEB+'publication/manifest.json', timeout=20) as response:
            deployed = json.load(response)
        if deployed['snapshot']!=root or deployed['charts']!=len(keys) or (
            {p:h for p,h in deployed['files'].items() if p.startswith('charts/')} !=
            {p:checksum(data) for p,data in files.items() if p.startswith('charts/')}
        ):
            raise ValueError('Chart data changed; frontend-only publication stopped')
    from src.course_release import public_files
    course, reports = public_files()
    files.update(course)
    if deployed is not None and deployed['reports'] != reports:
        raise ValueError('Local and deployed report digests differ; use the full report release')
    if from_build:
        final_audit=AUDIT.parent/'final-study-audit.json'
        checked=json.loads(final_audit.read_text(encoding='utf-8')) if final_audit.exists() else audit['reports']['05']
        if any(checked[k]!=reports['5'][k] for k in ('sha256','word_sha256')):
            raise ValueError('Promote the verified local PDF and Word together before staging Pages')
    files['assets/catalog.js'] = edition.encode('utf-8') + b'\nwindow.REPORT_FILES=' + encoded(reports) + b';\n'
    # A frontend publication must retain entries owned by the course-report release.
    hashes = dict(deployed['files']) if deployed else {}
    hashes.update({k:checksum(v) for k,v in files.items()})
    manifest = dict(snapshot=root,reports=reports,charts=len(keys),files=dict(sorted(hashes.items())))
    manifest['release'] = checksum(encoded(manifest))[:16]
    files['publication/manifest.json'] = encoded(manifest) + b'\n'
    for rel,data in files.items():
        path=PACKAGE/rel
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
    print(f"Prepared {len(files)} public files, release {manifest['release']}",flush=True)
    return files,manifest


def credential():
    result = subprocess.run(['git','-c','credential.interactive=never','credential','fill'],
        input=f'protocol=https\nhost=github.com\npath={REPO}.git\n\n',text=True,capture_output=True,check=False,
        env={**os.environ,'GIT_TERMINAL_PROMPT':'0','GCM_INTERACTIVE':'Never'},timeout=15)
    fields = dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
    if result.returncode or not fields.get('password'):
        raise RuntimeError('No authenticated GitHub credential is available')
    return fields['password']


def publish(files, manifest, *, frontend_only=False):
    headers={'Authorization':'Bearer '+credential(),'Accept':'application/vnd.github+json','Content-Type':'application/json',
             'X-GitHub-Api-Version':'2022-11-28','User-Agent':'Flight-study-release'}

    def api(path, body=None, method=None):
        url=f'{API}/repos/{REPO}/{path}'
        req=Request(url, None if body is None else encoded(body), headers=headers, method=method)
        try:
            with urlopen(req, timeout=60) as response:
                return json.load(response)
        except HTTPError as exc:
            details=exc.read().decode('utf-8',errors='replace')
            message=json.loads(details).get('message','') if details.startswith('{') else ''
            raise RuntimeError(f'{path}: GitHub HTTP {exc.code} {message}') from None

    pages=api('pages')
    if pages.get('source')!={'branch':BRANCH,'path':'/'} or pages['html_url']!=WEB:
        raise RuntimeError('Unexpected Pages source; no publication performed')
    head=api(f'git/ref/heads/{BRANCH}')['object']['sha']
    tree=api(f'git/commits/{head}')['tree']['sha']
    baseline=api(f'git/trees/{tree}?recursive=1')
    if baseline.get('truncated'):
        raise RuntimeError('Remote tree could not be verified')
    current={t['path']:t for t in baseline['tree']}
    todo={path:data for path,data in files.items() if current.get(path,{}).get('sha')!=git_blob(data)}
    if frontend_only and any(p.startswith('charts/') or p.endswith(('.pdf','.docx')) for p in todo):
        raise RuntimeError('Remote chart data or PDFs changed; frontend-only publication stopped')
    if not todo:
        return head
    print(f"Updating {len(todo)} publication files: {', '.join(sorted(todo))}",flush=True)
    binary = {path:data for path,data in todo.items() if path.endswith(('.pdf','.docx','.jpg','.webp','.woff2')) or len(data)>200000}

    def blob(pair):
        path,data=pair
        info=api('git/blobs',dict(encoding='base64',content=base64.b64encode(data).decode('ascii')))
        if info['sha']!=git_blob(data):
            raise RuntimeError(f'Blob digest mismatch for {path}')
        return path,info['sha']

    with ThreadPoolExecutor(max_workers=2) as pool:
        hashes=dict(pool.map(blob,binary.items()))
    entries=[]
    for path,data in todo.items():
        if path in current and current[path]['mode']!='100644':
            raise RuntimeError(f'Existing publication path is not a regular file: {path}')
        entries.append(dict(path=path,type='blob',mode='100644',**(
            {'sha':hashes[path]} if path in hashes else {'content':data.decode('utf-8')})))
    target=api('git/trees',dict(base_tree=tree,tree=entries))['sha']
    verified=api(f'git/trees/{target}?recursive=1')
    remote_files={t['path']:t['sha'] for t in verified['tree']}
    if verified.get('truncated') or any(remote_files.get(p)!=git_blob(d) for p,d in files.items()):
        raise RuntimeError('Publication tree failed byte verification')
    if api(f'git/ref/heads/{BRANCH}')['object']['sha']!=head:
        raise RuntimeError('The source branch advanced during preparation; no update performed')
    title='Publish workbench frontend' if frontend_only else 'Publish expanded reports and workbench'
    commit=api('git/commits',dict(message=f"{title} ({manifest['release']})",tree=target,parents=[head]))['sha']
    advanced=api(f'git/refs/heads/{BRANCH}',dict(sha=commit,force=False),method='PATCH')
    if advanced['object']['sha']!=commit:
        raise RuntimeError('Unexpected Pages source after ref update')
    print(f'Published GitHub commit {commit}',flush=True)
    return commit


def verify_web(manifest, attempts=1):
    for i in range(attempts):
        try:
            url=WEB+'publication/manifest.json?release='+manifest['release']
            with urlopen(url,timeout=10) as res:
                observed=json.load(res)
            if observed==manifest:
                for name in ('index.html','workbench.html','charts/P36.js','charts/D21.js','charts/D22.js',*(f'assets/{x}' for x in ALLOWED_ASSETS),*(r['path'] for r in manifest['reports'].values())):
                    with urlopen(WEB+name+'?release='+manifest['release'],timeout=20) as res:
                        if checksum(res.read())!=manifest['files'][name]:
                            raise ValueError(f'Served file digest differs: {name}')
                print(f'Verified public Pages: {WEB}',flush=True)
                return True
        except (OSError,ValueError):
            pass
        if i+1<attempts:
            time.sleep(8)
    return False


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--push',action='store_true',help='Update the configured public Pages source')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--from-build',action='store_true',help='Use verified build proofs if a report file is open in Windows')
    mode.add_argument('--frontend-only',action='store_true',help='Keep the published chart data and public PDFs unchanged')
    args=parser.parse_args()
    files,manifest=prepare(from_build=args.from_build,frontend_only=args.frontend_only)
    if args.push:
        commit=publish(files,manifest,frontend_only=args.frontend_only)
        verified=verify_web(manifest,attempts=16)
        (PACKAGE.parent/'pages-release.json').write_bytes(encoded(dict(commit=commit,url=WEB,verified=verified,**manifest)))
        if not verified:
            raise SystemExit('GitHub source was updated, but this release has not yet been verified on Pages.')


if __name__=='__main__':
    main()
