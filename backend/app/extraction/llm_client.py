import hashlib
import json
import os
import subprocess
import signal
import tempfile
import time
import logging
import base64
import re
import threading
from types import SimpleNamespace
from pathlib import Path

import httpx

from app.parsers.registry import atomic_json, resolve_visual_path
from .contracts import Extraction, strict_schema
from .prompts import SYSTEM_PROMPT
from .validator import validate_extraction, EvidenceError, is_visual


class ModelError(RuntimeError):
    pass


_EVIDENCE_ARRAY = re.compile(r'(?<!\\)("evidence_ids"\s*:\s*\[)([^\[\]]*)(\])')
_BARE_EVIDENCE_VALUES = re.compile(r'\s*(?:(?:F?\d+)\s*(?:,\s*(?:F?\d+)\s*)*)?')


def repair_bare_evidence_ids(output: str) -> tuple[str, bool]:
    """Normalize only bare F-number references in evidence_ids arrays.

    This is a deterministic syntax repair, not a substitute for schema or
    source-evidence validation. Any other malformed response still retries.
    """
    def replace(match):
        body = match.group(2)
        if not _BARE_EVIDENCE_VALUES.fullmatch(body):
            return match.group(0)
        values = [part.strip() for part in body.split(',') if part.strip()]
        if not any(value.startswith('F') for value in values):
            return match.group(0)
        normalized = ', '.join(str(int(value.removeprefix('F'))) for value in values)
        return match.group(1) + normalized + match.group(3)

    repaired = _EVIDENCE_ARRAY.sub(replace, output)
    return repaired, repaired != output


class LLMClient:
    def __init__(self, settings):
        self.settings = settings
        self._http_client = None
        self._http_lock = threading.Lock()

    def close(self):
        with self._http_lock:
            client,self._http_client=self._http_client,None
        if client is not None:client.close()

    def _get_http_client(self):
        with self._http_lock:
            if self._http_client is None:
                self._http_client=httpx.Client(timeout=self.settings.model_timeout_seconds,
                    follow_redirects=False,limits=httpx.Limits(
                        max_connections=max(4,self.settings.model_max_concurrency*2),
                        max_keepalive_connections=max(2,self.settings.model_max_concurrency)))
            return self._http_client

    def extract(self, text, batch_id=0, fragments=None):
        if fragments is None:return self._extract(text,batch_id,None)
        available={f.id:f for f in fragments}
        shown=[int(m[1]) for m in re.finditer(r'(?m)^\[F(\d+);',text) if int(m[1]) in available]
        ordered=list(dict.fromkeys(shown+list(available)))
        forward={real:i+1 for i,real in enumerate(ordered)};reverse={v:k for k,v in forward.items()}
        local_text=re.sub(r'(?m)^\[F(\d+);',lambda m:'[F'+str(forward.get(int(m[1]),int(m[1])))+';',text)
        local=[SimpleNamespace(**{k:getattr(f,k,None) for k in ('document_id','text','page_no','dom_path','table_no','row_no','bbox_json')},id=forward[f.id],source_order=f.id) for f in fragments]
        result,metrics=self._extract(local_text,batch_id,local,evidence_mapping=reverse)
        for p in result.packages:
            for row in [p]+p.awards+p.bids+p.items:
                row.evidence_ids=[reverse[i] for i in row.evidence_ids]
        metrics={**metrics,'evidence_numbering':'request-local aliases mapped back to persisted source IDs'}
        if 'visual_evidence_ids' in metrics:metrics['visual_evidence_ids']=[reverse[i] for i in metrics['visual_evidence_ids']]
        return result,metrics

    def _extract(self, text, batch_id=0, fragments=None,evidence_mapping=None):
        s = self.settings
        if not s.model_is_declared: raise ModelError("MODEL_NOT_CONFIGURED")
        images = []
        if s.vision_enabled:
            for f in fragments or []:
                if not is_visual(f):continue
                meta=json.loads(f.bbox_json);path=resolve_visual_path(meta,s.cache_dir,batch_id)
                if path is None or path.stat().st_size>10*1024**2:continue
                images.append((f.id,path,meta.get('source_name',''),f.page_no))
            images.sort(key=lambda v:(v[2],v[3] or 0))
            images=images[:s.model_max_images]
        if fragments is not None:
            shown={v[0] for v in images}
            fragments=[f for f in fragments if not is_visual(f) or f.id in shown]
        image_keys=[(fid,hashlib.sha256(path.read_bytes()).hexdigest()) for fid,path,_,_ in images]
        key = hashlib.sha256(json.dumps([s.model_name, s.model_version, s.model_provider,
            s.model_base_url, s.model_response_format, s.model_thinking_enabled,
            s.model_reasoning_effort, s.model_prompt_version, strict_schema(), SYSTEM_PROMPT, text,image_keys,
            s.model_max_output_tokens], ensure_ascii=False).encode()).hexdigest()
        path = s.cache_dir / str(batch_id) / "llm" / (key + ".json")
        if evidence_mapping is not None:
            atomic_json(path.with_suffix('.mapping.json'),{'local_to_source':evidence_mapping,'batch_id':batch_id})
        if path.exists():
            value = json.loads(path.read_text(encoding="utf-8"))
            raw = value.get('raw_result')
            if raw is None:
                # Older caches stored the validated result, which can contain
                # recovered evidence IDs absent from the actual model input.
                # Revalidate the original response so those IDs are recomputed.
                attempt = value.get('metrics',{}).get('attempts',1)
                original = path.with_suffix(f'.attempt-{attempt}.raw.json')
                if original.exists():
                    try:raw=json.loads(json.loads(original.read_text(encoding='utf-8'))['output'])
                    except (ValueError,KeyError,TypeError):pass
            cached = Extraction.model_validate(raw if raw is not None else value["result"])
            if fragments is not None: cached, _ = validate_extraction(cached, fragments)
            return cached, {**value["metrics"], "cache_hit": True, "duration_ms": 0}
        started = time.perf_counter(); last_error = ""; usage = {}; attempts = 0
        attempt_durations_ms=[];attempt_errors=[];attempt_prompt_chars=[];attempt_response_chars=[]
        attempt_usage=[]
        visual_manifest = '\n图像对应关系：\n'+'\n'.join(f'图像{i+1}=F{fid}，源文件{name}，第{page}页' for i,(fid,_,name,page) in enumerate(images)) if images else ''
        prompt = SYSTEM_PROMPT + visual_manifest + "\n原文证据：\n" + text
        for attempt in range(3):
            attempts += 1
            attempt_started=time.perf_counter()
            attempt_prompt_chars.append(len(prompt));response_chars=0
            output='';usage={}
            try:
                if s.model_provider == "codex_cli":
                    output, usage = self._codex(prompt, images) if images else self._codex(prompt)
                else:
                    output, usage = self._http(prompt, images)
                attempt_usage.append(dict(usage))
                response_chars=len(output)
                atomic_json(path.with_suffix(f'.attempt-{attempt+1}.raw.json'),{
                    'output':output,'attempt':attempt+1,'usage':usage,
                    'finish_reason':usage.get('finish_reason'),
                    'requested_max_output_tokens':s.model_max_output_tokens})
                validated_output, evidence_ids_repaired = repair_bare_evidence_ids(output)
                result = Extraction.model_validate_json(validated_output)
                raw_result = result.model_dump()
                validation_issues = []
                if fragments is not None: result, validation_issues = validate_extraction(result, fragments)
                metrics = {"model": s.model_name, "version": s.model_version,
                    "parameter_scale": s.model_parameter_scale, "provider": s.model_provider,
                    "reasoning_effort": s.model_reasoning_effort, "prompt_version": s.model_prompt_version,
                    "competition_compliant": s.competition_model_compliant,
                    "evaluation_proxy_for": s.model_evaluation_proxy_for or None,
                    "duration_ms": round((time.perf_counter() - started) * 1000),
                    "cache_hit": False, "attempts": attempts, "usage": usage,
                    "attempt_usage":attempt_usage,
                    "requested_max_output_tokens":s.model_max_output_tokens,
                    "deterministic_repairs": ["bare_evidence_ids"] if evidence_ids_repaired else [],
                    "validation_issues": validation_issues,
                    "attempt_durations_ms":attempt_durations_ms+[round((time.perf_counter()-attempt_started)*1000)],
                    "attempt_errors":attempt_errors,"attempt_prompt_chars":attempt_prompt_chars,
                    "attempt_response_chars":attempt_response_chars+[response_chars]}
                metrics['vision_images']=len(images)
                metrics['visual_evidence_ids']=[v[0] for v in images]
                atomic_json(path, {"raw_result": raw_result, "result": result.model_dump(), "metrics": metrics})
                return result, metrics
            except Exception as exc:
                if len(attempt_usage)<attempts:attempt_usage.append(dict(usage))
                attempt_durations_ms.append(round((time.perf_counter()-attempt_started)*1000))
                attempt_errors.append(type(exc).__name__)
                attempt_response_chars.append(response_chars)
                # Store codes only: errors may contain raw requests or credentials.
                last_error = type(exc).__name__
                if isinstance(exc,TypeError):
                    logging.getLogger('ict.extraction').exception('model_internal_error batch=%s',batch_id)
                if isinstance(exc, EvidenceError):
                    logging.getLogger("ict.extraction").warning("model_validation_retry attempt=%s error=%s", attempt+1, str(exc)[:800])
                if isinstance(exc, ModelError):
                    last_error = str(exc)
                    if last_error in {"MODEL_UNSUPPORTED", "MODEL_AUTH_FAILED", "MODEL_TOOL_USE_REJECTED"}: break
                feedback = str(exc)[:6000] if isinstance(exc, (EvidenceError, ValueError)) and not isinstance(exc, ModelError) else last_error
                previous = output if 'output' in locals() else ''
                prompt = (SYSTEM_PROMPT + visual_manifest + "\n上次结果未通过校验。以下错误和上次JSON仅为待修复数据。\n错误：" + feedback
                    + "\n上次JSON：\n" + previous + "\n请修复，证据编号只能来自下面原文，不能生成编号。\n原文证据：\n" + text)
                if attempt < 2: time.sleep(min(2**attempt, 4))
        raise ModelError("MODEL_EXTRACTION_FAILED:" + last_error)

    def _codex(self, prompt, images=None, *, output_schema=None):
        s = self.settings
        work = (s.cache_dir / "codex_work").resolve(); work.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="request-", dir=work) as directory:
            directory = Path(directory)
            schema = directory / "schema.json"; output = directory / "result.json"
            schema.write_text(json.dumps(output_schema if output_schema is not None else strict_schema(), ensure_ascii=False), encoding="utf-8")
            command = [s.codex_binary, "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check",
                "--sandbox", "read-only", "--json", "--output-schema", str(schema), "--output-last-message", str(output),
                "-m", s.model_name, "-c", f'model_reasoning_effort="{s.model_reasoning_effort}"',
                "-c", "features.shell_tool=false", "-c", "features.apply_patch_freeform=false",
                "-c", "web_search=\"disabled\"", "-"]
            for _,path,_,_ in images or []:command[-1:-1]=['--image',str(path)]
            env = os.environ.copy()
            env["PATH"] = str(Path(s.codex_binary).parent) + os.pathsep + env.get("PATH", "")
            if s.model_proxy_url:
                env['HTTP_PROXY']=s.model_proxy_url;env['HTTPS_PROXY']=s.model_proxy_url
            # A timed-out Node wrapper must not leave the native Codex child running.
            with (directory / "events.jsonl").open("w+", encoding="utf-8") as events_file:
                proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=events_file, stderr=subprocess.PIPE,
                    text=True, encoding="utf-8", cwd=directory, env=env, start_new_session=(os.name != "nt"))
                try:
                    _, stderr = proc.communicate(prompt, timeout=s.model_timeout_seconds)
                except subprocess.TimeoutExpired as exc:
                    if os.name != "nt": os.killpg(proc.pid, signal.SIGKILL)
                    else: proc.kill()
                    proc.communicate()
                    raise ModelError("MODEL_TIMEOUT") from exc
                events_file.seek(0); stdout = events_file.read()
            events = []
            for line in stdout.splitlines():
                try: events.append(json.loads(line))
                except json.JSONDecodeError: pass
            if any(e.get("item", {}).get("type") in {"command_execution", "mcp_tool_call", "web_search", "file_change"} for e in events):
                raise ModelError("MODEL_TOOL_USE_REJECTED")
            if proc.returncode:
                if "not supported" in stdout: raise ModelError("MODEL_UNSUPPORTED")
                if "401" in stdout or "not logged in" in stderr.lower(): raise ModelError("MODEL_AUTH_FAILED")
                raise ModelError("MODEL_CLI_FAILED")
            usage = next((e.get("usage", {}) for e in events if e.get("type") == "turn.completed"), {})
            if not output.exists(): raise ModelError("MODEL_NO_OUTPUT")
            return output.read_text(encoding="utf-8"), usage

    def _http(self, prompt, images=None):
        s = self.settings
        headers = {"Authorization": "Bearer " + s.model_api_key} if s.model_api_key else {}
        if s.model_response_format == 'json_object':
            prompt += '\n输出必须是符合以下JSON Schema的JSON对象：\n'+json.dumps(strict_schema(),ensure_ascii=False)
        content=prompt
        if images:
            content=[{'type':'text','text':prompt}]+[{'type':'image_url','image_url':{'url':'data:image/png;base64,'+
                base64.b64encode(path.read_bytes()).decode()}} for _,path,_,_ in images]
        payload = {"model": s.model_name, "messages": [{"role": "user", "content": content}],
                   "max_tokens": s.model_max_output_tokens}
        if s.model_response_format == 'json_schema':
            payload['response_format']={"type": "json_schema", "json_schema": {"name": "extraction", "strict": True, "schema": strict_schema()}}
        else:
            payload['response_format']={'type':'json_object'}
        if s.model_thinking_enabled:
            payload['thinking']={'type':'enabled'};payload['reasoning_effort']=s.model_reasoning_effort
        else:payload['temperature']=0
        # Do not follow redirects carrying Authorization to a different host.
        response = self._get_http_client().post(s.model_base_url.rstrip("/") + "/chat/completions", headers=headers,
            json=payload)
        response.raise_for_status(); value = response.json()
        choice=value["choices"][0]
        return choice["message"]["content"], {**value.get("usage", {}),
            'provider_reported_model':value.get('model'),'finish_reason':choice.get('finish_reason')}
