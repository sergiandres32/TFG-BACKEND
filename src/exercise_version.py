"""Versión de un ejercicio (mejora 4).

- ``source_version``: la pone quien importa (nuestro generador a partir de exercises.yaml).
  Es la misma que llevan las fichas de SOFIA: si no coinciden, Jutge y SOFIA están
  corrigiendo versiones distintas del ejercicio.
- ``tests_hash``: la calcula Jutge sobre lo que ejecuta de verdad (args, reglas, tiempo
  límite y tests). Se guarda en cada Run: así se sabe con qué tests se evaluó cada entrega
  aunque después se cambien.
"""
import hashlib
import json
from typing import Any, Dict


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def tests_hash(tests_obj: Dict[str, Any]) -> str:
    relevant = {
        "exercise_args": tests_obj.get("exercise_args") or [],
        "static_rules": tests_obj.get("static_rules"),
        "timeout_s": tests_obj.get("timeout_s"),
        "tests": sorted(tests_obj.get("tests") or [], key=lambda t: str(t.get("id"))),
    }
    return hashlib.sha256(_canonical(relevant)).hexdigest()[:16]
