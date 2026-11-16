"""Launch an isolated real-provider run on frozen full/100 inputs.

Private provider settings stay in a mode-600 runtime .env. Neither parser caches
nor earlier model responses are copied, and the active service is not changed.
Run a successful schema-bearing probe before allowing a full paid inference run.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import Settings


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--profile', default='deepseek-v4-flash')
    p.add_argument('--scope', choices=['full', 'cold100'], default='full')
    p.add_argument('--tag', required=True)
    p.add_argument('--port', required=True, type=int)
    p.add_argument('--manifest', type=Path, help='Explicit frozen UUID manifest')
    args = p.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}', args.tag):
        raise SystemExit('Invalid tag')
    root = Path(__file__).resolve().parents[1]
    project = root.parent
    os.chdir(root)
    profile = json.loads((root / '.private/model-profiles.json').read_text())[args.profile]
    probe = json.loads((root / 'artifacts/deepseek-inference-probe.json').read_text())
    if not (probe.get('success') and probe.get('schema_valid')
            and probe.get('project_name_matches') and probe['profile'] == args.profile
            and probe['requested_model'] == profile['MODEL_NAME']
            and probe.get('base_url') == profile['MODEL_BASE_URL']):
        raise SystemExit('Gateway inference/schema probe has not succeeded; no batch was submitted')
    timestamp = probe.get('tested_at_utc')
    if not timestamp or (datetime.now(timezone.utc) - datetime.fromisoformat(timestamp)).total_seconds() > 600:
        raise SystemExit('Probe is older than ten minutes; repeat it before submitting a batch')
    historical = root / ('artifacts/full-v4-runtime/full-manifest.json' if args.scope == 'full'
                          else 'artifacts/luna-xhigh-100/input-manifest.json')
    published = project / 'reports/baseline-2026-10-16' / (
        'full-input-manifest.json' if args.scope == 'full' else 'cold100-input-manifest.json')
    manifest = (args.manifest or (historical if historical.exists() else published)).resolve()
    raw_manifest = manifest.read_bytes()
    count = json.loads(raw_manifest)['count']
    assert count == (1038 if args.scope == 'full' else 100)
    html_archive = next(project.glob('*html*.zip'), None)
    if html_archive is None or not (project / 'datasets/attachments.zip').is_file():
        raise SystemExit('Place the original HTML ZIP in the repository root and the attachment ZIP at datasets/attachments.zip')
    out = root / 'artifacts' / (args.tag + '-runtime')
    if out.exists():
        raise SystemExit('Runtime already exists; resume it rather than duplicate inference')
    if subprocess.check_output(['git', 'status', '--porcelain', '--', 'backend'], cwd=project, text=True).strip():
        raise SystemExit('Commit source changes before creating a reproducible runtime')
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=project, text=True).strip()
    os.umask(0o077)
    out.mkdir()
    archive = out / 'source.zip'
    subprocess.run(['git', 'archive', '--format=zip', '--output', str(archive), commit, 'backend'], cwd=project, check=True)
    with zipfile.ZipFile(archive) as source:
        source.extractall(out)
    work = out / 'backend'
    (work / '.tools').symlink_to(root / '.tools', target_is_directory=True)
    (out / 'datasets').symlink_to(project / 'datasets', target_is_directory=True)
    (out / 'original-html.zip').symlink_to(html_archive)
    settings = Settings(**{k.lower(): v for k, v in profile.items()})
    values = settings.model_dump(mode='json')
    values.update(app_env='production', database_url='sqlite:///./data/app.db',
                  upload_dir='./data/uploads', cache_dir='./data/cache',
                  model_evaluation_proxy_for='')
    assert values['model_provider'] == 'openai_compatible' and values['model_api_key']
    # Include thinking, API key, response format and all parser limits. Earlier
    # Codex-only launchers intentionally did not transfer an HTTP API key.
    private_env = work / '.env'
    private_env.write_text('\n'.join(k.upper() + '=' +
        (json.dumps(v, ensure_ascii=False) if isinstance(v, str) else str(v).lower())
        for k, v in values.items()) + '\n')
    private_env.chmod(0o600)
    env = os.environ.copy()
    # Prevent inherited application variables from overriding the private .env.
    for key in values:
        env.pop(key.upper(), None)
    env.update(PYTHONPATH=str(work), NO_PROXY='127.0.0.1,localhost', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1')
    executable = str(Path(sys.executable).absolute())
    subprocess.run([executable, '-m', 'alembic', 'upgrade', 'head'], cwd=work, env=env, check=True)
    state = {'source_commit': commit, 'source_zip_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
             'profile': args.profile, 'scope': args.scope, 'input_count': count,
             'manifest_sha256': hashlib.sha256(raw_manifest).hexdigest(), 'work_directory': str(work),
             'port': args.port, 'cold_application_cache': True, 'earlier_model_outputs_reused': False,
             'requested_model': settings.model_name, 'reasoning_effort': settings.model_reasoning_effort,
             'thinking_enabled': settings.model_thinking_enabled, 'vision_enabled': settings.vision_enabled,
             'model_identity_independently_verified': False, 'active_service_changed': False,
             'processes': {}}
    def start(name, command):
        with (out / (name + '.log')).open('ab') as log:
            proc = subprocess.Popen(command, cwd=work, env=env, stdout=log, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, start_new_session=True)
        state['processes'][name] = proc.pid
        (out / 'run-state.json').write_text(json.dumps(state, ensure_ascii=False, indent=2))
    start('api', [executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', str(args.port)])
    for _ in range(80):
        try:
            urllib.request.urlopen(f'http://127.0.0.1:{args.port}/api/v1/health/live', timeout=1)
            break
        except Exception:
            time.sleep(.25)
    else:
        raise RuntimeError('Isolated API did not start; inspect its log')
    start('worker', [executable, '-m', 'app.worker'])
    start('monitor', [executable, 'tools/run_official_rehearsal.py', '--manifest', str(manifest),
                      '--tag', args.tag, '--url', f'http://127.0.0.1:{args.port}'])
    print(json.dumps(state, ensure_ascii=False))


if __name__ == '__main__':
    main()
