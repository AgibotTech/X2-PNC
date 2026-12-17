#!/usr/bin/env bash
# Inspect the FINAL user environment, not a cleaned environment; no ROS graph traffic.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
exec /usr/bin/python3 -I "$here/nav2.py" --verify "$@"
