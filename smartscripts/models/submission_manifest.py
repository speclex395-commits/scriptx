from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime
from smartscripts.extensions import db

class SubmissionManifest(db.Model):
    """
    Tracks each OCR/test submission batch and its generated review ZIP.
    Used by both the OCR pipeline and matching tasks to link results back
    to a specific test.
    """
    __tablename__ = 'submission_manifest'

    # Primary key
    id = Column(Integer, primary_key=True)

    # Link to the test this manifest belongs to (unique per test)
    test_id = Column(Integer, nullable=False, unique=True, index=True)

    # Optional human-readable name or label for the manifest
    name = Column(String(255), nullable=True)

    # Path to the generated review ZIP (absolute or relative to /static/uploads)
    review_zip_path = Column(String(1024), nullable=True)

    # Timestamps for audit / tracking
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return (
            f"<SubmissionManifest test_id={self.test_id}, "
            f"name={self.name}, review_zip_path={self.review_zip_path}>"
        )
