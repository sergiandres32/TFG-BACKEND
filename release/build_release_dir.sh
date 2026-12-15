#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MANIFEST="${ROOT_DIR}/release/release_manifest_runtime.txt"
DIST_DIR="${ROOT_DIR}/release/dist"
REQUIRED_STREAMLIT_PATHS=(
  "Dockerfile.streamlit"
  "docker-compose-api.yml"
  "admin_streamlit.py"
  "student_streamlit.py"
  "subjects_streamlit.py"
)

if [[ ! -f "${MANIFEST}" ]]; then
  echo "[ERROR] Manifest not found: ${MANIFEST}" >&2
  exit 1
fi

VERSION="${1:-$(date +%Y%m%d-%H%M%S)}"
OUT_DIR="${DIST_DIR}/jutge-runtime-${VERSION}"

if [[ -e "${OUT_DIR}" ]]; then
  echo "[ERROR] Output directory already exists: ${OUT_DIR}" >&2
  echo "[INFO] Use another VERSION or remove the existing directory." >&2
  exit 1
fi

mkdir -p "${DIST_DIR}"

while IFS= read -r path; do
  [[ -z "${path}" ]] && continue
  [[ "${path}" =~ ^[[:space:]]*# ]] && continue
  if [[ ! -e "${ROOT_DIR}/${path}" ]]; then
    echo "[ERROR] Path from manifest does not exist: ${path}" >&2
    exit 1
  fi
done < "${MANIFEST}"

for required_path in "${REQUIRED_STREAMLIT_PATHS[@]}"; do
  if ! grep -Fxq "${required_path}" "${MANIFEST}"; then
    echo "[ERROR] Missing required Streamlit runtime path in manifest: ${required_path}" >&2
    echo "[INFO] Add it to release/release_manifest_runtime.txt before building the runtime release." >&2
    exit 1
  fi
done

TMP_MANIFEST="$(mktemp)"
trap 'rm -f "${TMP_MANIFEST}"' EXIT

grep -Ev '^\s*$|^\s*#' "${MANIFEST}" > "${TMP_MANIFEST}"
mkdir -p "${OUT_DIR}"

(
  cd "${ROOT_DIR}"
  tar -cf - \
    --exclude='__pycache__' \
    --exclude='*/__pycache__' \
    --exclude='*/__pycache__/*' \
    --exclude='*.pyc' \
    --exclude='*.pyo' \
    --exclude='.pytest_cache' \
    --exclude='.mypy_cache' \
    --exclude='.DS_Store' \
    --exclude='dev-tools/playwright-e2e/node_modules' \
    --exclude='dev-tools/playwright-e2e/playwright-report' \
    --exclude='dev-tools/playwright-e2e/test-results' \
    --exclude='release/dist' \
    --files-from="${TMP_MANIFEST}" \
  | tar -xf - -C "${OUT_DIR}"
)

echo "[OK] Runtime release directory created: ${OUT_DIR}"
echo "[INFO] Top-level contents:"
find "${OUT_DIR}" -maxdepth 2 -mindepth 1 | sed -n '1,120p'
