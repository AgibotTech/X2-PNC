#!/usr/bin/env bash
# Create the rootless PnC development container. Run as the agi user.
set -euo pipefail

IMAGE=${IMAGE:-localhost/agi/open-pnc:v1}
NAME=${NAME:-open-pnc}
MEMORY_LIMIT=${MEMORY_LIMIT:-12g}
HOST_ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
APP_ROOT=$HOST_ROOT

test "$(id -un)" = agi
# Recreate the container so the current mount list always takes effect.
if podman container exists "$NAME"; then
    echo "Removing existing container: $NAME"
    podman rm -f "$NAME" >/dev/null
fi
podman image exists "$IMAGE" || {
    echo "Missing image: $IMAGE" >&2
    echo "Build it first: bash container/build_image.sh" >&2
    exit 1
}

MOUNTS=()
add_mount() {
    if [ -e "$1" ]; then
        MOUNTS+=(-v "$1:$2:${3:-ro}")
    fi
}

# Source is shared with the host so build output lands where the user expects.
add_mount "$HOST_ROOT" "$APP_ROOT" rw
add_mount /home/agi/aimdk /home/agi/aimdk rw
add_mount /home/agi/.aima/env/super_client.xml /etc/ros_dds_configuration.xml ro
add_mount /opt/ros /opt/ros ro
add_mount /usr/local/cuda /usr/local/cuda ro
add_mount /usr/lib/aarch64-linux-gnu/tegra /usr/lib/aarch64-linux-gnu/tegra ro
add_mount /usr/lib/aarch64-linux-gnu /host-libs/aarch64-linux-gnu ro
add_mount /dev /dev rslave

# Translate standard robot device groups into rootless container GIDs.
GROUPS_ARGS=()
GID_MAP=$(podman info --format '{{.Host.IDMappings.GIDMap}}')
for host_gid in 20 29 44 106 109 995 1000; do
    container_gid=$(
        printf '%s\n' "$GID_MAP" |
            grep -oE '\{[0-9]+ '"$host_gid"' [0-9]+\}' |
            head -1 |
            grep -oE '^\{[0-9]+' |
            tr -d '{' || true
    )
    if [ -n "$container_gid" ]; then
        GROUPS_ARGS+=(--group-add "$container_gid")
    fi
done

DDS_FILE=/etc/ros_dds_configuration.xml
if [ ! -r /home/agi/.aima/env/super_client.xml ]; then
    echo "WARNING: no /home/agi/.aima/env/super_client.xml; DDS discovery uses defaults" >&2
    DDS_FILE=${FASTRTPS_DEFAULT_PROFILES_FILE:-}
fi

podman run -d --name "$NAME" \
    --label org.agibot.module=open_pnc \
    --ipc=host --network=host --pid=host \
    --memory="$MEMORY_LIMIT" --memory-swap="$MEMORY_LIMIT" \
    "${GROUPS_ARGS[@]}" "${MOUNTS[@]}" \
    -e HOME=/home/agi \
    ${DDS_FILE:+-e FASTRTPS_DEFAULT_PROFILES_FILE=$DDS_FILE} \
    -e PATH=/opt/ros/humble/bin:/usr/local/cuda/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    -e LD_LIBRARY_PATH=/usr/local/lib:/usr/local/cuda/lib64:/usr/lib/aarch64-linux-gnu/tegra:/opt/ros/humble/lib:/host-libs/aarch64-linux-gnu \
    -w "$APP_ROOT" "$IMAGE"
