import io
import csv
import zipfile
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any

from smartscripts.extensions import db
from smartscripts.models import AttendanceRecord, OcrOverrideLog, User, Test  # Adjust imports if needed

# -------------------------------
# Bulk Attendance Overrides
# -------------------------------
def process_bulk_attendance_overrides(
    test_id: int, entries: List[Dict[str, Any]], user_id: int
) -> int:
    """
    Process a batch of attendance overrides and log each change.

    Args:
        test_id: ID of the test.
        entries: List of dicts with student info and override data.
        user_id: ID of the user performing the override.

    Returns:
        Number of records processed.
    """
    count = 0

    for entry in entries:
        student_id = str(entry.get("student_id", "")).strip()
        present_str = str(entry.get("present", "yes")).strip().lower()
        present = present_str in ["yes", "1", "true"]

        # Find or create AttendanceRecord
        record = AttendanceRecord.query.filter_by(test_id=test_id, student_id=student_id).first()
        if not record:
            record = AttendanceRecord(test_id=test_id, student_id=student_id)
            db.session.add(record)

        record.present = present  # type: ignore

        # Log override
        log = OcrOverrideLog(
            test_id=test_id,
            user_id=user_id,
            pdf_path=entry.get("pdf_path", "N/A"),
            old_name=entry.get("old_name"),
            old_id=entry.get("old_id"),
            new_name=entry.get("new_name"),
            new_id=entry.get("new_id"),
            timestamp=datetime.utcnow(),
        )
        db.session.add(log)
        count += 1

    db.session.commit()
    return count


# -------------------------------
# CSV Generation
# -------------------------------
def generate_presence_csv(
    present: List[Dict[str, Any]],
    absent: List[Dict[str, Any]],
    test_id: int,
    output_dir: Path
) -> Path:
    """
    Generate a CSV with attendance information.

    Args:
        present: List of present students.
        absent: List of absent students.
        test_id: Test identifier for filename.
        output_dir: Directory to save CSV.

    Returns:
        Path to the generated CSV file.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / f"attendance_test_{test_id}.csv"

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Status", "Name", "ID", "Confidence"])

        for s in present:
            writer.writerow([
                "Present",
                s.get("name", "").strip(),
                s.get("id", "").strip(),
                round(float(s.get("confidence", 0.0)), 2)
            ])

        for s in absent:
            writer.writerow([
                "Absent",
                s.get("name", "").strip(),
                s.get("id", "").strip(),
                round(float(s.get("confidence", 0.0)), 2)
            ])

    return csv_path


# -------------------------------
# Review ZIP Generation
# -------------------------------
def generate_review_zip(
    per_student_files: List[Dict[str, Any]],
    presence_rows: List[Dict[str, Any]],
    zip_path: str
) -> str:
    """
    Create a ZIP containing per-student PDFs and a CSV of attendance.

    Args:
        per_student_files: List of dicts with keys 'pdf_path', 'id', 'name'.
        presence_rows: List of attendance dicts to include as CSV.
        zip_path: Full path for the ZIP output.

    Returns:
        Path to the generated ZIP.
    """
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zipf:
        # Add student PDFs
        for f in per_student_files:
            pdf_path = f.get("pdf_path")
            if not pdf_path:
                continue
            try:
                arcname = f"{f.get('id','unknown')}_{f.get('name','unknown')}.pdf"
                zipf.write(pdf_path, arcname=arcname)
            except Exception as e:
                print(f"[ZIP] Skipped file {pdf_path}: {e}")  # Replace with proper logging if needed

        # Add attendance CSV
        csv_buffer = io.StringIO()
        if presence_rows:
            try:
                writer = csv.DictWriter(csv_buffer, fieldnames=presence_rows[0].keys())
                writer.writeheader()
                for row in presence_rows:
                    writer.writerow(row)
                zipf.writestr("attendance.csv", csv_buffer.getvalue())
            except Exception as e:
                print(f"[ZIP] Error writing attendance.csv: {e}")
                zipf.writestr("attendance.csv", "Error generating attendance rows\n")
        else:
            zipf.writestr("attendance.csv", "No attendance data available\n")

    return zip_path
