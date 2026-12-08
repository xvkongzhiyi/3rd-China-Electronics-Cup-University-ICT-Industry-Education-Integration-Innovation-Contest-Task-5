"""五场景 API 延迟探针；统计客户端耗时和后端 query_ms。"""
from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.parse
import urllib.request
from typing import Any

def call(method: str, url: str, body: Any = None) -> tuple[float, float]:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json", "Accept": "application/json"})
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=30) as response: payload = json.load(response)
    return (time.perf_counter() - started) * 1000, float(payload["query_ms"])

def percentile(values: list[float], ratio: float) -> float:
    ordered = sorted(values); return ordered[min(len(ordered) - 1, int(len(ordered) * ratio))]

def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--base-url", default="http://localhost/api/v1"); parser.add_argument("--batch-id", type=int, required=True); parser.add_argument("--purchaser-id", type=int, required=True); parser.add_argument("--supplier-ids", type=int, nargs="+", required=True); parser.add_argument("--runs", type=int, default=20); parser.add_argument("--threshold-ms", type=float, default=1000)
    args = parser.parse_args()
    if len(set(args.supplier_ids)) < 2: parser.error("--supplier-ids requires at least two distinct ids")
    base=args.base_url.rstrip("/"); query=urllib.parse.urlencode({"batch_id":args.batch_id,"limit":5})
    body={"batch_id":args.batch_id,"supplier_ids":list(dict.fromkeys(args.supplier_ids)),"page":1,"size":20}
    endpoints=[("S1","GET",f"{base}/analytics/purchasers/{args.purchaser_id}/top-suppliers?{query}",None),("S2","GET",f"{base}/analytics/purchasers/{args.purchaser_id}/frequent-bidders?{query}&combo_limit=5",None),("S3","GET",f"{base}/analytics/suppliers/{args.supplier_ids[0]}/co-bidders?{query}",None),("S4","POST",f"{base}/analytics/common-purchasers",body),("S5","POST",f"{base}/analytics/joint-bids",body)]
    failed=False
    for name,method,url,payload in endpoints:
        client=[]; server=[]
        for _ in range(args.runs): elapsed, query_ms=call(method,url,payload); client.append(elapsed); server.append(query_ms)
        average=statistics.fmean(client); p95=percentile(client,.95); ok=average<args.threshold_ms; failed |= not ok
        print(f"{name}: client avg={average:.1f}ms p95={p95:.1f}ms; server avg={statistics.fmean(server):.1f}ms; {'PASS' if ok else 'FAIL'}")
    return 1 if failed else 0

if __name__ == "__main__": raise SystemExit(main())
