#!/usr/bin/env bash
set -e
WITH_VOICE=false
for arg in "$@"; do
  [ "$arg" = "--voice" ] && WITH_VOICE=true
done

echo "=== Helium Shorts Studio Laptop Setup ==="
if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "Installing ffmpeg..."
  if command -v brew >/dev/null 2>&1; then brew install ffmpeg;
  elif command -v apt-get >/dev/null 2>&1; then sudo apt-get update && sudo apt-get install -y ffmpeg; fi
fi

REPO_DIR="${SKILLS_REPO_DIR:-$HOME/claude-animation-skills}"
if [ ! -d "$REPO_DIR" ]; then
  git clone --depth 1 https://github.com/artemnovitckii/claude-animation-skills.git "$REPO_DIR"
else
  git -C "$REPO_DIR" pull --ff-only || true
fi

if [ "$WITH_VOICE" = true ]; then
  echo "Voice option requested: install kokoro-onnx / faster-whisper inside your Python venv as needed."
fi

echo "Done! Run 'npm start' inside shorts-studio to launch live phone + laptop sync."
