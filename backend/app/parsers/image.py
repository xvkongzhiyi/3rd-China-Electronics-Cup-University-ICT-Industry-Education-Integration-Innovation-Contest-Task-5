import io
import json
import os,sys
from functools import lru_cache

import numpy as np
from PIL import Image

from .base import Fragment, ParseResult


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
    if not hasattr(utils,'SessionOptions'):
        return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
    options_factory=utils.SessionOptions;session_factory=utils.InferenceSession
    def options():
        value=options_factory();value.intra_op_num_threads=2;value.inter_op_num_threads=1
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


def parse_image(data: bytes, page_no: int | None = None) -> ParseResult:
    image = Image.open(io.BytesIO(data))
    if image.width * image.height > 60_000_000:
        raise ValueError("IMAGE_PIXEL_LIMIT")
    image.thumbnail((3000, 4000))
    array = np.asarray(image.convert("RGB"))
    engine=ocr_engine();rows, _ = engine(array)
    rows = rows or []
    result = ParseResult(metrics={"ocr_pages": 1,"ocr_device":os.getenv('ICT_OCR_DEVICE','cpu'),"ocr_intra_threads":2})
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
    return result
