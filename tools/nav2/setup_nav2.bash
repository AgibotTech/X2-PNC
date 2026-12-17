#!/usr/bin/env bash
# Bash source only. local_setup avoids replaying colcon's recorded underlay chain.
_nav2_setup() {
    local here pnc sdk workspace dds fastdds key value candidate
    here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd) || return 1
    pnc=$(cd "$here/../.." && pwd) || return 1
    workspace=${NAV2_WORKSPACE:-$pnc/nav2_ws}
    # SDK overlay: explicit AIMDK_ROOT, else the embedded <sdk>/extra/pnc layout (no .git needed).
    sdk=
    if [[ -n ${AIMDK_ROOT-} ]]; then
        if [[ ! -d $AIMDK_ROOT/src/aimdk_msgs ]]; then
            printf 'Nav2: AIMDK_ROOT is not an SDK root: %s\n' "$AIMDK_ROOT" >&2
            return 1
        fi
        sdk=$(cd "$AIMDK_ROOT" && pwd) || return 1
    else
        candidate=$(cd "$pnc/../.." 2>/dev/null && pwd) || candidate=
        if [[ -n $candidate && -d $candidate/src/aimdk_msgs && \
              $(cd "$candidate/extra/pnc" 2>/dev/null && pwd -P) == "$(cd "$pnc" && pwd -P)" ]]; then
            sdk=$candidate
        fi
    fi
    dds=${FASTRTPS_DEFAULT_PROFILES_FILE-}
    fastdds=${FASTDDS_DEFAULT_PROFILES_FILE-}
    if [[ -z $dds && -z $fastdds ]]; then
        printf '%s\n' 'Nav2: export the manufacturer DDS profile explicitly first.' >&2
        return 1
    fi
    for value in "$dds" "$fastdds"; do
        if [[ -n $value && ! -r $value ]]; then
            printf 'Nav2: unreadable DDS profile %s\n' "$value" >&2
            return 1
        fi
    done
    if [[ ! -r $workspace/install/local_setup.bash ]]; then
        printf 'Nav2: missing build %s/install; run --build first\n' "$workspace" >&2
        return 1
    fi
    # Validate in an isolated child before touching the user's search paths.
    "$here/build_nav2.sh" --verify --workspace "$workspace" || return 1
    for key in AMENT_PREFIX_PATH CMAKE_PREFIX_PATH COLCON_PREFIX_PATH LD_LIBRARY_PATH PYTHONPATH ROS_PACKAGE_PATH; do
        unset "$key"
    done
    export LD_LIBRARY_PATH=/usr/local/lib:/usr/local/cuda/lib64:/host-libs
    source /opt/ros/humble/local_setup.bash || return 1
    source "$workspace/install/local_setup.bash" || return 1
    if [[ -n $sdk && -r $sdk/install/local_setup.bash ]]; then
        source "$sdk/install/local_setup.bash" || return 1
    fi
    if [[ -r $pnc/install/local_setup.bash ]]; then
        source "$pnc/install/local_setup.bash" || return 1
    fi
    if [[ -n $dds ]]; then export FASTRTPS_DEFAULT_PROFILES_FILE=$dds; else unset FASTRTPS_DEFAULT_PROFILES_FILE; fi
    if [[ -n $fastdds ]]; then export FASTDDS_DEFAULT_PROFILES_FILE=$fastdds; else unset FASTDDS_DEFAULT_PROFILES_FILE; fi
    "$here/verify_nav2.sh" --workspace "$workspace"
}
if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    printf '%s\n' 'Use: source <pnc>/tools/nav2/setup_nav2.bash (standalone PnC: export AIMDK_ROOT first)' >&2
    exit 1
fi
_nav2_setup
_nav2_status=$?
unset -f _nav2_setup
return "$_nav2_status"
