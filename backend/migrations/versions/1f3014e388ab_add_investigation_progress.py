"""add investigation progress

Revision ID: 1f3014e388ab
Revises: 4e368611a940
Create Date: 2026-12-24 12:52:15.409146

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '1f3014e388ab'
down_revision = '4e368611a940'
branch_labels = None
depends_on = None


# Alembic does not detect changes to check constraints, so those lines are written by hand.
NAME = op.f('ck_investigations_status')
FINISHED = "'completed', 'insufficient_evidence', 'failed'"


def upgrade():
    with op.batch_alter_table('investigations', schema=None) as batch_op:
        batch_op.add_column(sa.Column('step', sa.String(length=30), nullable=True))
        batch_op.alter_column('duration_ms', existing_type=sa.INTEGER(), nullable=True)
    op.drop_constraint(NAME, 'investigations', type_='check')
    op.create_check_constraint(
        NAME, 'investigations', f"status IN ('queued', 'running', {FINISHED})"
    )


def downgrade():
    # The old schema has no unfinished states, so those runs become failures.
    op.execute("UPDATE investigations SET status = 'failed', error_code = 'INTERRUPTED' "
               "WHERE status IN ('queued', 'running')")
    op.execute("UPDATE investigations SET duration_ms = 0 WHERE duration_ms IS NULL")
    op.drop_constraint(NAME, 'investigations', type_='check')
    op.create_check_constraint(NAME, 'investigations', f"status IN ({FINISHED})")
    with op.batch_alter_table('investigations', schema=None) as batch_op:
        batch_op.alter_column('duration_ms', existing_type=sa.INTEGER(), nullable=False)
        batch_op.drop_column('step')
