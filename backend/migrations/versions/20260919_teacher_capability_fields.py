"""Add teacher capability and preference fields

Revision ID: 20260919teachercap
Revises: 20260810batch
Create Date: 2026-09-19

"""
from alembic import op
import sqlalchemy as sa


revision = '20260919teachercap'
down_revision = '20260810batch'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('teachers', schema=None) as batch_op:
        batch_op.add_column(sa.Column('designation', sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column('status', sa.String(length=20), nullable=False, server_default='ACTIVE'))
        batch_op.add_column(sa.Column('can_teach_theory', sa.Boolean(), nullable=False, server_default=sa.true()))
        batch_op.add_column(sa.Column('can_teach_lab', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column('allowed_semester_numbers', sa.String(length=100), nullable=True))

    op.create_table(
        'teacher_preferred_subject',
        sa.Column('teacher_id', sa.String(length=36), nullable=False),
        sa.Column('subject_id', sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(['subject_id'], ['subjects.id']),
        sa.ForeignKeyConstraint(['teacher_id'], ['teachers.id']),
        sa.PrimaryKeyConstraint('teacher_id', 'subject_id'),
    )


def downgrade():
    op.drop_table('teacher_preferred_subject')
    with op.batch_alter_table('teachers', schema=None) as batch_op:
        batch_op.drop_column('allowed_semester_numbers')
        batch_op.drop_column('can_teach_lab')
        batch_op.drop_column('can_teach_theory')
        batch_op.drop_column('status')
        batch_op.drop_column('designation')
