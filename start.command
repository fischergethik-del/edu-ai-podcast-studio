#!/bin/bash
cd "$(dirname "$0")"
command -v ffmpeg >/dev/null || { echo "ffmpeg fehlt. Bitte einmalig installieren:  brew install ffmpeg"; read -r; exit 1; }
if [ ! -d .venv ]; then
  echo "Richte das Studio einmalig ein ..."
  python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt
fi
.venv/bin/python app.py
