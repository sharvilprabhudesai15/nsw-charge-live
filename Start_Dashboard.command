#!/bin/zsh
set -eu
project_dir="${0:A:h}"
exec /bin/zsh "$project_dir/website/Start_Website.command"
