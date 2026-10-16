"""Exercise the configured gateway without logging credentials or response bodies."""
import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import Settings
from app.extraction.contracts import Extraction
from app.extraction.llm_client import LLMClient

root = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument('--profile', default='deepseek-v4-flash')
p.add_argument('--no-thinking', action='store_true')
p.add_argument('--model', help='Probe a listed alternative without activating it')
p.add_argument('--minimal', action='store_true')
args = p.parse_args()
profile = json.loads((root / '.private/model-profiles.json').read_text())[args.profile]
settings = Settings(**{k.lower(): v for k, v in profile.items()})
settings = settings.model_copy(update={'model_timeout_seconds': 120, 'model_max_output_tokens': 4096})
if args.no_thinking:
    settings = settings.model_copy(update={'model_thinking_enabled': False})
if args.model:
    settings = settings.model_copy(update={'model_name': args.model})
prompt = ('这是接口连通性测试，以下为人工构造的测试文本，不是比赛数据。'
          '请输出符合Schema的JSON。项目名称：接口测试项目；采购单位：测试采购单位；'
          '中标供应商：测试供应商；中标金额100元；一个合同包，编号1；无公示标的明细。')
started = time.monotonic()
report = {'profile': args.profile, 'requested_model': settings.model_name,
          'base_url': settings.model_base_url,
          'tested_at_utc': datetime.now(timezone.utc).isoformat(),
          'minimal_request': args.minimal,
          'reasoning_effort': settings.model_reasoning_effort,
          'thinking_enabled': settings.model_thinking_enabled,
          'thinking_parameter_sent': settings.model_thinking_enabled and not args.minimal,
          'model_identity_independently_verified': False}
try:
    if args.minimal:
        import httpx
        with httpx.Client(timeout=120, follow_redirects=False) as client:
            response = client.post(settings.model_base_url.rstrip('/') + '/chat/completions',
                headers={'Authorization': 'Bearer ' + settings.model_api_key},
                json={'model': settings.model_name, 'messages': [{'role': 'user', 'content': '只回复OK'}], 'max_tokens': 128})
            response.raise_for_status()
            value = response.json()
        report.update(success=True, usage=value.get('usage'), provider_reported_model=value.get('model'))
    else:
        output, usage = LLMClient(settings)._http(prompt)
        parsed = Extraction.model_validate_json(output)
        report.update(success=True, schema_valid=True, usage=usage,
                      project_name_matches=parsed.project_name == '接口测试项目')
except Exception as exc:
    report.update(success=False, error_type=type(exc).__name__)
    response = getattr(exc, 'response', None)
    if response is not None:
        report['http_status'] = response.status_code
        try:
            value = response.json().get('error', {})
            report['provider_error_code'] = value.get('code')
            report['provider_error_type'] = value.get('type')
            message = str(value.get('message', ''))
            if settings.model_api_key:
                message = message.replace(settings.model_api_key, '[REDACTED]')
            report['provider_error_message'] = re.sub(r'sk-[A-Za-z0-9_-]+', '[REDACTED]', message)[:1000]
        except (ValueError, AttributeError):
            pass
report['elapsed_seconds'] = round(time.monotonic() - started, 3)
suffix = ('-no-thinking' if args.no_thinking else '') + ('-minimal' if args.minimal else '')
if args.model:
    suffix += '-' + re.sub(r'[^a-zA-Z0-9_-]', '_', args.model)
out = root / ('artifacts/deepseek-inference-probe' + suffix + '.json')
out.parent.mkdir(exist_ok=True)
out.write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(json.dumps(report, ensure_ascii=False))
raise SystemExit(0 if report['success'] else 1)
