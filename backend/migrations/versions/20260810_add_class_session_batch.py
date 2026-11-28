"""Add class session batch

Revision ID: 20260810batch
Revises: 20260508audit
Create Date: 2026-08-10

"""
from alembic import op
import sqlalchemy as sa


revision = '20260810batch'
down_revision = '20260508audit'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('class_sessions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('batch', sa.String(length=10), nullable=True))


def downgrade():
    with op.batch_alter_table('class_sessions', schema=None) as batch_op:
        batch_op.drop_column('batch')
