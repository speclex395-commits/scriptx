# --------------------------------------------------------------
# File: smartscripts/services/file_manager.py
# Purpose:
#   - File upload management
#   - Class list parsing
#   - PDF splitting (using front-page detection + OCR fields)
#   - Export helpers
# --------------------------------------------------------------

import csv
import uuid
import zipfile
import logging
from typing import Optional, List, Dict
from pathlib import Path

from flask import current_app
from werkzeug.utils import secure_filename

from smartscripts.utils import csv_helpers
from smartscripts.services.ocr_pipeline import pdf_to_images
from smartscripts.services.ocr_frontpage import (
    is_front_page,
    extract_name_id_from_image
)

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "txt", "csv"}


# --------------------------------------------------------------
# Upload Helpers
# --------------------------------------------------------------

def get_upload_root() -> Path:
    """Return and create static/uploads directory."""
    static_folder = current_app.static_folder
    if not static_folder:
        raise RuntimeError("Flask static folder not configured")

    upload_root = Path(static_folder) / "uploads"
    upload_root.mkdir(parents=True, exist_ok=True)
    return upload_root


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def generate_unique_filename(filename: str) -> str:
    return f"{uuid.uuid4().hex}_{secure_filename(filename)}"


def save_uploaded_file(file_storage, file_type: str, test_id: int,
                       student_id: Optional[str] = None) -> str:
    """Save uploaded file to structured folder."""

    if not file_storage or not getattr(file_storage, "filename", None):
        raise ValueError("No file provided")

    filename = secure_filename(file_storage.filename)
    if not allowed_file(filename):
        raise ValueError(f"Invalid file: {filename}")

    unique_name = generate_unique_filename(filename)

    folder_map = {
        "question_paper": "question_papers",
        "rubric": "rubrics",
        "marking_guide": "marking_guides",
        "answered_script": "answered_scripts",
        "class_list": "class_lists",
        "combined_scripts": "combined_scripts",
        "student_list": "student_lists",
        "student_scripts": "student_scripts",
    }

    if file_type not in folder_map:
        raise ValueError(f"Unknown file_type: {file_type}")

    dir_path = get_upload_root() / folder_map[file_type] / str(test_id)
    if student_id:
        dir_path /= str(student_id)

    dir_path.mkdir(parents=True, exist_ok=True)

    file_path = dir_path / unique_name
    file_storage.save(str(file_path))

    try:
        rel_path = file_path.relative_to(Path(current_app.static_folder))
    except Exception:
        rel_path = file_path

    logger.info(f"✔ File saved: {rel_path}")
    return str(rel_path).replace("\\", "/")


def get_file_url(relative_path: str) -> str:
    """Convert stored relative path → real filesystem path."""
    if not relative_path:
        raise ValueError("relative_path cannot be empty")
    return str(Path(current_app.static_folder) / relative_path)


# --------------------------------------------------------------
# Class List Helpers
# --------------------------------------------------------------

def save_and_parse_class_list(file_storage, test_id: int) -> List[Dict[str, str]]:
    """Upload & parse CSV → list of student dicts."""
    rel_path = save_uploaded_file(file_storage, "class_list", test_id)
    full_path = Path(current_app.static_folder) / rel_path

    if not full_path.exists():
        raise FileNotFoundError(f"Class list missing: {full_path}")

    students = csv_helpers.read_class_list(full_path)
    logger.info(f"Parsed {len(students)} students from class list.")
    return students


def generate_presence_csv(
    matched: List[Dict[str, str]],
    unmatched: List[Dict[str, str]],
    test_id: int,
) -> str:
    """Create a presence.csv with attendance status."""
    output_dir = get_upload_root() / "exports" / str(test_id)
    output_dir.mkdir(parents=True, exist_ok=True)

    csv_path = output_dir / "presence.csv"

    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["student_id", "name", "email", "status"])

        for s in matched:
            writer.writerow([s.get("student_id", ""), s.get("name", ""), s.get("email", ""), "Present"])

        for s in unmatched:
            writer.writerow([s.get("student_id", ""), s.get("name", ""), s.get("email", ""), "Absent"])

    return str(csv_path.relative_to(get_upload_root())).replace("\\", "/")


# --------------------------------------------------------------
# PDF Splitting by Front Page
# --------------------------------------------------------------

def split_pdf_by_student(
    combined_pdf_path: str,
    test_id: int,
    class_list: Optional[List[Dict[str, str]]] = None
) -> List[Dict[str, str]]:
    """Split merged PDF into per-student PDFs using front-page detection."""

    pdf_path = Path(combined_pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(combined_pdf_path)

    logger.info(f"📄 Splitting merged PDF: {pdf_path}")

    images = pdf_to_images(pdf_path)
    if not images:
        raise RuntimeError("PDF produced no images")

    # detect front pages
    front_indexes = [
        i for i, img in enumerate(images) if is_front_page(img)
    ]
    if not front_indexes:
        raise RuntimeError("❌ No recognizable front pages detected.")

    logger.info(f"Detected {len(front_indexes)} student scripts")

    # Output dir
    output_dir = get_upload_root() / "student_scripts" / str(test_id)
    output_dir.mkdir(parents=True, exist_ok=True)

    student_scripts = []

    from PyPDF2 import PdfReader, PdfWriter
    reader = PdfReader(str(pdf_path))

    for idx, start_page in enumerate(front_indexes):
        end_page = front_indexes[idx + 1] - 1 if idx + 1 < len(front_indexes) else len(images) - 1

        # extract student ID + name only
        sid, name = extract_name_id_from_image(images[start_page])
        safe_name = name.replace(" ", "_")
        out_pdf = output_dir / f"{sid}-{safe_name}.pdf"

        writer = PdfWriter()
        for page in range(start_page, end_page + 1):
            writer.add_page(reader.pages[page])

        with open(out_pdf, "wb") as fh:
            writer.write(fh)

        student_scripts.append({
            "ocr_student_id": sid,
            "ocr_name": name,
            "extracted_pdf_path": str(out_pdf.relative_to(get_upload_root()))
        })

    # optional class-list matching
    if class_list:
        for script in student_scripts:
            sid = script["ocr_student_id"]
            nm = script["ocr_name"]

            match = next((c for c in class_list
                          if c.get("student_id") == sid or c.get("name") == nm), None)

            script["matched"] = bool(match)
            script["matched_name"] = match["name"] if match else ""

    return student_scripts


# --------------------------------------------------------------
# ZIP Helpers
# --------------------------------------------------------------

def zip_student_scripts(student_scripts: List[Dict[str, str]], output_zip: str) -> None:
    """Bundle per-student PDFs into a ZIP archive."""
    output_zip_path = Path(output_zip)

    with zipfile.ZipFile(output_zip_path, "w") as zf:
        for script in student_scripts:
            rel_path = script.get("extracted_pdf_path")
            if not rel_path:
                continue

            pdf_path = get_upload_root() / rel_path
            if pdf_path.exists():
                zf.write(pdf_path, arcname=pdf_path.name)

    logger.info(f"📦 Created ZIP: {output_zip_path}")
