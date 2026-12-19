#!/bin/zsh
cd "${0:A:h}"
export LC_ALL=en_US.UTF-8
export PATH="/opt/local/bin:/usr/local/bin:$HOME/.local/bin:$PATH"
if [[ ! -x .runtime/bin/python ]]; then
  uv venv --python 3.11 .runtime && uv pip install --python .runtime/bin/python -r requirements.txt || exit 1
fi
exec .runtime/bin/python main.py "$@"
