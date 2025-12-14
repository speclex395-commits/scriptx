import os
import pytest
from fastapi.testclient import TestClient

# -----------------------------
# App entry point
# -----------------------------
from smartscripts.app import create_app

app = create_app("default")
client = TestClient(app)

# -----------------------------
# OCR / Preprocessing services
# -----------------------------
from smartscripts.services.ocr_pipeline import (
    extract_text_from_image,
    extract_name_id_from_pdf,
    extract_text_from_pdf,
)
from smartscripts.services.ocr_helpers import (
    extract_name_id_from_image,
    ocr_extract_student_info,
    fuzzy_match_student,
)
from smartscripts.services.ocr_preprocessing import (
    split_pdf_for_student,
    run_full_preprocessing,
)
from smartscripts.services.ocr_utils import generate_review_zip
from smartscripts.utils.attendance_helpers import generate_presence_csv


# -----------------------------
# Upload directories
# -----------------------------
UPLOAD_DIRS = ["uploads/guides", "uploads/rubrics", "uploads/answers"]


# -----------------------------
# Fixtures
# -----------------------------
@pytest.fixture
def sample_class_list(tmp_path):
    """Create a temporary class list for matching tests."""
    content = "1023,Amos Kiiza\n1024,Jane Doe\n1025,John Smith\n"
    path = tmp_path / "class_list.csv"
    path.write_text(content)
    return [
        {"id": "1023", "name": "Amos Kiiza"},
        {"id": "1024", "name": "Jane Doe"},
        {"id": "1025", "name": "John Smith"},
    ]


@pytest.fixture
def bulk_test_images():
    """Return list of test images, skipping if not found."""
    image_paths = [
        "uploads/answers/sample_q1.jpg",
        "uploads/answers/sample_q2.jpg",
    ]
    for path in image_paths:
        if not os.path.exists(path):
            pytest.skip(f"Missing required test image: {path}")
    return image_paths


# -----------------------------
# OCR / Preprocessing Tests
# -----------------------------
def test_extract_name_id(bulk_test_images):
    """Ensure name and ID can be extracted from image."""
    for image_path in bulk_test_images:
        name, student_id = extract_name_id_from_image(image_path)
        result = {"name": name, "id": student_id}
        assert isinstance(result, dict)
        assert "name" in result and "id" in result
        assert isinstance(result["name"], str)
        assert isinstance(result["id"], str)


def test_fuzzy_match(sample_class_list):
    """Ensure fuzzy matching finds correct student."""
    extracted = {"name": "Jane Do", "id": "1024"}
    student_id = extracted.get("id") or ""
    name = extracted.get("name") or ""
    match = fuzzy_match_student(name, student_id, sample_class_list)
    assert match is not None
    assert match.get("id") == "1024"
    assert match.get("name") == "Jane Doe"
