from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy import inspect, text
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./dev.db")

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def ensure_phase1_schema(engine):
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())

    if "exercises" in table_names:
        exercise_columns = {col["name"] for col in inspector.get_columns("exercises")}
        if "topic_id" not in exercise_columns:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE exercises ADD COLUMN topic_id INTEGER"))
        if "is_required" not in exercise_columns:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE exercises ADD COLUMN is_required BOOLEAN NOT NULL DEFAULT false"))

    if "topics" in table_names:
        topic_columns = {col["name"] for col in inspector.get_columns("topics")}
        with engine.begin() as conn:
            if "required_beginner" not in topic_columns:
                conn.execute(text("ALTER TABLE topics ADD COLUMN required_beginner INTEGER DEFAULT 0"))
            if "required_mid" not in topic_columns:
                conn.execute(text("ALTER TABLE topics ADD COLUMN required_mid INTEGER DEFAULT 0"))
            if "required_expert" not in topic_columns:
                conn.execute(text("ALTER TABLE topics ADD COLUMN required_expert INTEGER DEFAULT 0"))


def ensure_phase2_multi_subject_schema(engine):
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())

    with engine.begin() as conn:
        if "subjects" not in table_names:
            conn.execute(
                text(
                    """
                    CREATE TABLE subjects (
                        id INTEGER PRIMARY KEY,
                        code VARCHAR NOT NULL UNIQUE,
                        name VARCHAR NOT NULL UNIQUE,
                        enrollment_password_hash VARCHAR,
                        is_active BOOLEAN NOT NULL DEFAULT true,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            )

        if "subjects" in table_names:
            subject_columns = {col["name"] for col in inspector.get_columns("subjects")}
            if "enrollment_password_hash" not in subject_columns:
                conn.execute(text("ALTER TABLE subjects ADD COLUMN enrollment_password_hash VARCHAR"))

        if "user_subject_enrollments" not in table_names:
            conn.execute(
                text(
                    """
                    CREATE TABLE user_subject_enrollments (
                        user_id INTEGER NOT NULL,
                        subject_id INTEGER NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        PRIMARY KEY (user_id, subject_id),
                        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                        FOREIGN KEY(subject_id) REFERENCES subjects(id) ON DELETE CASCADE
                    )
                    """
                )
            )

        row = conn.execute(text("SELECT id FROM subjects WHERE code = 'LEGACY' LIMIT 1")).fetchone()
        default_subject_id = int(row[0]) if row else None

        if "topics" in table_names:
            topic_columns = {col["name"] for col in inspector.get_columns("topics")}
            if "subject_id" not in topic_columns:
                conn.execute(text("ALTER TABLE topics ADD COLUMN subject_id INTEGER"))

            topics_with_null_subject = int(
                conn.execute(text("SELECT COUNT(*) FROM topics WHERE subject_id IS NULL")).scalar_one()
            )
            if topics_with_null_subject > 0:
                if default_subject_id is None:
                    conn.execute(
                        text(
                            "INSERT INTO subjects (code, name, is_active) VALUES ('LEGACY', 'Legacy Subject', true)"
                        )
                    )
                    default_subject_id = int(
                        conn.execute(text("SELECT id FROM subjects WHERE code = 'LEGACY' LIMIT 1")).scalar_one()
                    )

                conn.execute(
                    text("UPDATE topics SET subject_id = :sid WHERE subject_id IS NULL"),
                    {"sid": default_subject_id},
                )

        non_legacy_subjects = int(
            conn.execute(text("SELECT COUNT(*) FROM subjects WHERE code <> 'LEGACY' AND is_active = true")).scalar_one()
        )

        if default_subject_id is not None and non_legacy_subjects == 0:
            # Pure legacy instance: keep backward-compatible visibility.
            conn.execute(
                text(
                    """
                    INSERT INTO user_subject_enrollments (user_id, subject_id)
                    SELECT u.id, :sid
                    FROM users u
                    WHERE NOT EXISTS (
                        SELECT 1 FROM user_subject_enrollments e
                        WHERE e.user_id = u.id AND e.subject_id = :sid
                    )
                    """
                ),
                {"sid": default_subject_id},
            )

        if default_subject_id is not None and non_legacy_subjects > 0:
            # Once real subjects exist, hide LEGACY from normal selectors.
            conn.execute(text("UPDATE subjects SET is_active = false WHERE code = 'LEGACY'"))


def ensure_phase3_lti_schema(engine):
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())

    with engine.begin() as conn:
        if "user_subject_enrollments" in table_names:
            enroll_columns = {col["name"] for col in inspector.get_columns("user_subject_enrollments")}
            if "role_in_subject" not in enroll_columns:
                conn.execute(text("ALTER TABLE user_subject_enrollments ADD COLUMN role_in_subject VARCHAR DEFAULT 'student'"))
                conn.execute(text("UPDATE user_subject_enrollments SET role_in_subject = 'student' WHERE role_in_subject IS NULL"))

        if "lti_platforms" not in table_names:
            conn.execute(
                text(
                    """
                    CREATE TABLE lti_platforms (
                        id INTEGER PRIMARY KEY,
                        name VARCHAR NOT NULL UNIQUE,
                        consumer_key VARCHAR NOT NULL UNIQUE,
                        consumer_secret VARCHAR NOT NULL,
                        is_active BOOLEAN NOT NULL DEFAULT true,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            )

        if "lti_user_links" not in table_names:
            conn.execute(
                text(
                    """
                    CREATE TABLE lti_user_links (
                        id INTEGER PRIMARY KEY,
                        platform_id INTEGER NOT NULL,
                        lti_user_id VARCHAR NOT NULL,
                        user_id INTEGER NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        last_seen_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY(platform_id) REFERENCES lti_platforms(id) ON DELETE CASCADE,
                        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                        UNIQUE(platform_id, lti_user_id)
                    )
                    """
                )
            )

        if "lti_context_subject_links" not in table_names:
            conn.execute(
                text(
                    """
                    CREATE TABLE lti_context_subject_links (
                        id INTEGER PRIMARY KEY,
                        platform_id INTEGER NOT NULL,
                        context_id VARCHAR NOT NULL,
                        context_title VARCHAR,
                        subject_id INTEGER NOT NULL,
                        is_active BOOLEAN NOT NULL DEFAULT true,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY(platform_id) REFERENCES lti_platforms(id) ON DELETE CASCADE,
                        FOREIGN KEY(subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
                        UNIQUE(platform_id, context_id)
                    )
                    """
                )
            )

        if "lti_launch_events" not in table_names:
            conn.execute(
                text(
                    """
                    CREATE TABLE lti_launch_events (
                        id INTEGER PRIMARY KEY,
                        platform_id INTEGER,
                        lti_user_id VARCHAR,
                        context_id VARCHAR,
                        resource_link_id VARCHAR,
                        roles VARCHAR,
                        user_id INTEGER,
                        subject_id INTEGER,
                        outcome VARCHAR NOT NULL,
                        details JSON,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY(platform_id) REFERENCES lti_platforms(id) ON DELETE SET NULL,
                        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE SET NULL,
                        FOREIGN KEY(subject_id) REFERENCES subjects(id) ON DELETE SET NULL
                    )
                    """
                )
            )


def ensure_phase4_topic_secret_schema(engine):
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())

    with engine.begin() as conn:
        if "topics" in table_names:
            topic_columns = {col["name"] for col in inspector.get_columns("topics")}
            if "secret_code" not in topic_columns:
                conn.execute(text("ALTER TABLE topics ADD COLUMN secret_code VARCHAR"))
            if "secret_message" not in topic_columns:
                conn.execute(text("ALTER TABLE topics ADD COLUMN secret_message VARCHAR"))

        if "user_topic_secret_unlocks" not in table_names:
            conn.execute(
                text(
                    """
                    CREATE TABLE user_topic_secret_unlocks (
                        id INTEGER PRIMARY KEY,
                        user_id INTEGER NOT NULL,
                        topic_id INTEGER NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
                        FOREIGN KEY(topic_id) REFERENCES topics(id) ON DELETE CASCADE,
                        UNIQUE(user_id, topic_id)
                    )
                    """
                )
            )


def ensure_phase5_exercise_submission_type_schema(engine):
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())

    with engine.begin() as conn:
        if "exercises" in table_names:
            exercise_columns = {col["name"] for col in inspector.get_columns("exercises")}
            if "expected_submission_type" not in exercise_columns:
                conn.execute(
                    text(
                        "ALTER TABLE exercises "
                        "ADD COLUMN expected_submission_type VARCHAR NOT NULL DEFAULT 'c_file'"
                    )
                )
            conn.execute(
                text(
                    "UPDATE exercises "
                    "SET expected_submission_type = 'c_file' "
                    "WHERE expected_submission_type IS NULL"
                )
            )

def ensure_phase6_exercise_execution_args_schema(engine):
    inspector = inspect(engine)
    if "exercises" not in set(inspector.get_table_names()):
        return
    exercise_columns = {col["name"] for col in inspector.get_columns("exercises")}
    if "execution_args" not in exercise_columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE exercises ADD COLUMN execution_args JSON"))


def ensure_phase7_run_outputs_schema(engine):
    inspector = inspect(engine)
    if "runs" not in set(inspector.get_table_names()):
        return
    run_columns = {col["name"] for col in inspector.get_columns("runs")}
    if "outputs" not in run_columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE runs ADD COLUMN outputs JSON"))


def ensure_phase8_static_analysis_schema(engine):
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    if not {"exercises", "runs"}.issubset(table_names):
        return
    exercise_columns = {col["name"] for col in inspector.get_columns("exercises")}
    run_columns = {col["name"] for col in inspector.get_columns("runs")}
    with engine.begin() as conn:
        if "static_rules" not in exercise_columns:
            conn.execute(text("ALTER TABLE exercises ADD COLUMN static_rules JSON"))
        if "analysis_report" not in run_columns:
            conn.execute(text("ALTER TABLE runs ADD COLUMN analysis_report JSON"))



def ensure_phase9_test_capabilities_schema(engine):
    """Tiempo límite por ejercicio (mejora de tests, C11)."""
    inspector = inspect(engine)
    if "exercises" not in set(inspector.get_table_names()):
        return
    exercise_columns = {col["name"] for col in inspector.get_columns("exercises")}
    with engine.begin() as conn:
        if "timeout_s" not in exercise_columns:
            conn.execute(text("ALTER TABLE exercises ADD COLUMN timeout_s INTEGER"))



def ensure_phase10_service_api_schema(engine):
    """API de servicio para SOFIA (mejora 2)."""
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if not {"exercises", "jobs"}.issubset(tables):
        return
    exercise_columns = {col["name"] for col in inspector.get_columns("exercises")}
    job_columns = {col["name"] for col in inspector.get_columns("jobs")}
    with engine.begin() as conn:
        if "external_ref" not in exercise_columns:
            conn.execute(text("ALTER TABLE exercises ADD COLUMN external_ref VARCHAR"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_exercises_external_ref ON exercises (external_ref)"))
        if "source" not in job_columns:
            conn.execute(text("ALTER TABLE jobs ADD COLUMN source VARCHAR NOT NULL DEFAULT 'lti'"))
        if "external_submission_id" not in job_columns:
            conn.execute(text("ALTER TABLE jobs ADD COLUMN external_submission_id VARCHAR"))
            conn.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_jobs_external_submission_id ON jobs (external_submission_id)"
            ))



def ensure_phase11_exercise_version_schema(engine):
    """Versión de origen de cada ejercicio (mejora 4)."""
    inspector = inspect(engine)
    if "exercises" not in set(inspector.get_table_names()):
        return
    if "source_version" not in {col["name"] for col in inspector.get_columns("exercises")}:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE exercises ADD COLUMN source_version VARCHAR"))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
