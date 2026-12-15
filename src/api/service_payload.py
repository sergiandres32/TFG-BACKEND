"""Respuesta de la API de servicio (mejora 2) a partir de Job + Run.

Lo usan POST /service/v1/submissions y GET /service/v1/jobs/{id}.

Reglas:
- Jutge da hechos (qué tests pasan y por qué); el color del semáforo lo calcula SOFIA.
- De un test oculto solo se dice si pasa y el motivo: nunca entrada, salida ni ``detail``.
"""
from __future__ import annotations

from typing import Any, Dict

from . import models

_LEGACY_REASONS = {
    "Out of Memory": "memory_limit",
    "Time Limit Exceeded": "timeout",
}


def _reason(result: Dict[str, Any]) -> str:
    """``reason`` de un test; deduce el de runs anteriores a la mejora 03."""
    if result.get("reason"):
        return result["reason"]
    if result.get("passed"):
        return "ok"
    details = str(result.get("details") or "")
    if details in _LEGACY_REASONS:
        return _LEGACY_REASONS[details]
    if details.startswith("Runtime Error"):
        return "runtime_error"
    if "file" in details.lower():
        return "wrong_output_file"
    return "wrong_output"


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def build_job_payload(db, job: models.Job) -> Dict[str, Any]:
    exercise = db.query(models.Exercise).filter(models.Exercise.id == job.exercise_id).first()
    status = job.status.value if hasattr(job.status, "value") else str(job.status)
    payload: Dict[str, Any] = {
        "job_id": job.id,
        "status": status,
        "exercise_ref": getattr(exercise, "external_ref", None),
        "external_submission_id": job.external_submission_id,
        "created_at": _iso(job.created_at),
    }
    if status in ("pending", "evaluating"):
        return payload
    if status == "failed":
        # Fallo de Jutge (no de la entrega): SOFIA lo reintenta.
        payload["error"] = job.error_message
        return payload

    run = db.query(models.Run).filter(models.Run.id == job.run_id).first() if job.run_id else None
    if run is None:
        payload.update({"status": "failed", "error": "Run not found"})
        return payload

    details = run.details or {}
    results = details.get("results") or []
    test_manifest = details.get("test_manifest")
    hidden_by_name = {tc["id"]: bool(tc["hidden"]) for tc in test_manifest or []}

    tests = []
    for r in results:
        name = r.get("test_id")
        hidden = bool(r.get("hidden", hidden_by_name.get(name, True)))
        item = {"id": name, "hidden": hidden, "passed": bool(r.get("passed")), "reason": _reason(r)}
        if not hidden and not item["passed"] and r.get("detail"):
            item["detail"] = r["detail"]
        tests.append(item)

    public_total = sum(1 for tc in test_manifest if not tc["hidden"]) if test_manifest is not None else None
    verdict = run.verdict.value if hasattr(run.verdict, "value") else str(run.verdict)
    analysis = run.analysis_report or {}

    payload.update({
        "verdict": verdict,
        "compile": {
            "ok": verdict != "CE",
            "errors": details.get("compile_error"),
            "warnings": details.get("compile_warnings"),
        },
        "summary": {
            "tests_total": len(test_manifest) if test_manifest is not None else None,
            "tests_passed": sum(1 for t in tests if t["passed"]),
            "public_total": public_total,
            "public_passed": sum(1 for t in tests if t["passed"] and not t["hidden"]),
        },
        "tests": tests,
        # Reglas estáticas de 0.6.2 (p. ej. printf prohibido en T3): orientativas, evidencia para SOFIA.
        "static_analysis": {
            "violations": [v for f in analysis.get("files", []) for v in f.get("violations", [])],
        } if analysis else None,
        # Mejora 4: con qué versión del ejercicio y de los tests se evaluó.
        "exercise_version": {
            "source_version": details.get("source_version"),
            "tests_hash": details.get("tests_hash"),
        },
        "duration_ms": run.duration_ms,
        "completed_at": _iso(job.completed_at),
    })
    return payload
