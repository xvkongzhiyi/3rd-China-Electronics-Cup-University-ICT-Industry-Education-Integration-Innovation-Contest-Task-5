from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import time
from app.core.config import Settings
from app.parsers import registry,html

def test_concurrent_requests_parse_the_same_source_only_once(tmp_path,monkeypatch):
 calls=[];mutex=Lock();original=html.parse_html
 def counted(data):
  with mutex:calls.append(1)
  time.sleep(.05);return original(data)
 monkeypatch.setattr(html,'parse_html',counted)
 s=Settings(cache_dir=tmp_path);data=b'<html><p>Single original source</p></html>'
 with ThreadPoolExecutor(max_workers=4) as pool:
  results=list(pool.map(lambda _:registry.parse_document(data,'source.html',s,1),range(4)))
 assert len(calls)==1 and sum(r.metrics['cache_hit'] for r in results)==3
 assert all(r.fragments[0].text==results[0].fragments[0].text for r in results)
