#!/usr/bin/env python3
"""Check concurrent single-use LTI credentials on a disposable PostgreSQL database."""
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
database_url = os.environ.get("JUTGE_TEST_DATABASE_URL", "")
if not database_url.startswith("postgresql://") or not database_url.endswith("/jutge_sofia_test"):
    raise SystemExit("JUTGE_TEST_DATABASE_URL must point to a dedicated PostgreSQL database named jutge_sofia_test")
os.environ["DATABASE_URL"] = database_url
os.environ["JWT_SECRET"] = "isolated-test-only-key-0123456789abcdef"

from src.api import crud, models
from src.api.database import Base, SessionLocal, engine


def main():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        platform = models.LtiPlatform(name="LTI security test", consumer_key="test-key", consumer_secret="test-secret")
        session.add(platform)
        session.commit()
        platform_id = platform.id
        login_code = crud.create_lti_login_code(session, "test-token")

    def run_concurrently(operation):
        barrier = threading.Barrier(2)

        def attempt(_):
            with SessionLocal() as session:
                barrier.wait(timeout=10)
                return operation(session)

        with ThreadPoolExecutor(max_workers=2) as executor:
            return list(executor.map(attempt, range(2)))

    codes = run_concurrently(lambda session: crud.consume_lti_login_code(session, login_code))
    assert codes.count("test-token") == 1 and codes.count(None) == 1, codes
    nonces = run_concurrently(lambda session: crud.register_lti_nonce(session, platform_id, "nonce-test"))
    assert nonces.count(True) == 1 and nonces.count(False) == 1, nonces
    print("PASS PostgreSQL LTI login codes and nonces are single-use under concurrency")


if __name__ == "__main__":
    try:
        main()
    finally:
        engine.dispose()