#!/usr/bin/env python3
"""Check snapshot consistency during a concurrent import in a disposable PostgreSQL database."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
database_url = os.environ.get("JUTGE_TEST_DATABASE_URL", "")
if not database_url.startswith("postgresql://") or not database_url.endswith("/jutge_sofia_test"):
    raise SystemExit("JUTGE_TEST_DATABASE_URL must point to a dedicated PostgreSQL database named jutge_sofia_test")
os.environ["DATABASE_URL"] = database_url
os.environ["JWT_SECRET"] = "isolated-test-only-key-0123456789abcdef"

from sqlalchemy import event
from src.api import models
from src.api.database import Base, SessionLocal, engine
from src.worker import _build_tests_obj


def main():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        subject = models.Subject(code="SNAPSHOT_TEST", name="Snapshot test")
        session.add(subject)
        session.flush()
        topic = models.Topic(subject_id=subject.id, name="Tema")
        session.add(topic)
        session.flush()
        exercise = models.Exercise(topic_id=topic.id, title="Ejercicio", source_version="v1")
        session.add(exercise)
        session.flush()
        exercise_id = exercise.id
        session.add(models.TestCase(exercise_id=exercise_id, name="test-v1", hidden=True, content={"expected": "v1"}))
        session.commit()

    imported = False

    def update_after_read(connection, cursor, statement, parameters, context, executemany):
        nonlocal imported
        if imported or not statement.lstrip().upper().startswith("SELECT"):
            return
        if "test_cases" not in statement and "exercises" not in statement:
            return
        imported = True
        with SessionLocal() as update_session:
            exercise = update_session.query(models.Exercise).filter_by(id=exercise_id).one()
            exercise.source_version = "v2"
            update_session.query(models.TestCase).filter_by(exercise_id=exercise_id).delete()
            update_session.add(models.TestCase(exercise_id=exercise_id, name="test-v2", hidden=False, content={"expected": "v2"}))
            update_session.commit()

    event.listen(engine, "after_cursor_execute", update_after_read)
    try:
        snapshot = _build_tests_obj(SessionLocal, exercise_id)
    finally:
        event.remove(engine, "after_cursor_execute", update_after_read)
    assert imported, "Concurrent import did not run"
    assert snapshot["source_version"] == "v1", snapshot
    assert [(case["id"], case["hidden"]) for case in snapshot["tests"]] == [("test-v1", True)], snapshot
    current = _build_tests_obj(SessionLocal, exercise_id)
    assert current["source_version"] == "v2" and current["tests"][0]["id"] == "test-v2", current
    print("PASS PostgreSQL snapshot remains coherent during concurrent import")


if __name__ == "__main__":
    try:
        main()
    finally:
        engine.dispose()