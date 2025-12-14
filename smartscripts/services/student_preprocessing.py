# File: smartscripts/services/student_preprocessing.py
from pathlib import Path
from typing import List, Dict, Any
from PyPDF2 import PdfReader, PdfWriter
from smartscripts.utils.file_helpers import get_extracted_dir
import logging
import pytesseract
from pdf2image import convert_from_path
import re

logger = logging.getLogger(__name__)

def sanitize_filename(name: str) -> str:
    """Replace illegal Windows filename characters with underscore."""
    return re.sub(r'[<>:"/\\|?*]', '_', name)

def extract_student_id_from_page(page_image) -> str:
    """Use OCR to extract student ID from a PDF page image."""
    text = pytesseract.image_to_string(page_image)
    for line in text.splitlines():
        if "ID" in line.upper():
            parts = line.split(":")
            if len(parts) == 2:
                return parts[1].strip()
    return "unknown"

def preprocess_student_submissions(
    combined_pdf_path: str,
    test_id: int,
    class_list: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    Split combined student scripts into individual PDFs, sanitize filenames,
    and calculate attendance based on student IDs.

    Args:
        combined_pdf_path (str): Full path to the combined PDF.
        test_id (int): Test ID for DB linking.
        class_list (List[Dict]): List of students with 'student_id' and 'name'.

    Returns:
        Dict[str, Any]: Attendance info and paths to student PDFs.
    """
    combined_pdf_path = Path(combined_pdf_path)
    if not combined_pdf_path.exists():
        raise FileNotFoundError(f"Combined PDF not found: {combined_pdf_path}")

    # Extraction folder per test / PDF
    extracted_dir = Path(get_extracted_dir(str(combined_pdf_path)))
    extracted_dir.mkdir(parents=True, exist_ok=True)
    logger.info(f"Extraction folder: {extracted_dir}")

    reader = PdfReader(str(combined_pdf_path))
    page_images = convert_from_path(str(combined_pdf_path))

    student_pdfs: Dict[str, Path] = {}
    unmatched_pages: List[int] = []

    for page_idx, page_image in enumerate(page_images):
        student_id_raw = extract_student_id_from_page(page_image)
        if student_id_raw == "unknown":
            unmatched_pages.append(page_idx)
            continue

        # Sanitize student ID for Windows filenames
        student_id = sanitize_filename(student_id_raw)
        # Optionally, include student name if available
        student_name_raw = next((s["name"] for s in class_list if s["student_id"] == student_id_raw), "unknown")
        student_name = sanitize_filename(student_name_raw)

        student_pdf_path = extracted_dir / f"{student_id}_{student_name}.pdf"
        writer = PdfWriter()
        writer.add_page(reader.pages[page_idx])

        # Append if file already exists (multi-page scripts)
        mode = "ab" if student_pdf_path.exists() else "wb"
        with open(student_pdf_path, mode) as f:
            writer.write(f)

        student_pdfs[student_id] = student_pdf_path

    present_students = [s for s in class_list if sanitize_filename(s["student_id"]) in student_pdfs]
    absent_students = [s for s in class_list if sanitize_filename(s["student_id"]) not in student_pdfs]

    logger.info(f"Processed {len(present_students)} present, {len(absent_students)} absent students")
    if unmatched_pages:
        logger.warning(f"Pages with unknown student IDs: {unmatched_pages}")

    return {
        "attendance": {"present": present_students, "absent": absent_students},
        "student_pdfs": student_pdfs
    }
