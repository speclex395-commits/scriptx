import os
import magic
from flask import abort, current_app
from flask_login import current_user
from werkzeug.utils import secure_filename
from typing import Optional

# Base upload directory
BASE_UPLOAD_FOLDER = "static/uploads"

# ================================
# Access Control Utilities
# ================================

def check_role_access(required_role: str):
    if not current_user.is_authenticated or getattr(current_user, "role", None) != required_role:
        abort(403)

def check_teacher_access():
    check_role_access("teacher")

def check_student_access():
    check_role_access("student")

# ================================
# File Type Utilities
# ================================

def is_pdf(file) -> bool:
    file.seek(0)
    mime = magic.from_buffer(file.read(2048), mime=True)
    file.seek(0)
    return mime == "application/pdf"

def allowed_file(filename: str) -> bool:
    allowed_exts = current_app.config.get(
        "ALLOWED_EXTENSIONS", {"jpg", "jpeg", "png", "pdf"}
    )
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed_exts

# ================================
# File Handling Utilities
# ================================

def safe_remove(filepath: str):
    try:
        if filepath and os.path.exists(filepath):
            os.remove(filepath)
    except Exception as e:
        current_app.logger.warning(f"Failed to delete file {filepath}: {e}")

def unique_filename(base_dir: str, filename: str) -> str:
    name, ext = os.path.splitext(filename)
    counter = 1
    candidate = filename
    while os.path.exists(os.path.join(base_dir, candidate)):
        candidate = f"{name}_{counter}{ext}"
        counter += 1
    return candidate

def save_file(
    file,
    subfolder: str,
    test_id: Optional[int] = None,
    student_id: Optional[int] = None,
) -> str:
    folder_path = resolve_upload_folder(subfolder, test_id, student_id)
    os.makedirs(folder_path, exist_ok=True)

    filename = secure_filename(file.filename)
    filename = unique_filename(folder_path, filename)

    full_path = os.path.join(folder_path, filename)
    file.save(full_path)

    return os.path.relpath(full_path, BASE_UPLOAD_FOLDER)

def resolve_upload_folder(subfolder: str, test_id: Optional[int], student_id: Optional[int]) -> str:
    subfolder_routes = {
        "guides": os.path.join(BASE_UPLOAD_FOLDER, "guides"),
        "rubrics": os.path.join(BASE_UPLOAD_FOLDER, "rubrics"),
        "scripts": lambda: os.path.join(BASE_UPLOAD_FOLDER, "scripts", f"test_id_{test_id}"),
        "submissions": lambda: os.path.join(BASE_UPLOAD_FOLDER, "submissions", f"test_id_{test_id}", f"student_id_{student_id}"),
        "ocr_images": lambda: os.path.join(BASE_UPLOAD_FOLDER, "submissions", f"test_id_{test_id}", f"student_id_{student_id}"),
        "marked": lambda: os.path.join(BASE_UPLOAD_FOLDER, "marked", f"test_id_{test_id}", f"student_id_{student_id}"),
        "audit_logs": lambda: os.path.join(BASE_UPLOAD_FOLDER, "audit_logs", f"test_id_{test_id}", f"student_id_{student_id}"),
        "exports": lambda: os.path.join(BASE_UPLOAD_FOLDER, "final_exports", f"test_id_{test_id}"),
    }

    if subfolder in ("guides", "rubrics"):
        return subfolder_routes[subfolder]
    elif subfolder in subfolder_routes and callable(subfolder_routes[subfolder]):
        try:
            return subfolder_routes[subfolder]()
        except TypeError:
            raise ValueError(f"Missing test_id/student_id for subfolder={subfolder}")
    else:
        raise ValueError(f"Invalid upload path: subfolder={subfolder}")

def create_test_folders(test_id: int, student_ids: Optional[list[int]] = None):
    base_paths = [
        os.path.join(BASE_UPLOAD_FOLDER, "scripts", f"test_id_{test_id}"),
        os.path.join(BASE_UPLOAD_FOLDER, "guides"),
        os.path.join(BASE_UPLOAD_FOLDER, "rubrics"),
        os.path.join(BASE_UPLOAD_FOLDER, "final_exports", f"test_id_{test_id}"),
    ]
    if student_ids:
        for sid in student_ids:
            base_paths.extend([
                os.path.join(BASE_UPLOAD_FOLDER, "submissions", f"test_id_{test_id}", f"student_id_{sid}"),
                os.path.join(BASE_UPLOAD_FOLDER, "marked", f"test_id_{test_id}", f"student_id_{sid}"),
                os.path.join(BASE_UPLOAD_FOLDER, "audit_logs", f"test_id_{test_id}", f"student_id_{sid}"),
            ])
    for path in base_paths:
        os.makedirs(path, exist_ok=True)

# ================================
# Subject-specific OCR Corrections
# ================================

def subject_correct(text: str, subject: str) -> str:
    """
    Dynamically calls the subject-specific correction function from subject_hooks.
    Falls back to returning original text if not available.
    """
    try:
        module = __import__(f"app.subject_hooks.{subject.lower()}", fromlist=[f"{subject.lower()}_correct"])
        correct_func = getattr(module, f"{subject.lower()}_correct")
        return correct_func(text)
    except (ModuleNotFoundError, AttributeError):
        return text  # fallback: no correction