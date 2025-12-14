# ---------------------------------------------------------------
# File: smartscripts/services/ocr_pipeline.py
# Purpose:
#   Full pipeline for:
#       • PDF → images
#       • Detect front-page boundaries using QR codes
#       • Extract Student Name + ID using improved OCR with fuzzy corrections
#       • Split PDF by student
#       • Export structured OCR metadata
# ---------------------------------------------------------------

import json
import io
from pathlib import Path
from typing import List, Dict, Union, Optional, Tuple
from PIL import Image
import logging
import torch

from smartscripts.ai.ocr_preprocess import ensure_rgb
from smartscripts.services.ocr_frontpage import (
    extract_front_page_metadata,
    has_qr_code,
    fuzzy_correct_name,
    fuzzy_correct_id
)
from smartscripts.utils.pdf_helpers import (
    pdf_to_images,
    pdf_bytes_to_images,
    split_pdf_by_page_ranges
)

logger = logging.getLogger(__name__)

# Prevent CPU oversubscription
torch.set_num_threads(1)

# ============================================================
# PDF → IMAGES WRAPPER
# ============================================================

def pdf_to_images_wrapper(
    pdf_input: Union[str, Path, bytes, io.BytesIO],
    dpi: int = 300
) -> List[Image.Image]:
    """Convert PDF input (path or bytes) into RGB PIL images."""
    if isinstance(pdf_input, (bytes, bytearray, io.BytesIO)):
        np_images = pdf_bytes_to_images(pdf_input, dpi=dpi)
    else:
        np_images = pdf_to_images(str(pdf_input), dpi=dpi)

    return [
        Image.fromarray(arr.astype("uint8")).convert("RGB")
        for arr in np_images
    ]

# ============================================================
# QR-BASED STUDENT RANGE DETECTION
# ============================================================

def detect_student_ranges(images: List[Image.Image]) -> List[Dict[str, int]]:
    """Each QR code marks the start of a new student script."""
    ranges = []
    current_start = None

    for idx, img in enumerate(images):
        if has_qr_code(img):
            if current_start is None:
                current_start = idx
            else:
                ranges.append({"start": current_start, "end": idx - 1})
                current_start = idx

    if current_start is not None:
        ranges.append({"start": current_start, "end": len(images) - 1})

    return ranges

# ============================================================
# FRONT PAGE NAME + ID EXTRACTION
# ============================================================

def extract_name_id_from_image(
    image_input,
    valid_names: Optional[List[str]] = None,
    valid_ids: Optional[List[str]] = None
) -> Tuple[str, str, str, str]:
    """
    Extract student name & ID from front page with fuzzy correction.
    """
    img = ensure_rgb(image_input)
    meta = extract_front_page_metadata(
        img,
        valid_names=valid_names,
        valid_ids=valid_ids
    )

    raw_name = meta["fields"]["student_name"]["text"]
    raw_id = meta["fields"]["student_id"]["text"]

    corrected_name = fuzzy_correct_name(raw_name, valid_names)
    corrected_id = fuzzy_correct_id(raw_id, valid_ids)

    meta["fields"]["student_name"]["text"] = corrected_name
    meta["fields"]["student_id"]["text"] = corrected_id

    engine_info = {
        "name_engine": meta["fields"]["student_name"].get("engine"),
        "id_engine": meta["fields"]["student_id"].get("engine")
    }

    return (
        corrected_id,
        corrected_name,
        json.dumps(meta, ensure_ascii=False),
        json.dumps(engine_info, ensure_ascii=False)
    )

# ============================================================
# FULL OCR PIPELINE
# ============================================================

def run_student_script_ocr_pipeline(
    pdf_input: Union[str, Path, bytes, io.BytesIO],
    output_dir: Optional[Union[str, Path]] = None,
    valid_names: Optional[List[str]] = None,
    valid_ids: Optional[List[str]] = None,
    extract_only_id_name: bool = False
) -> Dict:
    """
    End-to-end OCR pipeline for multi-student exam scripts.
    """
    pdf_is_bytes = isinstance(pdf_input, (bytes, bytearray, io.BytesIO))
    pdf_path = Path("temp_input.pdf") if pdf_is_bytes else Path(pdf_input)

    if pdf_is_bytes:
        with open(pdf_path, "wb") as f:
            f.write(
                pdf_input.getvalue()
                if isinstance(pdf_input, io.BytesIO)
                else pdf_input
            )

    if output_dir is None:
        output_dir = pdf_path.parent / "ocr_output"
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    images = pdf_to_images_wrapper(pdf_input)
    ranges = detect_student_ranges(images)

    results = {
        "pdf": str(pdf_path),
        "total_pages": len(images),
        "students_detected": len(ranges),
        "ranges": ranges,
        "students": []
    }

    if not pdf_is_bytes and ranges and not extract_only_id_name:
        split_pdf_by_page_ranges(
            str(pdf_path),
            str(output_dir),
            [(r["start"], r["end"]) for r in ranges]
        )

    for idx, r in enumerate(ranges):
        student_record = {
            "student_index": idx + 1,
            "start_page": r["start"],
            "end_page": r["end"],
            "student_id": None,
            "student_name": None,
            "front_page_ocr_meta": None,
            "front_page_ocr_engine": None,
        }

        try:
            sid, name, meta_json, engine_json = extract_name_id_from_image(
                images[r["start"]],
                valid_names=valid_names,
                valid_ids=valid_ids
            )

            # ✅ CONFIRM EXTRACTION SUCCESS
            logger.info(
                "Extracted front page: ID=%s NAME=%s",
                sid, name
            )

            student_record["student_id"] = sid
            student_record["student_name"] = name

            if not extract_only_id_name:
                student_record["front_page_ocr_meta"] = meta_json
                student_record["front_page_ocr_engine"] = engine_json

        except Exception as e:
            student_record["front_page_error"] = str(e)
            logger.exception(
                "Front page OCR failed for student %s",
                idx + 1
            )

        results["students"].append(student_record)

        if extract_only_id_name:
            continue

    out_json = output_dir / "ocr_results.json"
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2, ensure_ascii=False)

    logger.info(
        "OCR pipeline completed. Results saved to %s",
        out_json
    )

    return results
