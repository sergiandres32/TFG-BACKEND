#!/usr/bin/env python3
"""Exercise the worker's per-job Docker sandbox, including an OOM case.

Run inside the worker container after building the configured execution image:
    python3 dev-tools/test_worker_docker_sandbox.py
"""
from __future__ import annotations

import base64
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
import docker

test_root = tempfile.mkdtemp(prefix="jutge_sandbox_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{test_root}/test.db"
os.environ["JUDGE_EXECUTION_MODE"] = "docker"
os.environ.setdefault("JUDGE_DOCKER_MEMORY", "128m")
os.environ.setdefault("JUDGE_DOCKER_CPUS", "1")
os.environ.setdefault("JUDGE_DOCKER_PIDS_LIMIT", "64")
os.environ.setdefault("JUDGE_DOCKER_JOB_TIMEOUT", "120")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import worker  # noqa: E402
from src.api import models  # noqa: E402
from src.api.database import Base, SessionLocal, engine  # noqa: E402

ARGUMENTS_CODE = r"""
#include <stdio.h>
#include <stdlib.h>
int main(int argc, char **argv) {
    int input;
    if (argc != 3 || scanf("%d", &input) != 1) return 2;
    printf("%d\n", input + atoi(argv[1]) + atoi(argv[2]));
    return 0;
}
"""

ZIP_CODE = r"""
#include <stdio.h>
int main(void) {
    FILE *source = fopen("fixture.bin", "rb");
    FILE *target = fopen("result.bin", "wb");
    int value;
    if (!source || !target) return 2;
    while ((value = fgetc(source)) != EOF) fputc(value, target);
    fclose(source);
    fclose(target);
    return 0;
}
"""

OOM_CODE = r"""
#include <stddef.h>
#include <stdlib.h>
int main(void) {
    size_t size = 1024UL * 1024UL * 1024UL;
    volatile unsigned char *memory = malloc(size);
    if (!memory) return 2;
    for (size_t i = 0; i < size; i += 4096) memory[i] = 1;
    return 0;
}
"""

PROC_ACCESS_CODE = r"""
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
int main(void) {
    int memory = open("/proc/1/mem", O_RDONLY);
    int output = open("/proc/1/fd/1", O_WRONLY);
    printf("%s %s\n", memory < 0 ? "denied" : "open", output < 0 ? "denied" : "open");
    if (memory >= 0) close(memory);
    if (output >= 0) close(output);
    return 0;
}
"""


def create_case(db, exercise_id: int, name: str, content: dict) -> None:
    db.add(models.TestCase(exercise_id=exercise_id, name=name, content=content, hidden=True))


def create_job(db, user_id: int, exercise_id: int, code: str) -> models.Job:
    job = models.Job(user_id=user_id, exercise_id=exercise_id, code=code)
    db.add(job)
    db.commit()
    db.refresh(job)
    db.expunge(job)
    return job


def process_and_get_verdict(job: models.Job) -> str:
    worker.process_job(job, SessionLocal)
    db = SessionLocal()
    try:
        stored_job = db.query(models.Job).filter(models.Job.id == job.id).one()
        assert stored_job.status == models.JobStatus.completed, stored_job.status
        run = db.query(models.Run).filter(models.Run.id == stored_job.run_id).one()
        return run.verdict.value if hasattr(run.verdict, "value") else str(run.verdict)
    finally:
        db.close()


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        subject = models.Subject(code="SANDBOX", name="Docker sandbox test")
        student = models.User(
            username="sandbox_student",
            email="sandbox_student@example.test",
            password_hash="unused",
            role=models.RoleEnum.student,
        )
        db.add_all([subject, student])
        db.flush()
        db.add(models.UserSubjectEnrollment(
            user_id=student.id,
            subject_id=subject.id,
            role_in_subject=models.RoleEnum.student,
        ))
        topic = models.Topic(subject_id=subject.id, name="sandbox")
        db.add(topic)
        db.flush()

        arguments_exercise = models.Exercise(
            topic_id=topic.id,
            title="arguments",
            level=models.ExerciseLevel.beginner,
            execution_args=["7"],
            source_version="sandbox-v1",
        )
        zip_exercise = models.Exercise(
            topic_id=topic.id,
            title="zip-fixture",
            level=models.ExerciseLevel.beginner,
            expected_submission_type=models.ExerciseSubmissionType.zip_makefile,
        )
        oom_exercise = models.Exercise(
            topic_id=topic.id,
            title="memory-limit",
            level=models.ExerciseLevel.beginner,
        )
        proc_exercise = models.Exercise(
            topic_id=topic.id,
            title="judge-process-isolation",
            level=models.ExerciseLevel.beginner,
        )
        db.add_all([arguments_exercise, zip_exercise, oom_exercise, proc_exercise])
        db.flush()

        create_case(db, arguments_exercise.id, "arguments-input", {
            "input": "10\n", "expected": "20\n", "mode": "exact", "args": ["3"],
        })

        fixture_bytes = b"\x00\x01\xff"
        create_case(db, zip_exercise.id, "fixture-overrides-project", {
            "input_files": {
                "fixture.bin": {
                    "encoding": "base64",
                    "data": base64.b64encode(fixture_bytes).decode("ascii"),
                }
            },
            "expected_files": {
                "result.bin": {
                    "encoding": "base64",
                    "data": base64.b64encode(fixture_bytes).decode("ascii"),
                }
            },
            "output_files": ["result.bin"],
        })
        create_case(db, oom_exercise.id, "exceeds-container-memory", {
            "input": "", "expected": "", "mode": "exact",
        })
        create_case(db, proc_exercise.id, "judge-process-inaccessible", {
            "input": "", "expected": "denied denied\n", "mode": "exact",
        })
        db.commit()

        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w") as archive:
            archive.writestr("Makefile", "all:\n\tgcc main.c -o submission\n")
            archive.writestr("main.c", ZIP_CODE)
            archive.writestr("fixture.bin", b"student-project-version")
        zip_payload = worker.SUBMISSION_V2_PREFIX + json.dumps({
            "format": "zip_makefile",
            "filename": "sandbox.zip",
            "zip_b64": base64.b64encode(zip_buffer.getvalue()).decode("ascii"),
        })

        jobs = [
            create_job(db, student.id, arguments_exercise.id, ARGUMENTS_CODE),
            create_job(db, student.id, oom_exercise.id, OOM_CODE),
            create_job(db, student.id, zip_exercise.id, zip_payload),
            create_job(db, student.id, proc_exercise.id, PROC_ACCESS_CODE),
        ]
    finally:
        db.close()

    assert process_and_get_verdict(jobs[0]) == "AC", "C/argv/stdin job did not pass"
    db = SessionLocal()
    try:
        stored_job = db.query(models.Job).filter(models.Job.id == jobs[0].id).one()
        run = db.query(models.Run).filter(models.Run.id == stored_job.run_id).one()
        assert run.details["source_version"] == "sandbox-v1", run.details
        assert run.details["test_manifest"] == [{"id": "arguments-input", "hidden": True}], run.details
        assert run.details["tests_hash"], run.details
    finally:
        db.close()
    assert process_and_get_verdict(jobs[1]) == "OOM", "memory stress did not produce OOM"
    assert process_and_get_verdict(jobs[2]) == "AC", "worker did not survive OOM or ZIP fixture failed"
    assert process_and_get_verdict(jobs[3]) == "AC", "submission could open judge process memory or stdout"
    client = docker.from_env()
    try:
        leftovers = client.containers.list(all=True, filters={"label": "org.jutge.job=true"})
        assert not leftovers, f"job containers were not removed: {[item.name for item in leftovers]}"
    finally:
        client.close()
    print("PASS C args/stdin runs in Docker sandbox")
    print("PASS memory exhaustion is limited to one job and recorded as OOM")
    print("PASS worker continues and ZIP fixtures/output artifacts still work")
    print("PASS submission cannot open judge process memory or stdout")
    print("PASS all per-job containers are removed")


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(test_root, ignore_errors=True)