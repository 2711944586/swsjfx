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
from urllib.parse import quote, unquote
from urllib.request import Request, urlopen

from src.project_paths import BUILD, ROOT
from .edition import PHOTO_ASSETS, PLATE_ASSETS

REPO = '2711944586/swsjfx'
BRANCH = 'main'
SITE = BUILD / 'workbench'
PACKAGE = BUILD / 'pages'
AUDIT = BUILD / 'research' / 'editorial' / 'edition-audit.json'
ALLOWED_ASSETS = ('catalog.js','course-pdf-pages.js','landing-ambient.mp4','course-reports.css','landscape.css','landscape.js','plotly.min.js','plotly-basic.min.js','plotly-basic-LICENSE.txt','surface.js','three-LICENSE.txt','three.min.js','workbench.css','workbench.js','airport.js','space-grotesk.woff2','jetbrains-mono.woff2','noto-sans-sc.woff2','noto-serif-sc.woff2','noto-ui-sc.woff2','font-LICENSE.txt',*PHOTO_ASSETS,*PLATE_ASSETS)
API = 'https://api.github.com'
WEB = 'https://2711944586.github.io/swsjfx/'
RETIRED_DRAFTS = ('docs/audit/ai-work-log.md', 'docs/audit/prior-release-review.md',
                  'docs/upgrade/01_project_audit.md', 'docs/upgrade/04_research_gap_analysis.md',
                  'docs/upgrade/05_implementation_roadmap.md')
RETIRED_PROOFS = 'docs/publication/frozen/'


def encoded(data):
    return json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def git_blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


def prepare(*, from_build=False, frontend_only=False, charts_only=False, site=SITE, package=PACKAGE):
    built = json.loads((site.parent/'workbench-chart-index.json').read_text(encoding='utf-8'))
    root = built['snapshot']
    from .report_charts import ADDITIONS
    keys = built['ids'] + list(ADDITIONS)
    script=(site/'assets'/'catalog.js').read_text(encoding='utf-8')
    edition=script.split('\nwindow.REPORT_FILES=',1)[0]
    published=json.loads(edition.removeprefix('window.FLIGHT_EDITION=').strip().removesuffix(';'))
    if len(keys)<88 or keys!=[row['id'] for row in published['charts']] or published['snapshot']!=root or len(set(keys))!=len(keys) or any(not re.fullmatch(r'[PABSMED]\d{2}',k) for k in keys):
        raise ValueError('Unexpected public chart identifiers')
    files = {'index.html': (site/'index.html').read_bytes(), 'workbench.html': (site/'workbench.html').read_bytes(), '.nojekyll': b''}
    for key in ALLOWED_ASSETS:
        files[f'assets/{key}'] = (site/'assets'/key).read_bytes()
    for key in keys:
        path = f'charts/{key}.js'
        data = (site/path).read_bytes()
        if any(x in data for x in (b'data/raw/', b'data/warehouse/', b'.parquet/', b'Authorization: Bearer ')):
            raise ValueError(f'Unexpected private path or credential in {path}')
        files[path] = data
    deployed = None
    if frontend_only and charts_only:
        raise ValueError('Choose either --frontend-only or --charts-only')
    if frontend_only or charts_only:
        with urlopen(WEB+'publication/manifest.json', timeout=20) as response:
            deployed = json.load(response)
        published_charts={p:h for p,h in deployed['files'].items() if p.startswith('charts/')}
        local_charts={p:checksum(data) for p,data in files.items() if p.startswith('charts/')}
        if deployed['snapshot']!=root or deployed['charts']!=len(published_charts):
            raise ValueError('The published chart manifest is inconsistent with this frozen snapshot')
        if frontend_only and (deployed['charts']!=len(keys) or published_charts!=local_charts):
            raise ValueError('Chart data changed; frontend-only publication stopped')
        if charts_only and not set(published_charts).issubset(local_charts):
            raise ValueError('Chart-only publication would remove an existing chart; no update performed')
    if deployed is not None:
        # Preserve the published gallery content and report files, including local edits not yet released.
        from src.course_site import with_landscape_notice
        gallery='course-reports.html'
        with urlopen(WEB+gallery+'?release='+deployed['release'], timeout=20) as response:
            live_gallery=response.read()
        if checksum(live_gallery)!=deployed['files'][gallery]:
            raise ValueError('Course gallery does not match the live publication manifest')
        files[gallery]=with_landscape_notice(live_gallery)
        reports = deployed['reports']
        index_path='assets/course-pdf-pages.js'
        # These modes preserve published reports, so keep their verified page index too;
        # local signed PDFs can legitimately have different hashes from the public editions.
        with urlopen(WEB+index_path+'?release='+deployed['release'], timeout=20) as response:
            live_index=response.read()
        if checksum(live_index)!=deployed['files'].get(index_path):
            raise ValueError('Live PDF page index does not match the publication manifest')
        files[index_path]=live_index
    else:
        from src.course_release import public_files
        course, reports = public_files()
        if json.loads(script.split('window.REPORT_FILES=',1)[1].strip().removesuffix(';')) != reports:
            raise ValueError('Build and test the site using --site-only --public-proofs before a full release')
        files.update(course)
        # Full publication replaces reports and interaction data in one commit.
        with urlopen(WEB+'publication/manifest.json', timeout=20) as response:
            previous = json.load(response)
        removed = {p for p in previous['files'] if p.startswith('charts/')} - files.keys()
        if removed:
            raise ValueError(f'Full release would remove published charts: {sorted(removed)}')
    if from_build:
        final_audit=AUDIT.parent/'final-study-audit.json'
        checked=json.loads(final_audit.read_text(encoding='utf-8')) if final_audit.exists() else json.loads(AUDIT.read_text(encoding='utf-8'))['reports']['05']
        if any(checked[k]!=reports['5'][k] for k in ('sha256','word_sha256')):
            raise ValueError('Promote the verified local PDF and Word together before staging Pages')
    if deployed is None:
        # Ship the browser-tested files verbatim, including their JSON formatting.
        # The independent course build must agree on every PDF link.
        index_name = 'assets/course-pdf-pages.js'
        tested_index = (site/index_name).read_bytes()
        def read_index(data):
            return json.loads(data.decode('utf-8').strip().removeprefix('window.COURSE_PDF_INDEX=').removesuffix(';'))
        if read_index(tested_index) != read_index(files[index_name]):
            raise ValueError('Course page links differ from the verified site')
        files[index_name] = tested_index
        for path, data in files.items():
            if (site/path).is_file() and (site/path).read_bytes() != data:
                raise ValueError(f'Build and verify the current site before release: {path}')
    else:
        files['assets/catalog.js'] = edition.encode('utf-8') + b'\nwindow.REPORT_FILES=' + encoded(reports) + b';\n'
    if frontend_only:
        # Publish the source that recreates the report navigation and its checks.
        for path in ('README.md', 'docs/reproduce.md', 'web/edition/workbench.js',
                     'src/research/edition.py', 'src/research/final_study.py',
                     'src/research/report_charts.py', 'src/research/pages_release.py',
                     'tests/verify_workbench.py'):
            files[path] = (ROOT / path).read_bytes()
    # A frontend publication must retain entries owned by the course-report release.
    hashes = dict(deployed['files']) if deployed else {}
    hashes.update({k:checksum(v) for k,v in files.items()})
    manifest = dict(snapshot=root,reports=reports,charts=len(keys),files=dict(sorted(hashes.items())))
    manifest['release'] = checksum(encoded(manifest))[:16]
    files['publication/manifest.json'] = encoded(manifest) + b'\n'
    for rel,data in files.items():
        path=package/rel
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


def publish(files, manifest, *, frontend_only=False, charts_only=False, expected_baseline=None, protected=None):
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
    if expected_baseline is not None:
        saved=api('git/blobs/'+current['publication/manifest.json']['sha'])
        if json.loads(base64.b64decode(saved['content']))!=expected_baseline:
            raise RuntimeError('The remote source has a newer release; no update performed')
        if any(current.get(path,{}).get('sha')!=digest for path,digest in protected.items()):
            raise RuntimeError('A protected remote file differs from Pages; no update performed')
        if any(path.startswith('charts/') and path in current for path in files):
            raise RuntimeError('An existing chart would be replaced; no update performed')
    if frontend_only or charts_only:
        manifest_path='publication/manifest.json'
        blob=api('git/blobs/'+current[manifest_path]['sha'])
        baseline_manifest=json.loads(base64.b64decode(blob['content']))
        keep={p:h for p,h in manifest['files'].items() if p not in files}
        baseline_keep={p:h for p,h in baseline_manifest['files'].items() if p not in files}
        if keep!=baseline_keep or baseline_manifest['reports']!=manifest['reports']:
            raise RuntimeError('The source has a newer report release than Pages; retry after it goes live')
        gallery='course-reports.html'
        if gallery in todo:
            from src.course_site import with_landscape_notice
            source_gallery=base64.b64decode(api('git/blobs/'+current[gallery]['sha'])['content'])
            if with_landscape_notice(source_gallery)!=files[gallery]:
                raise RuntimeError('Frontend publication would change the existing course gallery content')
    if frontend_only and any(p.startswith('charts/') or p.endswith(('.pdf','.docx')) for p in todo):
        raise RuntimeError('Remote chart data or PDFs changed; frontend-only publication stopped')
    if charts_only and any(p.endswith(('.pdf','.docx')) for p in todo):
        raise RuntimeError('Chart-only publication cannot replace published reports')
    retired = []
    if not (frontend_only or charts_only or expected_baseline is not None):
        # This directory held copies of the generated TeX proofs and chart PDFs.
        retired = sorted(path for path, item in current.items()
                         if item['type'] == 'blob' and path not in files
                         and (path in RETIRED_DRAFTS or path.startswith(RETIRED_PROOFS)))
        previous_charts = {path for path in current if re.fullmatch(r'charts/[PABSMED]\d{2}\.js', path)}
        if not previous_charts.issubset(files):
            raise RuntimeError('A full publication must retain every published interactive chart')
    if not todo and not retired:
        return head
    if retired:
        print(f'Removing {len(retired)} archived proof and draft files', flush=True)
    print(f"Updating {len(todo)} publication files: {', '.join(sorted(todo))}",flush=True)
    binary = {path:data for path,data in todo.items() if path.endswith(('.pdf','.docx','.jpg','.webp','.woff2','.mp4')) or len(data)>200000}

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
    entries.extend(dict(path=p, type='blob', mode=current[p]['mode'], sha=None) for p in retired)
    target=api('git/trees',dict(base_tree=tree,tree=entries))['sha']
    verified=api(f'git/trees/{target}?recursive=1')
    remote_files={t['path']:t['sha'] for t in verified['tree']}
    if (verified.get('truncated') or any(remote_files.get(p)!=git_blob(d) for p,d in files.items())
            or any(p in remote_files for p in retired)):
        raise RuntimeError('Publication tree failed byte verification')
    if api(f'git/ref/heads/{BRANCH}')['object']['sha']!=head:
        raise RuntimeError('The source branch advanced during preparation; no update performed')
    title=('Add report-sourced workbench charts' if expected_baseline is not None else
           'Publish workbench charts and frontend' if charts_only else
           'Publish workbench frontend' if frontend_only else 'Publish expanded reports and workbench')
    commit=api('git/commits',dict(message=f"{title} ({manifest['release']})",tree=target,parents=[head]))['sha']
    advanced=api(f'git/refs/heads/{BRANCH}',dict(sha=commit,force=False),method='PATCH')
    if advanced['object']['sha']!=commit:
        raise RuntimeError('Unexpected Pages source after ref update')
    print(f'Published GitHub commit {commit}',flush=True)
    return commit


def verify_web(manifest, attempts=1, extra_paths=()):
    for i in range(attempts):
        try:
            url=WEB+'publication/manifest.json?release='+manifest['release']
            with urlopen(url,timeout=10) as res:
                observed=json.load(res)
            if observed==manifest:
                paths = ('index.html','workbench.html','course-reports.html','charts/P36.js','charts/D21.js','charts/D22.js',*(f'assets/{x}' for x in ALLOWED_ASSETS),*(r['path'] for r in manifest['reports'].values()),
                         *(quote(r['word'], safe='/') for r in manifest['reports'].values()),
                         *(p for p in manifest['files'] if p.startswith('charts/')),*extra_paths)
                def check_served(name):
                    with urlopen(WEB+name+'?release='+manifest['release'],timeout=30) as res:
                        if checksum(res.read())!=manifest['files'][unquote(name)]:
                            raise ValueError(f'Served file digest differs: {name}')
                paths = tuple(dict.fromkeys(paths))
                # Parallel fetches keep the full edition, chart and font audit bounded.
                with ThreadPoolExecutor(max_workers=8) as pool:
                    list(pool.map(check_served, paths))
                print(f'Verified {len(paths)} live Pages files: {WEB}',flush=True)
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
    mode.add_argument('--charts-only',action='store_true',help='Update chart data and frontend while preserving all published reports and existing chart IDs')
    mode.add_argument('--add-report-charts',action='store_true',help='Add the report figures without changing any published charts or reports')
    parser.add_argument('--site-directory',type=Path,default=SITE)
    parser.add_argument('--package-directory',type=Path,default=PACKAGE)
    args=parser.parse_args()
    if args.add_report_charts:
        if args.site_directory!=SITE or args.package_directory!=PACKAGE:
            parser.error('--add-report-charts uses its own isolated release paths')
        from .report_chart_release import MANIFEST, PREVIEW, WORK, prepare as prepare_additions
        if args.push and not (PREVIEW/MANIFEST).is_file():
            parser.error('Stage and verify the isolated chart release before pushing')
        reviewed=(PREVIEW/MANIFEST).read_bytes() if args.push else None
        files,manifest,baseline,protected=prepare_additions()
        if reviewed is not None and reviewed!=files[MANIFEST]:
            raise RuntimeError('The staged release changed; verify the new candidate before pushing')
        receipt=WORK/'receipt.json'
        extra_paths=files.keys()-{MANIFEST}
    else:
        receipt_dir=args.package_directory.parent
        staged=args.package_directory/'publication'/'manifest.json'
        reviewed=None
        if args.push and args.frontend_only and args.package_directory!=PACKAGE:
            if not staged.is_file():parser.error('Stage and verify the isolated frontend release before pushing')
            reviewed=staged.read_bytes()
        files,manifest=prepare(from_build=args.from_build,frontend_only=args.frontend_only,
                               charts_only=args.charts_only,site=args.site_directory,
                               package=args.package_directory)
        if reviewed is not None and reviewed!=files['publication/manifest.json']:
            raise RuntimeError('The staged frontend changed; verify the new candidate before pushing')
        baseline=protected=None
        receipt=receipt_dir/'pages-release.json'
        extra_paths=()
    if args.push:
        commit=publish(files,manifest,frontend_only=args.frontend_only,charts_only=args.charts_only,
                       expected_baseline=baseline,protected=protected)
        receipt.write_bytes(encoded(dict(commit=commit,url=WEB,verified=False,**manifest)))
        verified=verify_web(manifest,attempts=16,extra_paths=extra_paths)
        receipt.write_bytes(encoded(dict(commit=commit,url=WEB,verified=verified,**manifest)))
        if not verified:
            raise SystemExit('GitHub source was updated, but this release has not yet been verified on Pages.')


if __name__=='__main__':
    main()
