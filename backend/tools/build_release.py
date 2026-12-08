"""Package committed source and an explicit, credential-free result snapshot."""
import hashlib
import json
import sqlite3
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'artifacts'
FILES = [
    'smoke-report.json', 'smoke-results.xlsx', 'dev-report.json', 'dev-results.xlsx',
    'validation-report.json', 'validation-results.xlsx', 'scan-gold-report.json',
    'xlsx-parser-report.json', 'api-verification-2.json', 'api-verification-3.json',
    'input-audit.json', 'requirements-lock.txt', 'openapi.json', 'docker-build.log',
    'verification.json',
    'target-connectivity.json','verification-xhigh.json',
    'luna-xhigh-100/input-manifest.json','luna-xhigh-100/uploaded.json',
    'luna-xhigh-100/report.json','luna-xhigh-100/results.xlsx',
    'luna-xhigh-100/official-aligned-report.json','api-verification-4.json',
    'luna-xhigh-100/failure-diagnostics.json',
    'luna-xhigh-repair/input-manifest.json','luna-xhigh-repair/report.json','luna-xhigh-repair/results.xlsx',
    'source-preflight-verification.json','source-preflight-junit.xml',
]


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def main():
    OUT.mkdir(exist_ok=True)
    missing = [name for name in FILES if not (OUT/name).is_file()]
    if missing:
        raise SystemExit('Missing evidence: ' + ', '.join(missing))
    status = subprocess.check_output(['git', 'status', '--porcelain', '--', 'backend'], cwd=ROOT.parent, text=True)
    if status.strip():
        raise SystemExit('Commit backend changes before building release')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    source_zip = OUT/'ict-plan01-backend-source.zip'
    subprocess.run(['git', 'archive', '--format=zip', '--output='+str(source_zip), 'HEAD', 'backend'],
                   cwd=ROOT.parent, check=True)
    backup = OUT/'snapshot.db'
    with sqlite3.connect('file:'+str(ROOT/'data/app.db')+'?mode=ro', uri=True) as src:
        with sqlite3.connect(backup) as dst:
            src.backup(dst)
            assert dst.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    entries = [(OUT/name, 'reports/'+name) for name in FILES]
    entries += [(ROOT/name, name) for name in ['README.md', 'DELIVERY.md','EVALUATION.md']]
    entries += [(backup, 'data/app.db')]
    entries += [(p, p.relative_to(ROOT).as_posix()) for p in sorted((ROOT/'data/cache').glob('*/images/*.png'))]
    manifest = {
        'created_utc': datetime.now(timezone.utc).isoformat(), 'git_commit': commit,
        'snapshot_use': 'Review only; original upload ZIPs remain on deployment-host and are needed for old-job retries.',
        'files': [{'path': name, 'bytes': path.stat().st_size, 'sha256': digest(path)} for path, name in entries],
    }
    results_zip = OUT/'ict-plan01-results.zip'
    with zipfile.ZipFile(results_zip, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path, name in entries:
            z.write(path, name)
        z.writestr('results-manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2))
    release = {'git_commit': commit, 'created_utc': manifest['created_utc'],
               'archives': [{'name': p.name, 'bytes': p.stat().st_size, 'sha256': digest(p)}
                            for p in [source_zip, results_zip]]}
    (OUT/'release-manifest.json').write_text(json.dumps(release, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(release, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
