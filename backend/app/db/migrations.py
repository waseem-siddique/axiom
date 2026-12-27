"""Additive schema changes for a database created by an earlier delivery.

``Base.metadata.create_all`` creates missing tables but never missing columns, so a
database from Phase 6 needs these statements before the new models can be read.
Every statement here is idempotent: running it again changes nothing, and none of
them touch a row.
"""
import logging

from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger("axiom.db")

STATEMENTS: tuple[str, ...] = (
    # Phase 2: baseline is additive; old assessment rows keep their values.
    "ALTER TYPE assessment_type ADD VALUE IF NOT EXISTS 'BASELINE'",
    "ALTER TABLE periodic_tests ADD COLUMN IF NOT EXISTS topic_id uuid REFERENCES syllabus_topics(id) ON DELETE SET NULL",
    "ALTER TABLE periodic_tests ADD COLUMN IF NOT EXISTS unit_ref varchar(80)",
    "ALTER TABLE periodic_tests ADD COLUMN IF NOT EXISTS kind periodic_test_kind NOT NULL DEFAULT 'UNIT'",
    "CREATE INDEX IF NOT EXISTS ix_periodic_tests_topic_id ON periodic_tests (topic_id)",
    # Phase 3: classroom-owned intervention versions, weeks, and follow-up snapshots.
    "ALTER TABLE intervention_plans ADD COLUMN IF NOT EXISTS classroom_id uuid REFERENCES classrooms(id) ON DELETE CASCADE",
    "ALTER TABLE intervention_plans ADD COLUMN IF NOT EXISTS classification_id uuid REFERENCES student_classifications(id) ON DELETE SET NULL",
    "CREATE INDEX IF NOT EXISTS ix_intervention_plans_classroom_id ON intervention_plans (classroom_id)",
    "ALTER TABLE plan_priorities ADD COLUMN IF NOT EXISTS focus_kind varchar(12) NOT NULL DEFAULT 'SUBJECT'",
    "ALTER TABLE plan_priorities ADD COLUMN IF NOT EXISTS unit_ref varchar(80)",
    "ALTER TABLE study_plan_items ADD COLUMN IF NOT EXISTS unit_ref varchar(80)",
    "ALTER TABLE study_tasks ADD COLUMN IF NOT EXISTS unit_ref varchar(80)",
    # Phase 7: "still using the shared first password" flag on every account.
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS must_change_password boolean NOT NULL DEFAULT false",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_path varchar(500)",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_content_type varchar(80)",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_size integer",
    "ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS academic_year varchar(12)",
    "ALTER TABLE periodic_tests ADD COLUMN IF NOT EXISTS classroom_id uuid REFERENCES classrooms(id) ON DELETE CASCADE",
    "CREATE INDEX IF NOT EXISTS ix_periodic_tests_classroom_id ON periodic_tests (classroom_id)",
    # Phase 8: link scoped findings/notices to their student, as opposed to
    # inferring identity by searching their free text.
    "ALTER TABLE data_quality_issues ADD COLUMN IF NOT EXISTS student_id uuid REFERENCES student_profiles(user_id) ON DELETE CASCADE",
    "CREATE INDEX IF NOT EXISTS ix_data_quality_issues_student_id ON data_quality_issues (student_id)",
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS student_id uuid REFERENCES student_profiles(user_id) ON DELETE CASCADE",
    "CREATE INDEX IF NOT EXISTS ix_notifications_student_id ON notifications (student_id)",
    # Phase 9: quiz notices navigate straight to the classroom quiz they describe.
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS classroom_id uuid REFERENCES classrooms(id) ON DELETE SET NULL",
    "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS test_id uuid REFERENCES periodic_tests(id) ON DELETE SET NULL",
    "CREATE INDEX IF NOT EXISTS ix_notifications_classroom_id ON notifications (classroom_id)",
    "CREATE INDEX IF NOT EXISTS ix_notifications_test_id ON notifications (test_id)",
    # Phase 5: indexes for filtered RAG chunk retrieval.
    "CREATE INDEX IF NOT EXISTS ix_document_chunks_subject_term ON document_chunks (subject_id, term)",
    # Phase 6: Admin role and persistent user preferences.
    "ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'ADMIN'",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS preferences jsonb NOT NULL DEFAULT '{}'::jsonb",
    # Classwork micro-lesson + mastery check cache per study task.
    "ALTER TABLE study_tasks ADD COLUMN IF NOT EXISTS classwork_payload jsonb NOT NULL DEFAULT '{}'::jsonb",
    # Unit/topic mapping metadata on uploaded classroom materials.
    "ALTER TABLE resources ADD COLUMN IF NOT EXISTS material_meta jsonb NOT NULL DEFAULT '{}'::jsonb",
)


def ensure_schema(db: Session) -> None:
    """Bring an older database up to the current model. Safe on a fresh one."""
    for statement in STATEMENTS:
        db.execute(text(statement))
    db.commit()
    logger.debug("Schema checked: %d additive statements", len(STATEMENTS))
