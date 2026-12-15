#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MANIFEST="${ROOT_DIR}/release/release_manifest_runtime.txt"
DIST_DIR="${ROOT_DIR}/release/dist"

if [[ ! -f "${MANIFEST}" ]]; then
  echo "[ERROR] Manifest not found: ${MANIFEST}" >&2
  exit 1
fi

VERSION="${1:-$(date +%Y%m%d-%H%M%S)}"
PKG_NAME="jutge-runtime-${VERSION}.tar.gz"
PKG_PATH="${DIST_DIR}/${PKG_NAME}"

if [[ -e "${PKG_PATH}" ]]; then
  echo "[ERROR] Output archive already exists: ${PKG_PATH}" >&2
  echo "[INFO] Use another VERSION; existing release archives are never overwritten." >&2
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

TMP_MANIFEST="$(mktemp)"
trap 'rm -f "${TMP_MANIFEST}"' EXIT

# Exclude comments and empty lines in manifest
grep -Ev '^\s*$|^\s*#' "${MANIFEST}" > "${TMP_MANIFEST}"

(
  cd "${ROOT_DIR}"
  tar -czf "${PKG_PATH}" \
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
    --files-from="${TMP_MANIFEST}"
)

echo "[OK] Runtime release package created: ${PKG_PATH}"
echo "[INFO] Contents:"
tar -tzf "${PKG_PATH}" | sed -n '1,120p'
