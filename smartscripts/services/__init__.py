"""
smartscripts.services
---------------------
Core service utilities for SmartScripts.

Avoid importing API or AI layers here to prevent circular imports.
"""

# ---------------------- Standard Libraries -------------------
from pathlib import Path
from typing import Union, Callable

# ---------------------- Third-party Libraries ----------------
from PIL import Image, ImageFilter, ImageOps
import numpy as np
import cv2

# ---------------------- Overlay & Review ----------------------
from .overlay_service import add_overlay
from .review_service import (
    get_review_history,
    get_latest_override,
    process_teacher_review,
    override_diff,
)

# ---------------------- Analytics -----------------------------
from .analytics_service import (
    compute_success_rates,
    aggregate_feedback,
    compute_average_score,
)

# ---------------------- Correct ZIP Generator -----------------
from smartscripts.utils.attendance_helpers import generate_review_zip

# ---------------------- Feedback / Reports / PDF --------------
try:
    from .feedback_service import save_feedback
except ModuleNotFoundError:
    save_feedback = None

try:
    from .pdf_service import generate_pdf
except ModuleNotFoundError:
    generate_pdf = None

try:
    from .report_service import generate_report
except ModuleNotFoundError:
    generate_report = None

# ---------------------- Marksheet / Results export ------------
from .marksheet_export_service import export_student_results

# ---------------------- File management -----------------------
from .file_manager import save_uploaded_file, get_file_url

# ---------------------- Attendance / Presence -----------------
from .attendance_service import update_attendance, generate_presence_csv

# ---------------------- Bulk upload / PDF splitting ----------
from .bulk_upload_service import handle_bulk_upload

# ---------------------- Export / Overrides --------------------
from .export_service import (
    export_submissions_to_csv,
    export_submissions_to_pdf,
    export_student_zip,
    export_override_csv,
    export_grading_results,
)

# ---------------------- OCR / Math Services -------------------
try:
    from .math_ocr import extract_formula, latex_from_mathpix, parse_sympy
except ModuleNotFoundError:
    extract_formula = latex_from_mathpix = parse_sympy = None

# ---------------------- OCR / Preprocessing Helpers ----------
try:
    from smartscripts.ai.ocr_preprocess import (
        ensure_rgb,          # Converts any input to RGB PIL Image
        deskew_cv2,          # Deskew using OpenCV
        adaptive_binarize,   # Adaptive binarization for OCR
        enhance_for_ocr      # Full OCR enhancement pipeline
    )
except ModuleNotFoundError:
    ensure_rgb = deskew_cv2 = adaptive_binarize = enhance_for_ocr = None

# ---------------------- OCR / Pipeline helpers ----------------
def _import_ocr_helpers():
    """
    Lazy import for OCR pipeline to avoid circular imports.
    Returns:
        Tuple of (ensure_rgb, pdf_bytes_to_images, pdf_to_images, is_front_page, detect_qr_code)
    """
    try:
        from .ocr_pipeline import pdf_bytes_to_images, pdf_to_images
        from .ocr_frontpage import is_front_page, has_qr_code as detect_qr_code
        return ensure_rgb, pdf_bytes_to_images, pdf_to_images, is_front_page, detect_qr_code
    except Exception:
        return ensure_rgb, None, None, None, None

ensure_rgb, pdf_bytes_to_images, pdf_to_images, is_front_page, detect_qr_code = _import_ocr_helpers()

# ---------------------- __all__ --------------------------------
__all__ = [
    # Overlay & Review
    "add_overlay",
    "get_review_history",
    "get_latest_override",
    "process_teacher_review",
    "override_diff",
    "generate_review_zip",

    # Analytics
    "compute_success_rates",
    "aggregate_feedback",
    "compute_average_score",

    # Feedback / Reports / PDF
    "save_feedback",
    "generate_pdf",
    "generate_report",

    # Marksheet / Results export
    "export_student_results",

    # File management
    "save_uploaded_file",
    "get_file_url",

    # Attendance / Presence
    "update_attendance",
    "generate_presence_csv",

    # Bulk upload
    "handle_bulk_upload",

    # Export / Overrides
    "export_submissions_to_csv",
    "export_submissions_to_pdf",
    "export_student_zip",
    "export_override_csv",
    "export_grading_results",

    # OCR / Math Services
    "extract_formula",
    "latex_from_mathpix",
    "parse_sympy",

    # OCR / Preprocessing
    "ensure_rgb",
    "deskew_cv2",
    "adaptive_binarize",
    "enhance_for_ocr",

    # OCR / Pipeline helpers
    "pdf_bytes_to_images",
    "pdf_to_images",
    "is_front_page",
    "detect_qr_code",
]
