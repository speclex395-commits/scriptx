# ---------------------------------------------------------------
# File: smartscripts/services/ocr_frontpage.py
# Purpose:
#   Accurate detection of student name & ID from exam front pages
#   using line-aware Tesseract label detection + robust cropping
#   + ensemble OCR fallback.
# ---------------------------------------------------------------

from typing import Tuple, Dict, List
from PIL import Image
import re
import logging
from pathlib import Path
from pyzbar.pyzbar import decode
import pytesseract
import concurrent.futures

from fuzzywuzzy import process

from smartscripts.ai.ocr_engine import (
    ocr_handwriting_name,
    ocr_handwriting_id,
)
from smartscripts.ai.ocr_preprocess import (
    ensure_rgb,
    preprocess_for_handwriting,
)

logger = logging.getLogger(__name__)

# ============================================================
# LINE-AWARE LABEL DETECTION  ✅ FIXED
# ============================================================

def detect_label_boxes(img: Image.Image):
    """
    Detect full label lines like:
      'Student Name:'
      'Student ID:'
    using Tesseract line-level layout data.
    """
    data = pytesseract.image_to_data(
        img, output_type=pytesseract.Output.DICT
    )

    name_box = None
    id_box = None

    n = len(data["text"])
    for i in range(n):
        word = (data["text"][i] or "").lower().strip()
        if not word:
            continue

        line_num = data["line_num"][i]

        # collect full line
        line_indices = [
            j for j in range(n)
            if data["line_num"][j] == line_num
        ]

        line_text = " ".join(
            (data["text"][j] or "") for j in line_indices
        ).lower()

        xs = [data["left"][j] for j in line_indices]
        ys = [data["top"][j] for j in line_indices]
        ws = [data["width"][j] for j in line_indices]
        hs = [data["height"][j] for j in line_indices]

        x1 = min(xs)
        y1 = min(ys)
        x2 = max(xs[k] + ws[k] for k in range(len(xs)))
        y2 = max(ys[k] + hs[k] for k in range(len(ys)))

        if "student name" in line_text:
            name_box = (x1, y1, x2, y2)

        if "student id" in line_text:
            id_box = (x1, y1, x2, y2)

    return name_box, id_box


# ============================================================
# SAME-LINE HANDWRITING CROP  ✅ FIXED
# ============================================================

def crop_to_right_of_label(
    img: Image.Image,
    label_box,
    expand_px: int = 20
):
    """
    Crop handwriting appearing on the SAME LINE as the label.
    """
    if label_box is None:
        return None

    x1, y1, x2, y2 = label_box
    w, h = img.size

    return img.crop((
        x2 + expand_px,
        max(0, y1 - 10),
        w - 10,
        min(h, y2 + 10)
    ))


# ============================================================
# QR CODE / FRONT PAGE CHECK
# ============================================================

def has_qr_code(img: Image.Image) -> bool:
    try:
        decoded = decode(img)
        return any(obj.type == "QRCODE" for obj in decoded)
    except Exception:
        return False


def is_front_page(img: Image.Image) -> bool:
    return has_qr_code(img)


# ============================================================
# CLEANING HELPERS
# ============================================================

def clean_name(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"[_\-\u2014]+", " ", text)
    text = re.sub(r"(?i)student\s*name[:\-\s]*", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if text.isdigit() or len(text) < 2:
        return ""
    return " ".join(w.capitalize() for w in text.split())


def clean_id(raw: str) -> str:
    return re.sub(r"[^0-9]", "", raw or "")


# ============================================================
# FUZZY CORRECTION
# ============================================================

def fuzzy_correct_name(name: str, valid_names: List[str] = None) -> str:
    if not name:
        return ""
    if valid_names:
        best, score = process.extractOne(name, valid_names)
        if score >= 80:
            return best
    return name


def fuzzy_correct_id(student_id: str, valid_ids: List[str] = None) -> str:
    if not student_id:
        return ""
    student_id = re.sub(r"[Oo]", "0", student_id)
    student_id = re.sub(r"[IiLl]", "1", student_id)
    student_id = clean_id(student_id)
    if valid_ids:
        best, score = process.extractOne(student_id, valid_ids)
        if score >= 90:
            return best
    return student_id


# ============================================================
# FRONT PAGE METADATA EXTRACTOR  ✅ FIXED
# ============================================================

def extract_front_page_metadata(
    image_input,
    debug_save_dir: str = None,
    valid_names: List[str] = None,
    valid_ids: List[str] = None
) -> dict:

    img = ensure_rgb(image_input)
    fields = {}

    # --- DETECT LABELS ---
    name_label, id_label = detect_label_boxes(img)

    name_crop = crop_to_right_of_label(img, name_label)
    id_crop   = crop_to_right_of_label(img, id_label)

    # ✅ SAFE FALLBACKS (CRITICAL FIX)
    if name_crop is None:
        name_crop = img.crop((
            0,
            int(img.height * 0.30),
            img.width,
            int(img.height * 0.55)
        ))

    if id_crop is None:
        id_crop = img.crop((
            0,
            int(img.height * 0.35),
            img.width,
            int(img.height * 0.60)
        ))

    # Debug crops
    if debug_save_dir:
        Path(debug_save_dir).mkdir(parents=True, exist_ok=True)
        name_crop.save(Path(debug_save_dir) / "debug_name_crop.png")
        id_crop.save(Path(debug_save_dir) / "debug_id_crop.png")

    # --- OCR PARALLEL ---
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        fut_name = ex.submit(
            ocr_handwriting_name,
            preprocess_for_handwriting(name_crop)
        )
        fut_id = ex.submit(
            ocr_handwriting_id,
            preprocess_for_handwriting(id_crop)
        )

        name_res = fut_name.result()
        id_res = fut_id.result()

    raw_name = name_res.get("text", "")
    raw_id = id_res.get("text", "")

    fields["student_name"] = {
        "text": fuzzy_correct_name(
            clean_name(raw_name),
            valid_names
        ),
        "raw": raw_name,
        "engine": name_res.get("engine"),
        "confidence": name_res.get("confidence", 0.0),
    }

    fields["student_id"] = {
        "text": fuzzy_correct_id(
            raw_id,
            valid_ids
        ),
        "raw": raw_id,
        "engine": id_res.get("engine"),
        "confidence": id_res.get("confidence", 0.0),
    }

    logger.info(
        "Front page OCR → NAME='%s' ID='%s'",
        fields["student_name"]["text"],
        fields["student_id"]["text"],
    )

    return {"fields": fields}
