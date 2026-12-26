#!/usr/bin/env bash
# One-shot, project-local setup: Python 3.10 venv, Node.js, ffmpeg, frontend deps.
# Nothing is installed system-wide.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
NODE_VERSION="v22.12.0"

command -v uv >/dev/null || { echo "Install uv first: https://docs.astral.sh/uv/"; exit 1; }

echo "==> Python environment"
[ -d backend/.venv ] || uv venv --python 3.10 backend/.venv
uv pip install --python backend/.venv/bin/python -r backend/requirements.txt
uv pip install --python backend/.venv/bin/python -e backend --no-deps

echo "==> ffmpeg (static build, cached inside the venv)"
backend/.venv/bin/python -c "from static_ffmpeg import run; print(run.get_or_fetch_platform_executables_else_raise())"

echo "==> Node.js"
if ! command -v npm >/dev/null && [ ! -x .tools/node/bin/npm ]; then
  case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) P=darwin-arm64 ;; Darwin-x86_64) P=darwin-x64 ;;
    Linux-x86_64) P=linux-x64 ;; Linux-aarch64) P=linux-arm64 ;;
    *) echo "Unsupported platform, install Node 20+ manually"; exit 1 ;;
  esac
  F="node-$NODE_VERSION-$P.tar.gz"
  mkdir -p .tools/dl
  curl -fL -o ".tools/dl/$F" "https://nodejs.org/dist/$NODE_VERSION/$F"
  curl -fsSL "https://nodejs.org/dist/$NODE_VERSION/SHASUMS256.txt" | grep " $F\$" > .tools/dl/node.sha256
  (cd .tools/dl && shasum -a 256 -c node.sha256)
  mkdir -p .tools/node && tar -xzf ".tools/dl/$F" -C .tools/node --strip-components=1
fi

if [ -f frontend/package.json ]; then
  echo "==> Frontend"
  export PATH="$ROOT/.tools/node/bin:$PATH"
  (cd frontend && npm install && npm run build)
fi
echo "Setup complete. Next: scripts/download_models.sh"
