#!/usr/bin/env bash
set -o errexit

echo "==> Installing Python dependencies from backend/requirements.txt"
pip install --upgrade pip
pip install -r backend/requirements.txt

if command -v npm >/dev/null 2>&1; then
  echo "==> Building React frontend with npm ($(node --version 2>/dev/null || echo 'node'))"
  cd frontend
  npm install --no-audit --no-fund
  npm run build
  cd ..
else
  echo "==> WARNING: npm not found in Python runtime; switch Render Runtime to Docker to build frontend/dist"
fi
