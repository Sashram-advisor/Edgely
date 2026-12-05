"""learner_profiles.weekly_study_hours uses the enrollments rule

learner_profiles stored it as INTEGER 0-168 while enrollments store
NUMERIC(5,2) above 0 and at most 168. Use the enrollments rule for both.

Revision ID: b7d2e5a13c40
Revises: 4e24c9c49854
Create Date: 2026-12-01 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'b7d2e5a13c40'
down_revision: Union[str, Sequence[str], None] = '4e24c9c49854'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 0 is no longer a valid goal; treat it as "not set".
    op.execute("UPDATE learner_profiles SET weekly_study_hours = NULL WHERE weekly_study_hours = 0")
    op.execute("ALTER TABLE learner_profiles ALTER COLUMN weekly_study_hours TYPE NUMERIC(5,2)")
    op.execute(
        "ALTER TABLE learner_profiles ADD CONSTRAINT learner_profiles_weekly_hours_check "
        "CHECK (weekly_study_hours IS NULL OR (weekly_study_hours > 0 AND weekly_study_hours <= 168))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE learner_profiles DROP CONSTRAINT IF EXISTS learner_profiles_weekly_hours_check")
    op.execute(
        "ALTER TABLE learner_profiles ALTER COLUMN weekly_study_hours TYPE INTEGER "
        "USING round(weekly_study_hours)::integer"
    )
