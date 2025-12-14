# ---------------------------------------------------------------
# File: smartscripts/ai/ocr_engine.py
# Purpose:
#   Unified OCR engine for handwriting + numeric ID
#   using Qwen2.5-VL-7B-Instruct on GPU/CPU with fallback
#   to TrOCR/EasyOCR/Paddle/Tesseract and parallel execution.
# ---------------------------------------------------------------

from typing import Optional, List
import re
import numpy as np
from PIL import Image
from difflib import SequenceMatcher
import torch
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

logger = logging.getLogger(__name__)

# ============================================================
# OPTIONAL OCR DEPENDENCIES
# ============================================================

try:
    import pytesseract
except Exception:
    pytesseract = None

try:
    import easyocr
except Exception:
    easyocr = None

try:
    from transformers import pipeline
except Exception:
    pipeline = None

try:
    from paddleocr import PaddleOCR
except Exception:
    PaddleOCR = None

# ============================================================
# LAZY-LOADED ENGINES
# ============================================================

_TROCR_PIPELINE = None
_QWEN_PIPELINE = None
_EASYOCR_READER = None
_PADDLE_READER = None

# ============================================================
# LOADERS
# ============================================================

def load_trocr_pipeline():
    global _TROCR_PIPELINE
    if _TROCR_PIPELINE is not None:
        return _TROCR_PIPELINE
    if pipeline is None:
        return None
    try:
        _TROCR_PIPELINE = pipeline(
            "image-to-text",
            model="microsoft/trocr-large-handwritten",
            device="cpu"
        )
    except Exception:
        try:
            _TROCR_PIPELINE = pipeline(
                "image-to-text",
                model="microsoft/trocr-base-handwritten",
                device="cpu"
            )
        except Exception:
            _TROCR_PIPELINE = None
    return _TROCR_PIPELINE


def load_qwen_pipeline():
    global _QWEN_PIPELINE
    if _QWEN_PIPELINE is not None:
        return _QWEN_PIPELINE
    if pipeline is None:
        return None
    try:
        device = (
            0
            if torch.cuda.is_available()
            and torch.cuda.get_device_properties(0).total_memory > 4e9
            else "cpu"
        )
        _QWEN_PIPELINE = pipeline(
            "image-to-text",
            model="Qwen/Qwen2.5-VL-7B-Instruct",
            trust_remote_code=True,
            device=device,
        )
    except Exception as e:
        logger.warning("Failed to load Qwen pipeline: %s", e)
        _QWEN_PIPELINE = None
    return _QWEN_PIPELINE


def load_easyocr():
    global _EASYOCR_READER
    if _EASYOCR_READER is not None:
        return _EASYOCR_READER
    if easyocr is None:
        return None
    try:
        _EASYOCR_READER = easyocr.Reader(
            ["en"], gpu=torch.cuda.is_available()
        )
    except Exception:
        _EASYOCR_READER = None
    return _EASYOCR_READER


def load_paddle():
    global _PADDLE_READER
    if _PADDLE_READER is not None:
        return _PADDLE_READER
    if PaddleOCR is None:
        return None
    try:
        _PADDLE_READER = PaddleOCR(
            use_angle_cls=True, lang="en", show_log=False
        )
    except Exception:
        _PADDLE_READER = None
    return _PADDLE_READER


# ============================================================
# TEXT UTILITIES
# ============================================================

def safe_ocr_text(value) -> str:
    if not value:
        return ""
    if isinstance(value, list):
        value = " ".join(str(v) for v in value)
    if not isinstance(value, str):
        value = str(value)
    value = re.sub(r"[\x00-\x1F\x7F-\x9F]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    if re.fullmatch(r"[0\s\W]+", value):
        return ""
    return value


def fuzzy_merge(t1: str, t2: str) -> str:
    if not t1:
        return t2
    if not t2:
        return t1

    n1 = re.sub(r"[^0-9]", "", t1)
    n2 = re.sub(r"[^0-9]", "", t2)
    if n1 and n2:
        return t1 if len(n1) >= len(n2) else t2

    ratio = SequenceMatcher(None, t1, t2).ratio()
    if ratio > 0.80:
        return t1 if len(t1) >= len(t2) else t2

    return (
        f"{t1} {t2}"
        if len(t1) >= len(t2)
        else f"{t2} {t1}"
    )


# ============================================================
# OCR ENGINE IMPLEMENTATIONS
# ============================================================

def ocr_trocr(img: Image.Image) -> str:
    pipe = load_trocr_pipeline()
    if pipe is None:
        return ""
    try:
        out = pipe(img)
        if isinstance(out, list) and out:
            return safe_ocr_text(
                out[0].get("generated_text", "")
            )
        if isinstance(out, dict):
            return safe_ocr_text(
                out.get("generated_text", "")
            )
    except Exception:
        return ""
    return ""


def ocr_qwen(img: Image.Image) -> str:
    pipe = load_qwen_pipeline()
    if pipe is None:
        return ""
    try:
        w, h = img.size
        max_dim = 1024
        scale = min(max_dim / w, max_dim / h, 1.0)
        if scale < 1.0:
            img = img.resize(
                (int(w * scale), int(h * scale))
            )
        out = pipe(img)
        if isinstance(out, list) and out:
            return safe_ocr_text(
                out[0].get("generated_text", "")
            )
    except RuntimeError as e:
        if "out of memory" in str(e):
            torch.cuda.empty_cache()
            logger.warning(
                "Qwen OOM, retrying on CPU"
            )
            _QWEN_PIPELINE.device = "cpu"
            return ocr_qwen(img)
    except Exception as e:
        logger.warning("Qwen OCR failed: %s", e)
    return ""


def ocr_tesseract(
    img: Image.Image, config: str = ""
) -> str:
    if pytesseract is None:
        return ""
    try:
        return safe_ocr_text(
            pytesseract.image_to_string(
                img, config=config
            )
        )
    except Exception:
        return ""


def ocr_easyocr(img: Image.Image) -> str:
    reader = load_easyocr()
    if reader is None:
        return ""
    try:
        return safe_ocr_text(
            reader.readtext(
                np.array(img), detail=0
            )
        )
    except Exception:
        return ""


def ocr_paddle(img: Image.Image) -> str:
    reader = load_paddle()
    if reader is None:
        return ""
    try:
        arr = np.array(img)
        result = reader.ocr(arr, cls=True)
        texts = []
        for block in result:
            for line in block:
                if isinstance(line, dict):
                    texts.append(
                        line.get("text", "")
                    )
                else:
                    texts.append(line[1][0])
        return safe_ocr_text(" ".join(texts))
    except Exception:
        return ""


# ============================================================
# PARALLEL FIELD-LEVEL ENSEMBLE OCR  ✅ FIXED
# ============================================================

def ocr_field_ensemble(
    img: Image.Image,
    field_type: str = "handwriting",
    timeout: int = 20,
) -> dict:

    if field_type == "handwriting":
        engines = [
            ocr_qwen,
            ocr_trocr,
            ocr_paddle,
            ocr_easyocr,
        ]
    elif field_type == "printed":
        engines = [
            ocr_qwen,
            ocr_tesseract,
            ocr_paddle,
            ocr_easyocr,
        ]
    elif field_type == "numeric":
        engines = [
            ocr_qwen,
            ocr_tesseract,
            ocr_easyocr,
            ocr_paddle,
        ]
    else:
        engines = [ocr_tesseract]

    results = []

    def run_engine(fn):
        try:
            return {
                "engine": fn.__name__,
                "text": fn(img),
            }
        except Exception:
            return {
                "engine": fn.__name__,
                "text": "",
            }

    with ThreadPoolExecutor(
        max_workers=len(engines)
    ) as executor:
        futures = {
            executor.submit(run_engine, fn): fn.__name__
            for fn in engines
        }
        for future in as_completed(futures):
            try:
                res = future.result(timeout=timeout)
                if res["text"]:
                    results.append(res)
            except Exception as e:
                logger.warning(
                    "Engine %s failed: %s",
                    futures[future],
                    e,
                )

    if not results:
        return {"engine": None, "text": ""}

    merged_text = results[0]["text"]
    merged_engine = results[0]["engine"]

    for r in results[1:]:
        merged_text = fuzzy_merge(
            merged_text, r["text"]
        )

    # ===============================
    # ✅ NUMERIC SANITY CHECK
    # ===============================
    if field_type == "numeric":
        merged_text = (
            merged_text.upper()
            .replace("I", "1")
            .replace("L", "1")
            .replace("O", "0")
            .replace("Q", "0")
        )
        merged_text = re.sub(
            r"[^0-9]", "", merged_text
        )

        # 🚫 Reject too-short IDs
        if len(merged_text) < 4:
            merged_text = ""

    # ===============================
    # ✅ HANDWRITING GUARD
    # ===============================
    if field_type == "handwriting":
        merged_text = re.sub(
            r"[\d\W_]+", " ", merged_text
        ).strip()

        # 🚫 Reject paragraphs / noisy pages
        if len(merged_text.split()) > 6:
            merged_text = ""

    return {
        "engine": merged_engine,
        "text": merged_text,
    }


# ============================================================
# HIGH-LEVEL WRAPPERS
# ============================================================

def ocr_handwriting_name(
    img: Image.Image
) -> dict:
    result = ocr_field_ensemble(
        img, field_type="handwriting"
    )
    return {
        "engine": result["engine"] or "ensemble",
        "text": result["text"],
        "name": result["text"],
    }


def ocr_handwriting_id(
    img: Image.Image
) -> dict:
    result = ocr_field_ensemble(
        img, field_type="numeric"
    )
    return {
        "engine": result["engine"] or "ensemble",
        "text": result["text"],
        "id": result["text"],
    }


def ocr_student_frontpage(
    img_name: Image.Image,
    img_id: Image.Image,
) -> dict:
    name_result = ocr_handwriting_name(img_name)
    id_result = ocr_handwriting_id(img_id)
    return {
        "name": name_result["name"],
        "student_id": id_result["id"],
        "name_engine": name_result["engine"],
        "id_engine": id_result["engine"],
    }
