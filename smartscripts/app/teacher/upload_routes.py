# File: smartscripts/app/teacher/upload_routes.py
import uuid
from pathlib import Path
from typing import Optional

from flask import Blueprint, render_template, request, flash, current_app, redirect, url_for
from flask_login import login_required, current_user

from smartscripts.extensions import db
from smartscripts.models import Test
from smartscripts.app.forms import TestForm
from smartscripts.utils.file_helpers import (
    save_file,
    allowed_file,
    get_uploaded_file_path,
    get_uploaded_tests,
)
from smartscripts.utils import csv_helpers
from smartscripts.services.bulk_upload_service import (
    preprocess_student_submissions,
    store_attendance_records,
)

upload_bp = Blueprint("upload_bp", __name__)

UPLOAD_MAP = {
    "question_paper": ("question_paper_path", None),
    "rubric": ("rubric_path", None),
    "marking_guide": ("marking_guide_path", None),
    "answered_script": ("answered_script_path", None),
    "class_list": ("class_list_path", None),
    "combined_scripts": ("combined_scripts_path", None),
}


@upload_bp.route("/create_test", methods=["POST"])
@login_required
def create_test():
    """Create a new test with uploaded files and optional preprocessing."""
    form = TestForm()

    # ---------------------- Form Validation ----------------------
    if not form.validate_on_submit():
        current_app.logger.warning(f"Form validation failed: {form.errors}")
        flash(f"Form errors: {form.errors}", "danger")
        uploaded_tests = get_uploaded_tests(current_user.id)
        return render_template("teacher/dashboard.html", form=form, uploaded_tests=uploaded_tests)

    try:
        # ---------------------- Create Test Record ----------------------
        new_test = Test(
            title=form.test_title.data,
            subject=form.subject.data,
            grade_level=form.grade_level.data,
            exam_date=form.exam_date.data,
            description=form.description.data,
            teacher_id=current_user.id,
        )
        db.session.add(new_test)

        try:
            db.session.commit()
            current_app.logger.info(f"✅ Test record created successfully: {new_test}")
            flash("Test record created successfully.", "success")
        except Exception as commit_err:
            db.session.rollback()
            current_app.logger.exception("❌ Failed to commit new test")
            flash(f"Error saving test: {commit_err}", "danger")
            uploaded_tests = get_uploaded_tests(current_user.id)
            return render_template("teacher/dashboard.html", form=form, uploaded_tests=uploaded_tests)

        # ---------------------- Save Uploaded Files ----------------------
        saved_paths = {}
        for field, (model_field, _) in UPLOAD_MAP.items():
            file = getattr(form, field).data
            if file and allowed_file(file.filename):
                try:
                    rel_path = save_file(file, field, new_test.id)
                    setattr(new_test, model_field, rel_path)
                    saved_paths[field] = rel_path
                    current_app.logger.info(f"Saved file for {field}: {rel_path}")
                except Exception as file_err:
                    current_app.logger.exception(f"❌ Failed to save file for {field}")
                    flash(f"Could not save {field}: {file_err}", "warning")

        try:
            db.session.commit()  # commit updated file paths
            current_app.logger.info(f"✅ All uploaded files committed for test {new_test.id}")
        except Exception as file_commit_err:
            db.session.rollback()
            current_app.logger.exception("❌ Failed to commit file paths")
            flash(f"Error saving file paths: {file_commit_err}", "danger")

        # ---------------------- Optional Preprocessing ----------------------
        student_pdf_paths = {}
        if "combined_scripts" in saved_paths and "class_list" in saved_paths:
            try:
                combined_path = get_uploaded_file_path(saved_paths["combined_scripts"])
                class_list_path = get_uploaded_file_path(saved_paths["class_list"])
                students = csv_helpers.read_class_list(class_list_path)

                # ⚡ Pass full PDF path to preprocessing
                result = preprocess_student_submissions(
                    combined_pdf_path=combined_path,
                    test_id=new_test.id,
                    class_list=students,
                )
                matched_ids = {s["student_id"] for s in result["attendance"]["present"]}
                store_attendance_records(new_test.id, students, matched_ids)

                # Store returned student PDF paths to display in dashboard
                student_pdf_paths = result.get("student_pdfs", {})

                flash("AI preprocessing complete: scripts split & attendance recorded.", "success")
                current_app.logger.info(f"✅ Preprocessing complete for test {new_test.id}")

            except Exception as preprocess_err:
                current_app.logger.exception("❌ Preprocessing failed")
                flash(f"Preprocessing failed: {preprocess_err}", "warning")

        flash("✅ Test creation and file upload completed.", "success")

    except Exception as e:
        db.session.rollback()
        current_app.logger.exception("❌ Unexpected error creating test")
        flash(f"Unexpected error creating test: {e}", "danger")

    # ---------------------- Pass student PDFs to dashboard ----------------------
    uploaded_tests = get_uploaded_tests(current_user.id)
    return render_template(
        "teacher/dashboard.html",
        form=form,
        uploaded_tests=uploaded_tests,
        student_pdf_paths=student_pdf_paths
    )

# -----------------------
# Upload Extra Files for Existing Test
# -----------------------
@upload_bp.route("/upload/<int:test_id>", methods=["GET", "POST"])
@login_required
def upload_file(test_id: int):
    """
    Add or replace files for an existing test.

    Allows teachers to upload new files (question paper, rubric, marking guide, 
    answered scripts, class list, combined scripts) for a test that already exists.
    """
    test = Test.query.get_or_404(test_id)
    form = TestForm()  # Reuse the same form for validation

    if request.method == "POST" and form.validate_on_submit():
        try:
            updated_files = {}
            for field, (model_field, _) in UPLOAD_MAP.items():
                file = getattr(form, field).data
                if not file or not allowed_file(file.filename):
                    continue

                # Save the file and update the Test model
                rel_path = save_file(file, field, test.id)
                setattr(test, model_field, rel_path)
                updated_files[field] = rel_path
                current_app.logger.info(f"Updated {field} for test {test.id}: {rel_path}")

            db.session.commit()
            flash("Files updated successfully!", "success")

            # Optional: Redirect to dashboard or test detail page
            return redirect(url_for("dashboard_bp.dashboard"))

        except Exception as e:
            db.session.rollback()
            current_app.logger.exception("❌ File upload failed")
            flash(f"Error uploading files: {e}", "danger")
            return redirect(url_for("upload_bp.upload_file", test_id=test_id))

    # GET request: show the upload form
    return render_template("teacher/upload_test_materials.html", form=form, test=test)
