#!/bin/zsh
script_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
if ! command -v python3 >/dev/null 2>&1; then
  echo 'Python 3 is required. Use the Python installation used for the assignment.'
  read -r '?Press Return to close.'
  exit 1
fi
exec python3 "$script_dir/serve_dashboard.py"
