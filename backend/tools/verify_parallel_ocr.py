"""Compare actual development scan pages sequentially and in spawned workers."""
import time,json,hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
import pymupdf
from app.parsers.pdf import _ocr_page,_parallel_page,_initialize_page_worker

def main():
 root=Path(__file__).resolve().parents[1];source=root/'artifacts/quality-eval-v1/sources/t20260601_26667066'
 with pymupdf.open() as combined:
  for index,page in [(3,0),(6,0),(3,1)]:
   with pymupdf.open(source/(str(index)+'.pdf')) as doc:combined.insert_pdf(doc,from_page=page,to_page=page)
  data=combined.tobytes()
 began=time.perf_counter()
 with pymupdf.open(stream=data,filetype='pdf') as doc:sequential={p:_ocr_page(doc,p,None,'probe','original development scan') for p in range(3)}
 seq_seconds=time.perf_counter()-began;began=time.perf_counter()
 with ProcessPoolExecutor(max_workers=3,mp_context=get_context('spawn'),initializer=_initialize_page_worker,initargs=(data,None,'probe','original development scan')) as pool:parallel=dict(pool.map(_parallel_page,range(3)))
 par_seconds=time.perf_counter()-began
 matches={p:sequential[p].fragments==parallel[p].fragments and sequential[p].warnings==parallel[p].warnings for p in range(3)}
 result={'original_pdf_sha256':hashlib.sha256(data).hexdigest(),'pages':3,'sequential_seconds':seq_seconds,'parallel_seconds_including_startup':par_seconds,'page_fragment_and_warning_matches':matches,'all_equal':all(matches.values()),'model_calls':0,'reference_answers_used':False}
 out=root/'artifacts/full-input-audit/parallel-ocr-original-pages.json';out.write_text(json.dumps(result,indent=2));print(json.dumps(result));assert result['all_equal']

if __name__=='__main__':main()
