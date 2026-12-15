"""Convierte un fichero subido (.c o .zip) en el texto que se guarda en Job.code.

Lo usan POST /submissions (alumno por LTI) y POST /service/v1/submissions (SOFIA),
para que las dos puertas acepten exactamente lo mismo.
"""
import base64
import json

SUBMISSION_V2_PREFIX = "__JUTGE_SUBMISSION_V2__:"
MAX_ZIP_BYTES = 5 * 1024 * 1024


class SubmissionError(ValueError):
    """Entrega no válida -> HTTP 400 con este mensaje."""


def expected_type(exercise) -> str:
    value = exercise.expected_submission_type
    return value.value if hasattr(value, "value") else str(value or "c_file")


def build_job_code(exercise, filename: str, content: bytes) -> str:
    filename = (filename or "submission.c").strip()
    lower = filename.lower()
    if not (lower.endswith(".c") or lower.endswith(".zip")):
        raise SubmissionError("Only .c or .zip submissions are supported")

    incoming = "zip_makefile" if lower.endswith(".zip") else "c_file"
    expected = expected_type(exercise)
    if incoming != expected:
        exp_ext = ".zip" if expected == "zip_makefile" else ".c"
        got_ext = ".zip" if incoming == "zip_makefile" else ".c"
        raise SubmissionError(f"This exercise expects {exp_ext} submissions, but received {got_ext}")

    if not content:
        raise SubmissionError("Code file is empty")

    if incoming == "c_file":
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            raise SubmissionError("C source must be UTF-8 text")
        if not text.strip():
            raise SubmissionError("Code file is empty")
        return text

    if len(content) > MAX_ZIP_BYTES:
        raise SubmissionError("Zip submission too large (max 5 MB)")
    payload = {
        "format": "zip_makefile",
        "filename": filename,
        "zip_b64": base64.b64encode(content).decode("ascii"),
    }
    return SUBMISSION_V2_PREFIX + json.dumps(payload, ensure_ascii=False)
