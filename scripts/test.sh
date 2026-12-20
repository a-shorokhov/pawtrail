#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python=.venv/bin/python
if [ ! -x "$python" ]; then
    echo "Сначала создайте окружение .venv и установите зависимости по README." >&2
    exit 1
fi
export DINO_MODEL_DIR=data/dino MATCH_THRESHOLD=0.821 RUN_DINO=1
unset SUPABASE_SECRET_KEY SUPABASE_URL
"$python" -m spikes.download_model
exec "$python" -m pytest -q "$@"
