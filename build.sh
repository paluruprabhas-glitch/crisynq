#!/usr/bin/env bash
set -o errexit

pip install --upgrade pip
pip install -r backend/requirements.txt

if command -v npm >/dev/null 2>&1; then
  cd frontend
  npm ci --no-audit --no-fund
  npm run build
  cd ..
fi
