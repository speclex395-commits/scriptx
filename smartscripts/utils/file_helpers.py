# File: smartscripts/utils/file_helpers.py

import os
import uuid
import shutil
import zipfile
import logging
from pathlib import Path
from typing import Optional, List, Dict, Union, Tuple
from flask import current_app
from werkzeug.utils import secure_filename
from smartscripts.config import BaseConfig
from smartscripts.utils import csv_helpers
from smartscripts.models import Test
from PIL import Image
import numpy as np

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────
# Constants
# ──────────────────────────────────────────────────────────────
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "txt", "csv", "doc", "docx"}

# ──────────────────────────────────────────────────────────────
# Core File Helpers
# ──────────────────────────────────────────────────────────────
def get_upload_root() -> Path:
    root = Path(current_app.static_folder if current_app else BaseConfig.UPLOAD_FOLDER) / "uploads"
    root.mkdir(parents=True, exist_ok=True)
    return root

def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def generate_unique_filename(filename: str) -> str:
    return f"{uuid.uuid4().hex}_{secure_filename(filename)}"

def save_file(
    file_storage,
    file_type: str,
    test_id: Union[str, int],
    student_id: Optional[Union[str, int]] = None,
    teacher_id: Optional[Union[str, int]] = None,
) -> str:
    if not file_storage or not getattr(file_storage, "filename", None):
        raise ValueError("No file provided")
    
    filename = secure_filename(file_storage.filename)
    if not allowed_file(filename):
        raise ValueError(f"File type not allowed: {filename}")

    unique_filename = generate_unique_filename(filename)

    folder_map = {
        "question_paper": "question_papers",
        "rubric": "rubrics",
        "marking_guide": "marking_guides",
        "answered_script": "answered_scripts",
        "class_list": "class_lists",
        "student_list": "student_lists",
        "combined_scripts": "combined_scripts",
        "submission": "submissions",
        "feedback": "feedback",
        "marked": "marked",
        "manifest": "manifests",
        "audit_log": "audit_logs",
        "resource": "resources",
        "student_script": "student_scripts",
        "tmp": "tmp",
        "export": "exports",
    }

    if file_type not in folder_map:
        raise ValueError(f"Unknown file_type: {file_type}")

    folder_name = folder_map[file_type]
    dir_path = get_upload_root() / str(test_id) / folder_name
    if student_id:
        dir_path = dir_path / str(student_id)
    if teacher_id and folder_name == "tmp":
        dir_path = dir_path / str(teacher_id) / "working_files"
    dir_path.mkdir(parents=True, exist_ok=True)

    file_path = dir_path / unique_filename
    file_storage.save(str(file_path))
    rel_path = file_path.relative_to(get_upload_root())
    logger.info(f"✅ Saved file: {file_path}")
    return str(rel_path).replace("\\", "/")

def get_uploaded_file_path(relative_path: str) -> Path:
    if not relative_path:
        raise ValueError("relative_path cannot be empty")
    return get_upload_root() / relative_path

def save_and_parse_class_list(file_storage, test_id: Union[str, int]) -> List[Dict[str, str]]:
    rel_path = save_file(file_storage, "class_list", test_id)
    full_path = get_uploaded_file_path(rel_path)
    students = csv_helpers.read_class_list(full_path)
    logger.info(f"📋 Parsed {len(students)} students from class list: {full_path}")
    return students

# ──────────────────────────────────────────────────────────────
# PDF / Image Helpers (delegated to ocr_pipeline)
# ──────────────────────────────────────────────────────────────
def pdf_to_images_np(pdf_input: Union[str, Path, bytes], dpi: int = 200) -> List[np.ndarray]:
    """Convert PDF to RGB numpy images via ocr_pipeline (delegated)."""
    from smartscripts.services import ocr_pipeline
    images = ocr_pipeline.pdf_bytes_to_images(pdf_input, dpi=dpi) if isinstance(pdf_input, (bytes, bytearray)) \
        else ocr_pipeline.pdf_to_images(pdf_input, dpi=dpi)
    return [np.array(img.convert("RGB")) for img in images]

def save_pdf_page_as_image(
    pdf_path: Union[str, Path],
    page_number: int,
    output_path: Union[str, Path],
    dpi: int = 200,
    image_format: str = "PNG",
) -> Path:
    from smartscripts.services import ocr_pipeline
    pages = ocr_pipeline.pdf_to_images(pdf_path, dpi=dpi)
    if page_number >= len(pages):
        raise ValueError(f"Page {page_number} not found in {pdf_path}")
    page_image = pages[page_number].convert("RGB")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    page_image.save(output_path, format=image_format.upper())
    return output_path

def split_pdf_by_page_ranges(
    pdf_path: Union[str, Path],
    output_dir: Union[str, Path],
    ranges: List[Tuple[int, int]],
) -> List[Path]:
    from PyPDF2 import PdfReader, PdfWriter
    pdf_path, output_dir = Path(pdf_path), Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    reader = PdfReader(str(pdf_path))
    output_paths = []

    for i, (start, end) in enumerate(ranges, start=1):
        writer = PdfWriter()
        for page_num in range(start - 1, end):
            if page_num < len(reader.pages):
                writer.add_page(reader.pages[page_num])
        split_path = output_dir / f"{pdf_path.stem}_part{i}.pdf"
        with open(split_path, "wb") as f:
            writer.write(f)
        output_paths.append(split_path)

    return output_paths

# ──────────────────────────────────────────────────────────────
# Directory Helpers
# ──────────────────────────────────────────────────────────────
def create_test_directory_structure(test_id: Union[str, int]) -> Dict[str, Path]:
    base = get_upload_root() / str(test_id)
    folders = [
        "answered_scripts", "audit_logs", "class_lists", "combined_scripts",
        "feedback", "manifests", "marked", "marking_guides", "question_papers",
        "resources", "rubrics", "student_lists", "student_scripts", "submissions",
        "tmp", "exports"
    ]
    paths = {}
    for f in folders:
        p = base / f
        p.mkdir(parents=True, exist_ok=True)
        paths[f] = p
    return paths

def get_dir(test_id: Union[str, int], *subdirs: str) -> Path:
    path = get_upload_root() / str(test_id)
    for sub in subdirs:
        path = path / sub
    path.mkdir(parents=True, exist_ok=True)
    return path

def get_exports_dir(test_id: Union[str, int]) -> Path:
    return get_dir(test_id, "exports")

def delete_test_folder(test_id: Union[str, int]) -> None:
    test_path = get_upload_root() / str(test_id)
    if test_path.exists():
        shutil.rmtree(test_path)
        logger.info(f"🗑 Deleted test folder: {test_path}")

def zip_test_directory(test_id: Union[str, int]) -> Path:
    test_dir = get_upload_root() / str(test_id)
    if not test_dir.exists():
        raise FileNotFoundError(f"Test folder not found: {test_dir}")
    zip_path = test_dir.with_suffix(".zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in test_dir.rglob("*"):
            zf.write(f, f.relative_to(test_dir))
    logger.info(f"🗜 Created test ZIP: {zip_path}")
    return zip_path

# ──────────────────────────────────────────────────────────────
# Student Script / Path Helpers
# ──────────────────────────────────────────────────────────────
def get_student_script_pdf_path(test_id: Union[str, int], student_id: Union[str, int]) -> Optional[str]:
    path = get_upload_root() / str(test_id) / "answered_scripts" / f"{student_id}.pdf"
    return str(path) if path.exists() else None

def get_image_path_for_page(test_id: Union[str, int], student_id: Union[str, int], page_num: int) -> Optional[str]:
    path = get_upload_root() / str(test_id) / "extracted" / str(student_id) / f"page_{page_num}.png"
    return str(path) if path.exists() else None

def get_extracted_dir(combined_pdf_path: str) -> Path:
    combined_pdf_path = Path(combined_pdf_path)
    test_id = combined_pdf_path.parent.parent.name
    extracted_dir = BaseConfig.UPLOAD_FOLDER / str(test_id) / "extracted" / combined_pdf_path.stem
    extracted_dir.mkdir(parents=True, exist_ok=True)
    return extracted_dir

def get_submission_dir(test_id: str, student_id: str) -> Path:
    path = BaseConfig.submissions(test_id, student_id)
    path.mkdir(parents=True, exist_ok=True)
    return path

def get_uploaded_tests(teacher_id: int):
    return Test.query.filter_by(teacher_id=teacher_id).all()
