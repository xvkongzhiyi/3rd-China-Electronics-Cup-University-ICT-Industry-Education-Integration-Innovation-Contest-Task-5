"""Bounded parser lookahead, concurrent with model inference, without DB writes."""
import os,json,time,threading,zipfile
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED
from multiprocessing import get_context
from app.parsers.archive import walk_archive
from app.parsers.registry import parse_document,atomic_json
from app.services.archives import _extract_source_id

def initialize():
    for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False);pymupdf.TOOLS.mupdf_display_warnings(False)

def parse_to_cache(data,name,settings,batch_id):
    result=parse_document(data,name,settings,batch_id)
    return {'cache_hit':result.metrics.get('cache_hit',False),'duration_ms':result.metrics.get('duration_ms',0),
        'parser':result.metrics.get('parser'),'ocr_pages':result.metrics.get('ocr_pages',0)}

class ParserPrefetch:
    def __init__(self,path,settings,batch_id,completed=()):
        self.path=path;self.settings=settings;self.batch_id=batch_id;self.completed=set(completed)
        self.stop=threading.Event();self.thread=None
    def start(self):
        if self.settings.parser_prefetch_workers>0 and self.path.exists():
            self.thread=threading.Thread(target=self.run,name='parser-lookahead',daemon=True);self.thread.start()
    def close(self):
        self.stop.set()
        if self.thread:self.thread.join()
    def run(self):
        s=self.settings;began=time.monotonic();stats={'submitted':0,'completed':0,'cache_hits':0,'errors':0,'model_calls':0};pending=set()
        report=s.cache_dir/str(self.batch_id)/'prefetch-report.json'
        def consume(done):
            for f in done:
                pending.remove(f)
                try:
                    result=f.result();stats['completed']+=1;stats['cache_hits']+=int(result['cache_hit'])
                except Exception:stats['errors']+=1
        try:
            with zipfile.ZipFile(self.path) as archive,ProcessPoolExecutor(max_workers=s.parser_prefetch_workers,mp_context=get_context('spawn'),initializer=initialize) as pool:
                entries=sorted((f for f in archive.infolist() if not f.is_dir() and _extract_source_id(f.filename) not in self.completed),key=lambda f:-f.file_size)
                for entry in entries:
                    if self.stop.is_set():break
                    leaves=sorted(walk_archive(archive.read(entry),s),key=lambda f:-len(f.data))
                    for leaf in leaves:
                        if self.stop.is_set():break
                        if leaf.kind not in {'pdf','docx','doc','xlsx','xls','image'}:continue
                        while len(pending)>=s.parser_prefetch_workers*2:
                            done,_=wait(pending,return_when=FIRST_COMPLETED);consume(done)
                        pending.add(pool.submit(parse_to_cache,leaf.data,leaf.name,s,self.batch_id));stats['submitted']+=1
                while pending:
                    done,_=wait(pending,return_when=FIRST_COMPLETED);consume(done)
        except Exception as exc:stats['error_type']=type(exc).__name__
        finally:atomic_json(report,{'kind':'parser lookahead inside ingestion clock','workers':s.parser_prefetch_workers,
            'elapsed_seconds':round(time.monotonic()-began,3),**stats})
