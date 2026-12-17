#!/usr/bin/env bash
# Build the PnC dependency image. Run as agi on the robot, from the repository root
# or any directory; the script resolves its own paths.
set -euo pipefail

HOST_ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
IMAGE=${IMAGE:-localhost/agi/open-pnc:v1}

test "$(id -un)" = agi || { echo "Run as agi" >&2; exit 1; }

cd "$HOST_ROOT"
podman build --pull=never \
    -f container/Containerfile \
    -t "$IMAGE" .
