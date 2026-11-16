import json

import httpx
import pymupdf
import pytest

from app.core.config import Settings
from app.extraction.llm_client import LLMClient, repair_bare_evidence_ids
from app.parsers import pdf
from app.parsers.base import ParseResult
from app.parsers.image import ocr_intra_threads
from app.services.ingestion import wait_for_parse
from concurrent.futures import Future


def test_ocr_thread_setting_is_bounded(monkeypatch):
    monkeypatch.setenv('ICT_OCR_INTRA_THREADS', '1')
    assert ocr_intra_threads() == 1
    monkeypatch.setenv('ICT_OCR_INTRA_THREADS', '9')
    with pytest.raises(ValueError, match='between 1 and 8'):
        ocr_intra_threads()


def test_parse_wait_drains_completed_model_work_without_waiting_for_attachment():
    parse = Future()
    completed = []

    def drain():
        completed.append('model persisted')
        parse.set_result('document parsed')

    assert wait_for_parse(parse, drain) == 'document parsed'
    assert completed == ['model persisted']


def test_pdf_ocr_page_timings_do_not_change_page_count(monkeypatch):
    with pymupdf.open() as doc:
        doc.new_page(width=32, height=32)
        data = doc.tobytes()
    monkeypatch.setattr(pdf, '_ocr_page', lambda *args: ParseResult(metrics={
        'ocr_pages': 1, 'pdf_render_ms': 2, 'ocr_prepare_ms': 3,
        'ocr_inference_ms': 4, 'ocr_page_ms': 9}))
    result = pdf.parse_pdf(data, Settings())
    assert result.metrics['ocr_pages'] == 1
    assert result.metrics['ocr_page_timings'] == [{
        'page': 1, 'render_ms': 2, 'prepare_ms': 3,
        'inference_ms': 4, 'total_ms': 9}]


def test_model_requests_reuse_one_http_connection_pool(monkeypatch):
    from app.extraction import llm_client
    original = httpx.Client
    created = []

    def handle(request):
        return httpx.Response(200, json={'model': 'deepseek-flash',
            'choices': [{'message': {'content': '{}'}}]})

    def make_client(**kwargs):
        created.append(1)
        return original(transport=httpx.MockTransport(handle), **kwargs)

    monkeypatch.setattr(llm_client.httpx, 'Client', make_client)
    client = LLMClient(Settings(model_name='deepseek-flash',
        model_base_url='https://gateway.invalid'))
    try:
        assert client._http('first')[0] == '{}'
        assert client._http('second')[0] == '{}'
        assert len(created) == 1
    finally:
        client.close()


def test_model_retry_timings_keep_extraction_result(tmp_path, monkeypatch):
    from app.extraction import llm_client
    settings = Settings(cache_dir=tmp_path, model_name='deepseek-flash',
        model_version='test', model_parameter_scale='unknown',
        model_base_url='https://gateway.invalid')
    client = LLMClient(settings)
    calls = []

    def fake_http(prompt, images):
        calls.append(prompt)
        if len(calls) == 1:
            raise ValueError('incomplete JSON')
        return json.dumps({'project_name': '测试项目', 'packages': []}), {}

    monkeypatch.setattr(client, '_http', fake_http)
    monkeypatch.setattr(llm_client.time, 'sleep', lambda seconds: None)
    result, metrics = client.extract('原文', 1)
    assert result.project_name == '测试项目'
    assert metrics['attempts'] == 2
    assert len(metrics['attempt_durations_ms']) == 2
    assert metrics['attempt_errors'] == ['ValueError']
    assert metrics['attempt_prompt_chars'][1] > metrics['attempt_prompt_chars'][0]
    assert metrics['attempt_response_chars'][0] == 0


def test_bare_evidence_id_repair_is_narrow_and_schema_checked():
    raw = ('{"project_name":"测试项目","packages":[{"key":"1",'
           '"evidence_ids": [F1, 23, F007],"awards":[]}]}')
    repaired, changed = repair_bare_evidence_ids(raw)
    assert changed
    assert json.loads(repaired)['packages'][0]['evidence_ids'] == [1, 23, 7]
    assert repair_bare_evidence_ids(repaired) == (repaired, False)
    unrelated = '{"project_name":"测试项目","packages":F1}'
    assert repair_bare_evidence_ids(unrelated) == (unrelated, False)
    quoted = '{"project_name":"测试项目","packages":[],"warnings":["\\\"evidence_ids\\\": [F1]"]}'
    assert repair_bare_evidence_ids(quoted) == (quoted, False)


def test_bare_evidence_ids_avoid_second_model_call(tmp_path, monkeypatch):
    settings = Settings(cache_dir=tmp_path, model_name='deepseek-flash',
        model_version='test', model_parameter_scale='unknown',
        model_base_url='https://gateway.invalid')
    client = LLMClient(settings)
    calls = []

    def fake_http(prompt, images):
        calls.append(prompt)
        return ('{"project_name":"测试项目","packages":['
                '{"key":"1","evidence_ids":[F1]}]}'), {}

    monkeypatch.setattr(client, '_http', fake_http)
    result, metrics = client.extract('原文', 1)
    assert result.packages[0].evidence_ids == [1]
    assert metrics['attempts'] == 1
    assert metrics['deterministic_repairs'] == ['bare_evidence_ids']
    assert len(calls) == 1
