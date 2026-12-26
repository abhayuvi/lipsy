PY := backend/.venv/bin
export PATH := $(CURDIR)/.tools/node/bin:$(PATH)

.PHONY: setup models check serve dev-ui ui test lint sample
setup:   ; scripts/setup.sh
models:  ; scripts/download_models.sh
check:   ; $(PY)/lipsy check
serve:   ; $(PY)/lipsy serve
ui:      ; cd frontend && npm run build
dev-ui:  ; cd frontend && npm run dev
test:    ; cd backend && .venv/bin/pytest -q
lint:    ; cd backend && .venv/bin/ruff check lipsy tests
sample:  ; $(PY)/python scripts/make_sample.py
