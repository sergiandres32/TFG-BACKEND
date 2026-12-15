#!/usr/bin/env python3
"""Validate the required files in an unpacked runtime release."""
import sys
from pathlib import Path


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 dev-tools/test_release_package.py /path/to/unpacked-release")
    root = Path(sys.argv[1])
    required = (
        ".env.example", ".gitignore", "Dockerfile", "Dockerfile.streamlit", "docker-compose-api.yml",
        "admin_streamlit.py", "student_streamlit.py", "subjects_streamlit.py", "lti_sso.py",
        "src/api/main.py", "src/api/service.py", "src/judge_container_runner.py", "src/worker.py",
        "release/professor.env.example", "release/release_manifest_runtime.txt",
        "release/build_release.sh", "release/build_release_dir.sh", "tests/test_judge_capabilities.py",
    )
    missing = [path for path in required if not (root / path).is_file()]
    if missing:
        raise SystemExit(f"Missing release files: {', '.join(missing)}")
    for path in (".env", ".env.professor"):
        if (root / path).exists():
            raise SystemExit(f"Refusing package containing local secrets: {path}")
    print("PASS required runtime files and no local environment files")


if __name__ == "__main__":
    main()