import io
import json
import os,sys
import time
from functools import lru_cache

import numpy as np
from PIL import Image

from .base import Fragment, ParseResult


def ocr_intra_threads():
    value = int(os.getenv('ICT_OCR_INTRA_THREADS', '2'))
    if not 1 <= value <= 8:
        raise ValueError('ICT_OCR_INTRA_THREADS must be between 1 and 8')
    return value


@lru_cache(maxsize=1)
def ocr_engine():
    import cv2
    cv2.setNumThreads(1)
    extra=os.getenv('ICT_OCR_ORT_DIR')
    if extra and extra not in sys.path:sys.path.insert(0,extra)
    from rapidocr_onnxruntime import RapidOCR
    from rapidocr_onnxruntime import utils
    # Older RapidOCR silently ignores global thread kwargs. Its session factory
    # must receive bounded options for all three ONNX models.
    threads=ocr_intra_threads()
    if not hasattr(utils,'SessionOptions'):
        return RapidOCR(intra_op_num_threads=threads, inter_op_num_threads=1)
    options_factory=utils.SessionOptions;session_factory=utils.InferenceSession
    def options():
        value=options_factory();value.intra_op_num_threads=threads;value.inter_op_num_threads=1
        return value
    gpu=os.getenv('ICT_OCR_DEVICE','cpu')=='cuda'
    def session(*args,**kwargs):
        if gpu:
            kwargs['providers']=[('CUDAExecutionProvider',{'device_id':0,'gpu_mem_limit':2*1024**3,
                'cudnn_conv_algo_search':'HEURISTIC','arena_extend_strategy':'kSameAsRequested'}),'CPUExecutionProvider']
        value=session_factory(*args,**kwargs)
        if gpu and 'CUDAExecutionProvider' not in value.get_providers():raise RuntimeError('OCR_CUDA_UNAVAILABLE')
        return value
    utils.SessionOptions=options;utils.InferenceSession=session
    try:return RapidOCR()
    finally:utils.SessionOptions=options_factory;utils.InferenceSession=session_factory


def parse_image(data: bytes, page_no: int | None = None, settings=None) -> ParseResult:
    started=time.perf_counter()
    image = Image.open(io.BytesIO(data))
    if image.width * image.height > 60_000_000:
        raise ValueError("IMAGE_PIXEL_LIMIT")
    image.thumbnail((3000, 4000))
    if settings is not None and settings.ocr_provider != "local":
        from .cloud_ocr import CloudOcrError, parse_cloud_image
        try:
            cloud_result = parse_cloud_image(image, settings, page_no)
            if cloud_result.fragments or not settings.ocr_fallback_local:
                return cloud_result
            cloud_warning = "CLOUD_OCR_EMPTY"
        except CloudOcrError as exc:
            # A comparison run must not silently mix providers. Production can
            # explicitly opt in to local recovery for transient cloud failures.
            if not settings.ocr_fallback_local or str(exc).endswith(("CREDENTIALS_MISSING", "SDK_MISSING")):
                raise
            cloud_warning = str(exc)
    else:
        cloud_warning = None
    array = np.asarray(image.convert("RGB"))
    prepared=time.perf_counter()
    engine=ocr_engine();rows, _ = engine(array)
    recognized=time.perf_counter()
    rows = rows or []
    result = ParseResult(metrics={"ocr_pages": 1,"ocr_device":os.getenv('ICT_OCR_DEVICE','cpu'),
        "ocr_intra_threads":ocr_intra_threads(),"ocr_prepare_ms":round((prepared-started)*1000),
        "ocr_inference_ms":round((recognized-prepared)*1000)})
    if not rows:
        result.warnings.append("OCR_EMPTY")
    # Keep tokens on a visual line together so tables retain column order.
    groups = []
    for box, text, confidence in sorted(rows or [], key=lambda r: (r[0][0][1], r[0][0][0])):
        confidence = float(confidence)
        y = sum(p[1] for p in box) / 4
        height = max(p[1] for p in box) - min(p[1] for p in box)
        group = next((g for g in reversed(groups[-4:]) if abs(g[0] - y) < max(8, height * .6)), None)
        if group is None:
            group = [y, []]; groups.append(group)
        group[1].append((box[0][0], text, box))
        if confidence < .7: result.warnings.append("OCR_LOW_CONFIDENCE")
    for y, values in sorted(groups):
        values.sort(key=lambda v: v[0])
        result.fragments.append(Fragment(" | ".join(v[1] for v in values), page_no=page_no,
                                         bbox_json=json.dumps([v[2] for v in values])))
    result.warnings = sorted(set(result.warnings))
    if cloud_warning:
        result.warnings.append("CLOUD_OCR_FALLBACK_LOCAL")
        result.warnings.append(cloud_warning)
        result.metrics["ocr_provider"] = "local_fallback"
        result.metrics["ocr_api_calls"] = 0 if cloud_warning == "CLOUD_OCR_IMAGE_TOO_LARGE" else 1
    return result
