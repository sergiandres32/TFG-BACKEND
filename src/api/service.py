"""API de servicio para SOFIA (mejora 2).

Puerta nueva bajo /service/v1 para que SOFIA envíe la entrega a Jutge sin que el alumno
pase por Jutge. El motor de corrección y la API actual no cambian.

Configuración (variables de entorno):
- JUTGE_SERVICE_API_KEYS          claves aceptadas en la cabecera X-Api-Key, separadas por comas

Jutge no recibe ningún dato del alumno: la identidad se queda en SOFIA. Todas las entregas
de la API pertenecen a un usuario técnico de Jutge (SERVICE_USERNAME).
"""
from __future__ import annotations

import base64
import hmac
import json
import os
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import models
from .database import get_db
from .service_payload import build_job_payload
from .submission_code import SUBMISSION_V2_PREFIX, SubmissionError, build_job_code

router = APIRouter(prefix="/service/v1", tags=["service"])

SERVICE_USERNAME = "sofia-service"


def _env_list(name: str) -> list[str]:
    return [item.strip() for item in os.getenv(name, "").split(",") if item.strip()]


def require_service_key(x_api_key: Optional[str] = Header(default=None, alias="X-Api-Key")) -> None:
    keys = _env_list("JUTGE_SERVICE_API_KEYS")
    if not keys:
        raise HTTPException(status_code=503, detail="Service API disabled (JUTGE_SERVICE_API_KEYS not set)")
    if not x_api_key or not any(hmac.compare_digest(x_api_key, key) for key in keys):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Api-Key")


def _get_subject(db: Session, subject_code: str) -> models.Subject:
    subject = (
        db.query(models.Subject)
        .filter(models.Subject.code == subject_code, models.Subject.is_active == True)  # noqa: E712
        .first()
    )
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")
    return subject


def _get_exercise_by_ref(db: Session, subject_id: int, exercise_ref: str) -> models.Exercise:
    exercise = (
        db.query(models.Exercise)
        .join(models.Topic, models.Exercise.topic_id == models.Topic.id)
        .filter(models.Topic.subject_id == subject_id, models.Exercise.external_ref == exercise_ref)
        .first()
    )
    if not exercise:
        raise HTTPException(status_code=404, detail=f"Exercise not found: {exercise_ref}")
    return exercise


def _service_user(db: Session) -> models.User:
    """Usuario técnico al que pertenecen los jobs de la API. No puede iniciar sesión."""
    user = db.query(models.User).filter(models.User.username == SERVICE_USERNAME).first()
    if user:
        return user
    user = models.User(username=SERVICE_USERNAME, email=f"{SERVICE_USERNAME}@service.invalid",
                       password_hash="!", role=models.RoleEnum.student)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # otra petición lo ha creado a la vez
        db.rollback()
        return db.query(models.User).filter(models.User.username == SERVICE_USERNAME).one()
    db.refresh(user)
    return user


def _existing_submission_payload(db: Session, job: models.Job, subject_code: str,
                                 exercise_ref: str, filename: str, content: bytes):
    exercise = (
        db.query(models.Exercise)
        .join(models.Topic, models.Exercise.topic_id == models.Topic.id)
        .join(models.Subject, models.Topic.subject_id == models.Subject.id)
        .filter(models.Exercise.id == job.exercise_id, models.Exercise.external_ref == exercise_ref,
                models.Subject.code == subject_code)
        .first()
    )
    filename = (filename or "submission.c").strip()
    matches = False
    if job.source == "service" and exercise:
        if job.code.startswith(SUBMISSION_V2_PREFIX):
            try:
                payload = json.loads(job.code[len(SUBMISSION_V2_PREFIX):])
                matches = (filename.lower().endswith(".zip") and payload.get("format") == "zip_makefile"
                           and payload.get("filename") == filename
                           and payload.get("zip_b64") == base64.b64encode(content).decode("ascii"))
            except (TypeError, ValueError):
                matches = False
        else:
            matches = filename.lower().endswith(".c") and job.code.encode("utf-8") == content
    if not matches:
        raise HTTPException(status_code=409, detail="external_submission_id already belongs to a different submission")
    return build_job_payload(db, job)


@router.post("/submissions", status_code=202, dependencies=[Depends(require_service_key)],
             summary="Enviar una entrega desde SOFIA")
async def service_submit(
    exercise_ref: str = Form(...),
    subject_code: str = Form(...),
    external_submission_id: str = Form(...),
    code_file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    content = await code_file.read()
    existing = db.query(models.Job).filter(models.Job.external_submission_id == external_submission_id).first()
    if existing:
        return _existing_submission_payload(db, existing, subject_code, exercise_ref, code_file.filename, content)

    subject = _get_subject(db, subject_code)
    exercise = _get_exercise_by_ref(db, subject.id, exercise_ref)
    try:
        job_code = build_job_code(exercise, code_file.filename, content)
    except SubmissionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    user = _service_user(db)

    job = models.Job(
        user_id=user.id,
        exercise_id=exercise.id,
        code=job_code,
        status=models.JobStatus.pending,
        source="service",
        external_submission_id=external_submission_id,
    )
    db.add(job)
    try:
        db.commit()
    except IntegrityError:  # la misma entrega ha llegado dos veces a la vez
        db.rollback()
        job = db.query(models.Job).filter(models.Job.external_submission_id == external_submission_id).one_or_none()
        if job is None:
            raise
        return _existing_submission_payload(db, job, subject_code, exercise_ref, code_file.filename, content)
    db.refresh(job)
    return build_job_payload(db, job)


@router.get("/jobs/{job_id}", dependencies=[Depends(require_service_key)],
            summary="Estado y resultado de una entrega enviada por servicio")
def service_job(job_id: int, db: Session = Depends(get_db)):
    job = db.query(models.Job).filter(models.Job.id == job_id, models.Job.source == "service").first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return build_job_payload(db, job)


@router.get("/exercises", dependencies=[Depends(require_service_key)],
            summary="Catálogo de ejercicios con external_ref (los que no estén aquí no tienen capa 1)")
def service_exercises(subject_code: str = Query(...), db: Session = Depends(get_db)):
    subject = _get_subject(db, subject_code)
    rows = (
        db.query(models.Exercise)
        .join(models.Topic, models.Exercise.topic_id == models.Topic.id)
        .filter(models.Topic.subject_id == subject.id, models.Exercise.external_ref.isnot(None))
        .order_by(models.Exercise.external_ref)
        .all()
    )
    result = []
    for e in rows:
        n_tests = db.query(models.TestCase).filter(models.TestCase.exercise_id == e.id).count()
        result.append({
            "exercise_ref": e.external_ref,
            "title": e.title,
            "submission_type": e.expected_submission_type.value
            if hasattr(e.expected_submission_type, "value") else str(e.expected_submission_type),
            "tests_total": n_tests,
            "source_version": e.source_version,
        })
    return JSONResponse(result)


# ---------------------------------------------------------------------------
# Mejora 4: importación idempotente (una sola fuente de verdad)
# ---------------------------------------------------------------------------
from typing import Any, Dict, List, Literal  # noqa: E402

from pydantic import BaseModel, Field  # noqa: E402


class TestCaseDef(BaseModel):
    name: str
    hidden: bool = False
    content: Dict[str, Any]


class ExerciseDef(BaseModel):
    subject_code: str
    topic: str = Field(description="Nombre del tema; se crea si no existe")
    title: str
    description: Optional[str] = None
    level: Literal["beginner", "mid", "expert"] = "beginner"
    expected_submission_type: Literal["c_file", "zip_makefile"] = "c_file"
    is_required: bool = False
    execution_args: Optional[List[str]] = None
    static_rules: Optional[Dict[str, Any]] = None
    timeout_s: Optional[int] = Field(default=None, ge=1, le=30)
    source_version: str = Field(description="Versión en la fuente (la calcula el generador)")
    test_cases: List[TestCaseDef]


_EXERCISE_FIELDS = ("title", "description", "level", "expected_submission_type", "is_required",
                    "execution_args", "static_rules", "timeout_s", "source_version")


def _plain(value):
    return value.value if hasattr(value, "value") else value


def _validate_tests(test_cases: List[TestCaseDef]) -> None:
    from src import judge_v2
    names = [tc.name for tc in test_cases]
    if len(names) != len(set(names)):
        raise HTTPException(status_code=400, detail="Duplicate test case names")
    for tc in test_cases:
        try:
            judge_v2.validate_test_content(tc.content)
            judge_v2.decode_test_files(tc.content.get("input_files"))
            judge_v2.decode_test_files(tc.content.get("expected_files"))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"{tc.name}: {exc}")


@router.put("/exercises/{exercise_ref}", dependencies=[Depends(require_service_key)],
            summary="Crear o actualizar un ejercicio y sus tests por external_ref (idempotente)")
def service_upsert_exercise(
    exercise_ref: str,
    definition: ExerciseDef,
    dry_run: bool = Query(default=False, description="Solo decir qué cambiaría"),
    db: Session = Depends(get_db),
):
    _validate_tests(definition.test_cases)
    subject = _get_subject(db, definition.subject_code)
    exercise = (
        db.query(models.Exercise)
        .join(models.Topic, models.Exercise.topic_id == models.Topic.id)
        .filter(models.Topic.subject_id == subject.id, models.Exercise.external_ref == exercise_ref)
        .first()
    )
    wanted_tests = [(tc.name, tc.hidden, tc.content) for tc in definition.test_cases]

    changes: List[str] = []
    if exercise is None:
        changes.append("create exercise")
    else:
        for field in _EXERCISE_FIELDS:
            if _plain(getattr(exercise, field)) != getattr(definition, field):
                changes.append(f"update {field}")
        current = db.query(models.TestCase).filter(models.TestCase.exercise_id == exercise.id).order_by(models.TestCase.id).all()
        if [(tc.name, bool(tc.hidden), tc.content) for tc in current] != wanted_tests:
            changes.append(f"replace test cases ({len(current)} -> {len(wanted_tests)})")

    action = "created" if exercise is None else ("updated" if changes else "unchanged")
    if dry_run or action == "unchanged":
        return {"action": action, "dry_run": dry_run, "exercise_ref": exercise_ref, "changes": changes}

    topic = (
        db.query(models.Topic)
        .filter(models.Topic.subject_id == subject.id, models.Topic.name == definition.topic)
        .first()
    )
    if topic is None:
        topic = models.Topic(subject_id=subject.id, name=definition.topic)
        db.add(topic)
        db.flush()

    if exercise is None:
        exercise = models.Exercise(external_ref=exercise_ref, topic_id=topic.id, title=definition.title)
        db.add(exercise)
    exercise.topic_id = topic.id
    for field in _EXERCISE_FIELDS:
        setattr(exercise, field, getattr(definition, field))
    db.flush()

    # Los Runs antiguos no se tocan: guardan su tests_hash y se sabe con qué tests se evaluaron.
    db.query(models.TestCase).filter(models.TestCase.exercise_id == exercise.id).delete()
    for name, hidden, content in wanted_tests:
        db.add(models.TestCase(exercise_id=exercise.id, name=name, hidden=hidden, content=content))
    db.commit()
    return {"action": action, "dry_run": False, "exercise_ref": exercise_ref,
            "exercise_id": exercise.id, "changes": changes}
