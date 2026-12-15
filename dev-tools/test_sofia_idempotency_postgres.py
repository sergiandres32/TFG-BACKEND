#!/usr/bin/env python3
"""Exercise simultaneous service retries against a disposable PostgreSQL database."""
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
database_url = os.environ.get("JUTGE_TEST_DATABASE_URL", "")
if not database_url.startswith("postgresql://") or not database_url.endswith("/jutge_sofia_test"):
    raise SystemExit("JUTGE_TEST_DATABASE_URL must point to a dedicated PostgreSQL database named jutge_sofia_test")
os.environ["DATABASE_URL"] = database_url
os.environ["JWT_SECRET"] = "isolated-test-only-key-0123456789abcdef"
os.environ["JUTGE_SERVICE_API_KEYS"] = "isolated-service-test-key"

from fastapi.testclient import TestClient
from src.api import models, service
from src.api.database import Base, SessionLocal, engine
from src.api.main import app


def main():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        subject = models.Subject(code="IDEMPOTENCY_TEST", name="Idempotency test")
        session.add(subject)
        session.flush()
        topic = models.Topic(subject_id=subject.id, name="Tema")
        session.add(topic)
        session.flush()
        session.add(models.Exercise(topic_id=topic.id, title="Ejercicio", external_ref="T1-E1"))
        session.commit()
        service._service_user(session)

    original_user = service._service_user

    def race_submissions(codes, submission_id):
        barrier = threading.Barrier(len(codes))

        def wait_before_insert(session):
            user = original_user(session)
            barrier.wait(timeout=10)
            return user

        def send(code):
            with TestClient(app) as client:
                return client.post(
                    "/service/v1/submissions",
                    headers={"X-Api-Key": "isolated-service-test-key"},
                    data={"subject_code": "IDEMPOTENCY_TEST", "exercise_ref": "T1-E1", "external_submission_id": submission_id},
                    files={"code_file": ("solution.c", code, "text/plain")},
                )

        with patch.object(service, "_service_user", side_effect=wait_before_insert):
            with ThreadPoolExecutor(max_workers=len(codes)) as executor:
                return list(executor.map(send, codes))

    code = b"int main(void) { return 0; }\n"
    identical = race_submissions([code, code], "parallel-identical")
    assert [response.status_code for response in identical] == [202, 202], [response.text for response in identical]
    assert len({response.json()["job_id"] for response in identical}) == 1
    conflicting = race_submissions([code, b"int main(void) { return 1; }\n"], "parallel-conflict")
    assert sorted(response.status_code for response in conflicting) == [202, 409], [response.text for response in conflicting]
    with SessionLocal() as session:
        for submission_id in ("parallel-identical", "parallel-conflict"):
            assert session.query(models.Job).filter_by(external_submission_id=submission_id).count() == 1
    print("PASS PostgreSQL concurrent retries create one job and reject conflicting content")


if __name__ == "__main__":
    try:
        main()
    finally:
        engine.dispose()