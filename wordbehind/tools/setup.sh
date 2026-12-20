#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/.."
export U2NET_HOME="$PWD/models/rembg" HF_HOME="$PWD/models/hf" XDG_CACHE_HOME="$PWD/models/cache" PIP_CACHE_DIR="$PWD/models/pipcache" HF_HUB_DISABLE_XET=1
echo "[1/4] python env"; [ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q faster-whisper "rembg[cpu]" pillow numpy
echo "[2/4] fonts"
curl -fsSL -o fonts/Anton-Regular.ttf "https://raw.githubusercontent.com/google/fonts/main/ofl/anton/Anton-Regular.ttf"
curl -fsSL -o "fonts/Inter.ttf" "https://raw.githubusercontent.com/google/fonts/main/ofl/inter/Inter%5Bopsz%2Cwght%5D.ttf"
echo "[3/4] speech model (~0.5 GB)"
.venv/bin/python -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8', download_root='models/whisper'); print('whisper ok')"
echo "[4/4] cut-out model (~1 GB)"
.venv/bin/python -c "from rembg import new_session; new_session('birefnet-portrait'); print('rembg ok')"
echo SETUP_DONE
