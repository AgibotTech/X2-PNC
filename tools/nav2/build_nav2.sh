#!/usr/bin/env bash
# Run in a child with no inherited ROS/workspace search paths. DDS is intentional.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
keep=(HOME USER LOGNAME TERM LANG LC_ALL ROS_DOMAIN_ID RMW_IMPLEMENTATION
      FASTRTPS_DEFAULT_PROFILES_FILE FASTDDS_DEFAULT_PROFILES_FILE
      ROS_DISCOVERY_SERVER ROS_LOCALHOST_ONLY RMW_FASTRTPS_USE_QOS_FROM_XML NAV2_WORKSPACE)
clean=(env -i PATH=/usr/bin:/bin PYTHONNOUSERSITE=1 GIT_OPTIONAL_LOCKS=0
       LD_LIBRARY_PATH=/usr/local/lib:/usr/local/cuda/lib64:/host-libs)
for key in "${keep[@]}"; do
    if [[ -v $key ]]; then clean+=("$key=${!key}"); fi
done
exec "${clean[@]}" bash --noprofile --norc -c '
    set -e
    case "$2" in
        --prepare|--help) ;;
        *) if [[ -r /opt/ros/humble/local_setup.bash ]]; then
               source /opt/ros/humble/local_setup.bash
           fi ;;
    esac
    case "$2" in
        --verify)
            # Same precedence as nav2.py: --workspace > NAV2_WORKSPACE > <PnC root>/nav2_ws
            workspace=${NAV2_WORKSPACE:-$(cd "$1/../.." && pwd)/nav2_ws}
            previous=
            for argument in "${@:2}"; do
                if [[ $previous == --workspace ]]; then workspace=$argument; fi
                if [[ $argument == --workspace=* ]]; then workspace=${argument#--workspace=}; fi
                previous=$argument
            done
            if [[ -r $workspace/install/local_setup.bash ]]; then
                source "$workspace/install/local_setup.bash"
            fi ;;
    esac
    exec /usr/bin/python3 -I "$1/nav2.py" "${@:2}"
' nav2 "$here" "$@"
