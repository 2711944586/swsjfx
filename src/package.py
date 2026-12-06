"""Package the current Chinese release and its aggregate reproducibility inputs."""

import argparse
import csv
import hashlib
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile

from project_paths import ROOT, RELEASE, BUILD
from analyze import OUT
from rebuild_publication import DELIVERY, REGISTRY, read_json, write_manifest

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def verify_archive(path, checksum):
    with checksum.open(encoding='utf-8-sig',newline='') as stream:
        rows = list(csv.DictReader(stream))
    expected = {r['relative_path']: r for r in rows}
    checksum_name = checksum.name
    with ZipFile(path) as archive:
        names = archive.namelist()
        if len(expected)!=len(rows) or len(names)!=len(set(names)) or set(names)!=set(expected)|{checksum_name}:
            raise ValueError('Package entries do not match the fingerprint list')
        if archive.read(checksum_name) != checksum.read_bytes():
            raise ValueError('Embedded fingerprint list does not match the release')
        for name, row in expected.items():
            info = archive.getinfo(name)
            if name.startswith(('data/raw/','data/warehouse/','.build/')):
                raise ValueError(f'Unexpected artifact in archive: {name}')
            with archive.open(info) as stream:
                if info.file_size != int(row['bytes']) or hashlib.file_digest(stream,'sha256').hexdigest() != row['sha256']:
                    raise ValueError(f'Fingerprint mismatch: {name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest-only', action='store_true', help='Refresh the delivery inventory without writing a ZIP')
    args = parser.parse_args()
    if not args.manifest_only:
        subprocess.run([sys.executable, '-m', 'src.research.qa', '--require-release'], check=True, cwd=ROOT)
    for test in ('verify_layout.py', 'verify_snapshot.py'):
        subprocess.run([sys.executable, str(ROOT/'tests'/test)], check=True, cwd=ROOT)
    research = read_json(OUT/'research.json')
    figures = read_json(REGISTRY/'figure-registry.json')
    write_manifest(research,figures['figures'])
    manifest = REGISTRY/'release-manifest.json'
    if args.manifest_only:
        print(manifest.relative_to(ROOT))
        return
    files = [DELIVERY / r['path'] for r in read_json(manifest)['文件']]
    files.append(manifest)
    BUILD.mkdir(parents=True, exist_ok=True)
    checksum = BUILD/'checksums.csv'
    files = sorted(set(files))
    with checksum.open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.writer(stream);writer.writerow(['relative_path','bytes','sha256'])
        for path in files:
            writer.writerow([path.relative_to(ROOT).as_posix(),path.stat().st_size,sha(path)])
    temp = RELEASE.with_suffix('.tmp')
    try:
        with ZipFile(temp,'w',compression=ZIP_DEFLATED,compresslevel=5) as z:
            for path in files:
                z.write(path,path.relative_to(ROOT).as_posix())
            z.write(checksum, checksum.name)
        verify_archive(temp, checksum)
        temp.replace(RELEASE)
    finally:
        temp.unlink(missing_ok=True)
    print(f'{RELEASE.name}: {len(files)+1} files, {RELEASE.stat().st_size:,} bytes')


if __name__=='__main__':
    main()
