#!/usr/bin/env python3
"""Check that worker loads exercise metadata and tests in one database read."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
test_directory = tempfile.TemporaryDirectory(prefix="jutge_sofia_snapshot_")
os.environ["DATABASE_URL"] = f"sqlite:///{test_directory.name}/test.db"
os.environ["JWT_SECRET"] = "isolated-test-only-key-0123456789abcdef"

from sqlalchemy import event
from src.api import models
from src.api.database import Base, SessionLocal, engine
from src.worker import _build_tests_obj


def main():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        subject = models.Subject(code="SIOP", name="Prueba aislada")
        session.add(subject)
        session.flush()
        topic = models.Topic(subject_id=subject.id, name="Tema")
        session.add(topic)
        session.flush()
        exercise = models.Exercise(topic_id=topic.id, title="Ejercicio", source_version="v1")
        session.add(exercise)
        session.flush()
        exercise_id = exercise.id
        session.add(models.TestCase(exercise_id=exercise_id, name="t1", hidden=True, content={"expected": "ok"}))
        session.commit()

    reads = []

    def record_read(connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            reads.append(statement)

    event.listen(engine, "before_cursor_execute", record_read)
    try:
        snapshot = _build_tests_obj(SessionLocal, exercise_id)
    finally:
        event.remove(engine, "before_cursor_execute", record_read)
    assert snapshot["source_version"] == "v1", snapshot
    assert snapshot["tests"][0]["id"] == "t1" and snapshot["tests"][0]["hidden"], snapshot
    assert len(reads) == 1, f"Exercise metadata and tests were read in {len(reads)} separate SELECTs"
    assert _build_tests_obj(SessionLocal, 999999)["tests"] == []
    print("PASS exercise version and tests loaded in one SELECT")


if __name__ == "__main__":
    try:
        main()
    finally:
        engine.dispose()
        test_directory.cleanup()