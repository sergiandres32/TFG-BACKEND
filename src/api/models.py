from sqlalchemy import Column, Integer, String, DateTime, Boolean, ForeignKey, Enum, JSON, Float, UniqueConstraint
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from .database import Base
import enum


class RoleEnum(str, enum.Enum):
    student = "student"
    teacher = "teacher"


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(Enum(RoleEnum), default=RoleEnum.student, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Subject(Base):
    __tablename__ = "subjects"
    id = Column(Integer, primary_key=True, index=True)
    code = Column(String, unique=True, nullable=False)
    name = Column(String, unique=True, nullable=False)
    enrollment_password_hash = Column(String, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class UserSubjectEnrollment(Base):
    __tablename__ = "user_subject_enrollments"
    __table_args__ = (UniqueConstraint("user_id", "subject_id", name="uq_user_subject_enrollment"),)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), primary_key=True)
    role_in_subject = Column(Enum(RoleEnum), default=RoleEnum.student, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class LtiPlatform(Base):
    __tablename__ = "lti_platforms"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False)
    consumer_key = Column(String, unique=True, nullable=False)
    consumer_secret = Column(String, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class LtiUserLink(Base):
    __tablename__ = "lti_user_links"
    __table_args__ = (UniqueConstraint("platform_id", "lti_user_id", name="uq_lti_user_platform"),)
    id = Column(Integer, primary_key=True, index=True)
    platform_id = Column(Integer, ForeignKey("lti_platforms.id", ondelete="CASCADE"), nullable=False, index=True)
    lti_user_id = Column(String, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    last_seen_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class LtiContextSubjectLink(Base):
    __tablename__ = "lti_context_subject_links"
    __table_args__ = (UniqueConstraint("platform_id", "context_id", name="uq_lti_context_platform"),)
    id = Column(Integer, primary_key=True, index=True)
    platform_id = Column(Integer, ForeignKey("lti_platforms.id", ondelete="CASCADE"), nullable=False, index=True)
    context_id = Column(String, nullable=False)
    context_title = Column(String, nullable=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class LtiLaunchEvent(Base):
    __tablename__ = "lti_launch_events"
    id = Column(Integer, primary_key=True, index=True)
    platform_id = Column(Integer, ForeignKey("lti_platforms.id", ondelete="SET NULL"), nullable=True, index=True)
    lti_user_id = Column(String, nullable=True)
    context_id = Column(String, nullable=True)
    resource_link_id = Column(String, nullable=True)
    roles = Column(String, nullable=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True, index=True)
    outcome = Column(String, nullable=False)
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ExerciseLevel(str, enum.Enum):
    beginner = "beginner"
    mid = "mid"
    expert = "expert"


class ExerciseSubmissionType(str, enum.Enum):
    c_file = "c_file"
    zip_makefile = "zip_makefile"


class Topic(Base):
    __tablename__ = "topics"
    __table_args__ = (UniqueConstraint("subject_id", "name", name="uq_topic_subject_name"),)
    id = Column(Integer, primary_key=True, index=True)
    subject_id = Column(Integer, ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String, nullable=False)
    description = Column(String, nullable=True)
    weight = Column(Float, nullable=False, default=1.0)
    required_beginner = Column(Integer, nullable=False, default=0)
    required_mid = Column(Integer, nullable=False, default=0)
    required_expert = Column(Integer, nullable=False, default=0)
    secret_code = Column(String, nullable=True)
    secret_message = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class UserTopicSecretUnlock(Base):
    __tablename__ = "user_topic_secret_unlocks"
    __table_args__ = (UniqueConstraint("user_id", "topic_id", name="uq_user_topic_secret_unlock"),)
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Exercise(Base):
    __tablename__ = "exercises"
    id = Column(Integer, primary_key=True, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    title = Column(String, nullable=False)
    description = Column(String, nullable=True)
    level = Column(Enum(ExerciseLevel), default=ExerciseLevel.beginner, nullable=False)
    expected_submission_type = Column(
        Enum(ExerciseSubmissionType),
        default=ExerciseSubmissionType.c_file,
        nullable=False,
    )
    is_required = Column(Boolean, default=False, nullable=False)
    execution_args = Column(JSON, nullable=True)
    static_rules = Column(JSON, nullable=True)
    timeout_s = Column(Integer, nullable=True)  # None = 5 s por defecto
    external_ref = Column(String, nullable=True, index=True)  # id de la KB de la asignatura: T3-E4a...
    source_version = Column(String, nullable=True)  # versión en la fuente (exercises.yaml), mejora 4
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class TestCase(Base):
    __tablename__ = "test_cases"
    id = Column(Integer, primary_key=True, index=True)
    exercise_id = Column(Integer, ForeignKey("exercises.id", ondelete="CASCADE"), nullable=False)
    name = Column(String, nullable=False)
    content = Column(JSON, nullable=False)
    hidden = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"
    id = Column(Integer, primary_key=True, index=True)
    topic_id = Column(Integer, ForeignKey("topics.id", ondelete="CASCADE"), nullable=False)
    level = Column(Enum(ExerciseLevel), default=ExerciseLevel.beginner, nullable=False)
    statement = Column(String, nullable=False)
    options = Column(JSON, nullable=False)
    correct_option_index = Column(Integer, nullable=False)
    is_required = Column(Boolean, default=False, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class UserQuizAnswer(Base):
    __tablename__ = "user_quiz_answers"
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    question_id = Column(Integer, ForeignKey("quiz_questions.id", ondelete="CASCADE"), primary_key=True)
    selected_option_index = Column(Integer, nullable=False)
    is_correct = Column(Boolean, nullable=False)
    answered_at = Column(DateTime(timezone=True), server_default=func.now())


class RunVerdict(str, enum.Enum):
    AC = "AC"
    WA = "WA"
    TLE = "TLE"
    CE = "CE"
    RTE = "RTE"
    OOM = "OOM"


class Run(Base):
    __tablename__ = "runs"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    exercise_id = Column(Integer, ForeignKey("exercises.id", ondelete="CASCADE"), nullable=False)
    verdict = Column(Enum(RunVerdict), nullable=False)
    passed = Column(Boolean, nullable=False)
    details = Column(JSON, nullable=True)
    outputs = Column(JSON, nullable=True)
    analysis_report = Column(JSON, nullable=True)
    duration_ms = Column(Integer, nullable=True)
    memory_kb = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    # Optional traceability fields for submitted code
    code_preview = Column(String, nullable=True)
    code_sha256 = Column(String, nullable=True)


class UserExerciseCompletion(Base):
    __tablename__ = "user_exercise_completions"
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    exercise_id = Column(Integer, ForeignKey("exercises.id", ondelete="CASCADE"), primary_key=True)
    completed_at = Column(DateTime(timezone=True), server_default=func.now())
    attempts_needed = Column(Integer, nullable=False, default=1)
    best_run_id = Column(Integer, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)


class JobStatus(str, enum.Enum):
    pending = "pending"
    evaluating = "evaluating"
    completed = "completed"
    failed = "failed"


class Job(Base):
    __tablename__ = "jobs"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    exercise_id = Column(Integer, ForeignKey("exercises.id", ondelete="CASCADE"), nullable=False)
    code = Column(String, nullable=False)
    status = Column(Enum(JobStatus), default=JobStatus.pending, nullable=False)
    run_id = Column(Integer, ForeignKey("runs.id", ondelete="SET NULL"), nullable=True)
    error_message = Column(String, nullable=True)
    # API de servicio (mejora 2)
    source = Column(String, nullable=False, default="lti", server_default="lti")  # lti | service
    external_submission_id = Column(String, nullable=True, unique=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)


class LtiNonce(Base):
    """Nonces LTI ya usados: un launch firmado no se puede reutilizar (S6)."""
    __tablename__ = "lti_nonces"
    __table_args__ = (UniqueConstraint("platform_id", "nonce", name="uq_lti_nonce"),)
    id = Column(Integer, primary_key=True)
    platform_id = Column(Integer, ForeignKey("lti_platforms.id", ondelete="CASCADE"), nullable=False)
    nonce = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class LtiLoginCode(Base):
    """Código de un solo uso (60 s) que sustituye al JWT en la URL de redirección (S5)."""
    __tablename__ = "lti_login_codes"
    id = Column(Integer, primary_key=True)
    code_hash = Column(String, unique=True, nullable=False)  # sha256 del código, nunca el código
    access_token = Column(String, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
