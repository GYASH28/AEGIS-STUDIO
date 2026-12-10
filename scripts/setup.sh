#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
.venv/bin/python -m pip install '.[desktop]'
printf 'Installed. Install Android SDK Platform-Tools and Build-Tools separately. Launch .venv/bin/aegis-studio\n'
