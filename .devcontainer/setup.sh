#!/usr/bin/env bash
set -euo pipefail
cd "${WORKSPACE}"

poetry check --lock
poetry sync --no-root --no-interaction
python .docker/verify-environment.py
