#!/usr/bin/env python3
"""Check that SOFIA results retain the exercise version used by the worker."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
test_directory = tempfile.TemporaryDirectory(prefix="jutge_sofia_version_")
os.environ["DATABASE_URL"] = f"sqlite:///{test_directory.name}/test.db"
os.environ["JWT_SECRET"] = "isolated-test-only-key-0123456789abcdef"
os.environ["JUTGE_SERVICE_API_KEYS"] = "isolated-service-test-key"
os.environ["JUDGE_EXECUTION_MODE"] = "local"

from fastapi.testclient import TestClient
from src.api import models
from src.api.database import Base, SessionLocal, engine
from src.api.main import app
from src.worker import process_job


def main():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        session.add(models.Subject(code="SIOP", name="Prueba aislada"))
        session.commit()

    headers = {"X-Api-Key": "isolated-service-test-key"}
    definition = {
        "subject_code": "SIOP",
        "topic": "Tema 1",
        "title": "Ejercicio",
        "source_version": "v1",
        "test_cases": [
            {"name": "visible", "hidden": False, "content": {"expected": "ok\n"}},
            {"name": "reservado", "hidden": True, "content": {"expected": "ok\n"}},
        ],
    }
    with TestClient(app) as client:
        response = client.put("/service/v1/exercises/T1-E1", headers=headers, json=definition)
        assert response.status_code == 200 and response.json()["action"] == "created", response.text
        response = client.post(
            "/service/v1/submissions",
            headers=headers,
            data={"exercise_ref": "T1-E1", "subject_code": "SIOP", "external_submission_id": "test-1"},
            files={"code_file": ("solution.c", b'#include <stdio.h>\nint main(void) { puts("ok"); }\n', "text/plain")},
        )
        assert response.status_code == 202, response.text
        job_id = response.json()["job_id"]
        with SessionLocal() as session:
            job = session.query(models.Job).filter_by(id=job_id).one()
            session.expunge(job)
        process_job(job, SessionLocal)
        original = client.get(f"/service/v1/jobs/{job_id}", headers=headers).json()
        assert original["verdict"] == "AC", original
        assert original["exercise_version"]["source_version"] == "v1", original
        assert original["summary"]["tests_total"] == 2 and original["summary"]["public_total"] == 1, original
        response = client.post(
            "/service/v1/submissions",
            headers=headers,
            data={"exercise_ref": "T1-E1", "subject_code": "SIOP", "external_submission_id": "test-compile"},
            files={"code_file": ("bad.c", b"not valid C", "text/plain")},
        )
        assert response.status_code == 202, response.text
        compile_job_id = response.json()["job_id"]
        with SessionLocal() as session:
            compile_job = session.query(models.Job).filter_by(id=compile_job_id).one()
            session.expunge(compile_job)
        process_job(compile_job, SessionLocal)
        compile_result = client.get(f"/service/v1/jobs/{compile_job_id}", headers=headers).json()
        assert compile_result["verdict"] == "CE" and compile_result["summary"]["tests_total"] == 2, compile_result
        definition["source_version"] = "v2"
        definition["test_cases"] = [{"name": "nuevo", "hidden": False, "content": {"expected": "other\n"}}]
        response = client.put("/service/v1/exercises/T1-E1", headers=headers, json=definition)
        assert response.status_code == 200 and response.json()["action"] == "updated", response.text
        updated = client.get(f"/service/v1/jobs/{job_id}", headers=headers).json()
        assert updated["exercise_version"] == original["exercise_version"], updated
        assert updated["summary"] == original["summary"], updated
        assert updated["tests"] == original["tests"], updated
        updated_compile = client.get(f"/service/v1/jobs/{compile_job_id}", headers=headers).json()
        assert updated_compile["exercise_version"] == compile_result["exercise_version"], updated_compile
        assert updated_compile["summary"] == compile_result["summary"], updated_compile
        with SessionLocal() as session:
            job = session.query(models.Job).filter_by(id=job_id).one()
            run = session.query(models.Run).filter_by(id=job.run_id).one()
            run.details = {"results": [{"test_id": "reservado", "passed": False, "detail": {"expected": "secret"}}]}
            session.commit()
        legacy = client.get(f"/service/v1/jobs/{job_id}", headers=headers).json()
        assert legacy["exercise_version"]["source_version"] is None, legacy
        assert legacy["summary"]["tests_total"] is None and legacy["summary"]["public_total"] is None, legacy
        assert legacy["tests"][0]["hidden"] and "detail" not in legacy["tests"][0], legacy
    print("PASS SOFIA result preserves source version and tests hash")


if __name__ == "__main__":
    try:
        main()
    finally:
        engine.dispose()
        test_directory.cleanup()