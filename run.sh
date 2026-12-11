#!/usr/bin/env sh
cd "$(dirname "$0")" || exit 1
export PYTHONUTF8=1
python3 -B setup/launch.py "$@"
status=$?
if [ "$status" -ne 0 ] && [ -t 0 ]; then
  printf 'PyQuadDir could not start. Check Python 3.11+ and logs/. Press Enter to close. '
  read -r acknowledgement
fi
exit "$status"
