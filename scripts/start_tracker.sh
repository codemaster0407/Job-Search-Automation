#!/usr/bin/env bash
# Start the job tracker stack:
#   1. Local LLM for the filter agent:  vllm-mlx serve RedHatAI/Phi-4-mini-instruct-FP8-dynamic
#   2. Tracker web UI:                  tracker_app.py (http://127.0.0.1:5001)
#
# Both run in the same process group -> Ctrl+C stops everything.
#
# Usage:
#   ./scripts/start_tracker.sh            # minimal deps (UI + CV pipeline)
#   ./start_tracker.sh --full             # also installs guardrails + NLI + embeddings (large download)
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
VENV="$ROOT/.venv-tracker"
PY="$VENV/bin/python"
LOGDIR="$ROOT/logs"
mkdir -p "$LOGDIR"

MINIMAL_DEPS="flask google-genai python-dotenv pydantic python-docx requests"
FULL_DEPS="$MINIMAL_DEPS guardrails-ai guardrails-ai-provenance-nli sentence-transformers nltk"

# ---------------------------------------------------------------------------
# 1. uv venv (created once, reused on every start)
# ---------------------------------------------------------------------------
if ! command -v uv >/dev/null; then
    echo "ERROR: uv not found on PATH (install: curl -LsSf https://astral.sh/uv/install.sh | sh)"
    exit 1
fi
if [ ! -x "$PY" ]; then
    echo "[setup] creating uv venv at .venv-tracker ..."
    uv venv "$VENV" --python 3.11
fi

echo "[setup] installing dependencies ..."
if [ "${1:-}" = "--full" ]; then
    uv pip install --python "$PY" $FULL_DEPS
else
    uv pip install --python "$PY" $MINIMAL_DEPS
fi

# ---------------------------------------------------------------------------
# 2. vLLM-MLX server (skip if already serving)
# ---------------------------------------------------------------------------
VLLM_PORT="${VLLM_PORT:-8000}"
vllm_healthy() { curl -fsS -o /dev/null --max-time 3 "http://127.0.0.1:$VLLM_PORT/v1/models"; }
if vllm_healthy; then
    echo "[llm] already running on port $VLLM_PORT, not starting again"
else
    if ! command -v vllm-mlx >/dev/null; then
        if command -v uv >/dev/null && uv tool list 2>/dev/null | grep -q vllm-mlx; then
            export PATH="$HOME/.local/bin:$PATH"
        fi
    fi
    if ! command -v vllm-mlx >/dev/null; then
        echo "ERROR: vllm-mlx not found on PATH."
        echo "  Install it (isolated tool env, keeps your conda envs clean):"
        echo "    uv tool install vllm-mlx"
        echo "  Then re-run this script (or set VLLM_MLX_BIN=/path/to/vllm-mlx)."
        exit 1
    fi
    VLLM_BIN="${VLLM_MLX_BIN:-$(command -v vllm-mlx)}"
    echo "[llm] starting $VLLM_BIN serve RedHatAI/Phi-4-mini-instruct-FP8-dynamic (port $VLLM_PORT) ..."
    "$VLLM_BIN" serve RedHatAI/Phi-4-mini-instruct-FP8-dynamic \
        --host 127.0.0.1 --port "$VLLM_PORT" \
        > "$LOGDIR/vllm_mlx.log" 2>&1 &
    VLLM_PID=$!
    echo "[llm] pid $VLLM_PID, log: $LOGDIR/vllm_mlx.log"
    echo -n "[llm] waiting for model to load "
    for i in $(seq 1 60); do
        if vllm_healthy; then
            echo " ready"; break
        fi
        if ! kill -0 "$VLLM_PID" 2>/dev/null; then
            echo " FAILED (see $LOGDIR/vllm_mlx.log)"; exit 1
        fi
        echo -n "."; sleep 2
    done
fi

# ---------------------------------------------------------------------------
# 3. Tracker UI (foreground; Ctrl+C stops UI, and the trap stops the LLM too)
# ---------------------------------------------------------------------------
VLLM_PORT="$VLLM_PORT" "$PY" tracker_app.py &
UI_PID=$!
cleanup() { echo; echo "[stop] shutting down (ui=$UI_PID)"; kill "$UI_PID" 2>/dev/null || true; }
trap cleanup EXIT INT TERM
echo "[ui]  http://127.0.0.1:5001  (Ctrl+C to stop)"
wait "$UI_PID"
