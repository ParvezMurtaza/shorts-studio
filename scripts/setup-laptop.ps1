param([switch]$Voice)
$ErrorActionPreference = "Stop"
Write-Host "=== Helium Shorts Studio Windows Setup ==="
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
  Write-Host "Installing ffmpeg via winget..."
  winget install Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
}
$repoDir = Join-Path $HOME "claude-animation-skills"
if (-not (Test-Path $repoDir)) {
  git clone --depth 1 https://github.com/artemnovitckii/claude-animation-skills.git $repoDir
} else {
  git -C $repoDir pull --ff-only
}
if ($Voice) {
  Write-Host "Voice option requested: install kokoro-onnx / faster-whisper in your Python venv."
}
Write-Host "Done! Run 'npm start' inside shorts-studio to launch live phone + laptop sync."
