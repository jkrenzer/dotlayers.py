#!/usr/bin/env bash
set -euo pipefail
cd "${WORKSPACE}"

poetry check --lock
poetry sync --extras search --no-interaction
python .docker/verify-environment.py
poetry run prek install
