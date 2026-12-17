#!/usr/bin/env bash
# Build Nav2, the four override packages and the PnC bridge. Run inside the container.
set -euo pipefail

HOST_ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$HOST_ROOT"

if ! command -v colcon >/dev/null 2>&1; then
    echo "Run this inside the container:" >&2
    echo "  bash container/run.sh && podman exec -it open-pnc bash" >&2
    exit 1
fi

JOBS="${JOBS:-4}"
export AIMDK_ROOT="${AIMDK_ROOT:-/home/agi/aimdk}"
export MAKEFLAGS="-j${JOBS}"
export CMAKE_BUILD_PARALLEL_LEVEL="${JOBS}"
export OPENBLAS_NUM_THREADS=1

NAV2_WS="$HOST_ROOT/nav2_ws"
NAV2_OVERLAY="$HOST_ROOT/nav2_overrides_ws"

if [[ -r $NAV2_WS/install/local_setup.bash ]]; then
    echo "[1/3] Reusing existing Nav2 build in $NAV2_WS"
else
    echo "[1/3] Nav2 1.1.18 (17 packages, -j${JOBS})"
    ./tools/nav2/build_nav2.sh --build --jobs 2
fi

echo "[2/3] Loading Nav2 environment"
# ROS setup scripts reference unset variables; relax nounset while sourcing.
set +u
source tools/nav2/setup_nav2.bash
set -u

echo "[3/3] Override packages and open_pnc_bringup"
python3 src/open_pnc_bringup/tools/build_nav2_overrides.py --workspace "$NAV2_OVERLAY"

# colcon and the ROS setup scripts are not nounset-safe, so build in a child bash.
bash --noprofile --norc -c '
set -eo pipefail
source "$1"
cd "$2"
exec colcon build --base-paths src --packages-select open_pnc_bringup --merge-install \
    --parallel-workers 2 --cmake-args -DCMAKE_BUILD_TYPE=Release
' pnc-step3 "$NAV2_OVERLAY/install/local_setup.bash" "$HOST_ROOT"

echo "Done. Load the environment with:"
echo "  source tools/nav2/setup_nav2.bash"
echo "  source nav2_overrides_ws/install/local_setup.bash"
echo "  source install/local_setup.bash"
