#!/bin/zsh
set -eu
EV_PROJECT_ROOT=${0:A:h}
cd "$EV_PROJECT_ROOT"
if [[ -n "${EV_PYTHON:-}" ]]; then
  EV_APP_PYTHON="$EV_PYTHON"
elif [[ -x /opt/anaconda3/bin/python ]]; then
  EV_APP_PYTHON=/opt/anaconda3/bin/python
else
  EV_APP_PYTHON=$(command -v python3)
fi
exec "$EV_APP_PYTHON" -m src.launch_terminals "$@"
