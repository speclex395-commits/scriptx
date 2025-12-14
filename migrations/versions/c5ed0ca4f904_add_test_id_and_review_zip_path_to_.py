"""Add test_id and review_zip_path to SubmissionManifest

Revision ID: c5ed0ca4f904
Revises: 8f7191ad32f6
Create Date: 2025-11-06 18:05:21.349384
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'c5ed0ca4f904'
down_revision = '8f7191ad32f6'
branch_labels = None
depends_on = None


def upgrade():
    # Add new columns and index to submission_manifest
    with op.batch_alter_table('submission_manifest', schema=None) as batch_op:
        batch_op.add_column(sa.Column('test_id', sa.Integer(), nullable=False))
        batch_op.add_column(sa.Column('review_zip_path', sa.String(length=1024), nullable=True))
        batch_op.add_column(sa.Column('updated_at', sa.DateTime(), nullable=True))
        batch_op.create_index(
            batch_op.f('ix_submission_manifest_test_id'),
            ['test_id'],
            unique=True
        )


def downgrade():
    # Remove added columns and index
    with op.batch_alter_table('submission_manifest', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_submission_manifest_test_id'))
        batch_op.drop_column('updated_at')
        batch_op.drop_column('review_zip_path')
        batch_op.drop_column('test_id')
