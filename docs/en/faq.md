# open_pnc FAQ

[简体中文](../cn/faq.md) · [Repository home](../../README.md) · [Getting started](getting-started.md)

## Contents

1. [The image build fails](#1-the-image-build-fails)
2. [The DDS profile is missing or unreadable](#2-the-dds-profile-is-missing-or-unreadable)
3. [The SDK or aimdk_msgs cannot be found](#3-the-sdk-or-aimdk_msgs-cannot-be-found)
4. [Nav2 build directories already exist or artifact verification fails](#4-nav2-build-directories-already-exist-or-artifact-verification-fails)
5. [Environment setup reports an unbound variable or resolves the wrong package path](#5-environment-setup-reports-an-unbound-variable-or-resolves-the-wrong-package-path)

## 1. The image build fails

- **Base image not found**: As `agi` on the PC2 host, run `podman image exists localhost/agi/aimdk-dev:dev` and check its exit status. The build script uses `--pull=never`, so it does not automatically pull the base image.
- **`runc create failed: invalid mount ... filesystem-specific options`**: If you see this mount error with an older rootless Podman/runc setup, try `BUILDAH_ISOLATION=chroot bash container/build_image.sh` from the repository root on the host. This changes isolation for that build only.
- **The compilation reports a missing `...numpy/core/include`**: The manufacturer ROS CMake configuration expects a different NumPy path than apt uses. The current `Containerfile` creates a symlink and checks the target directory. Make sure your image was built with the current `Containerfile`. If it is stale, rebuild the image and recreate the container.

## 2. The DDS profile is missing or unreadable

If `run.sh` warns that `DDS discovery uses defaults`, the container can still start. When the standard profile is unreadable, the script only tries to pass through an existing host `FASTRTPS_DEFAULT_PROFILES_FILE` value; it does not add a mount for the file it names. Without an explicit, readable manufacturer profile inside the container, compilation may finish on a first build before verification fails. When reusing an existing underlay, environment setup fails instead.

First check that `/home/agi/.aima/env/super_client.xml` exists on the PC2 host and is readable by `agi`. Restore the matching manufacturer profile, recreate the container, and confirm inside it that `/etc/ros_dds_configuration.xml` is readable and `FASTRTPS_DEFAULT_PROFILES_FILE` points to it. If you see `Nav2: unreadable DDS profile`, check that the reported path is readable inside the container. The script checks every nonempty value of `FASTRTPS_DEFAULT_PROFILES_FILE` and `FASTDDS_DEFAULT_PROFILES_FILE`; passing a host path does not mount the file.

## 3. The SDK or aimdk_msgs cannot be found

`Nav2: AIMDK_ROOT is not an SDK root` means that path does not contain `src/aimdk_msgs`. Make sure `/home/agi/aimdk/src/aimdk_msgs` is visible inside the container; `run.sh` only mounts directories that exist on the host. `build.sh` defaults `AIMDK_ROOT` to `/home/agi/aimdk`, but to use the project in your shell, follow the [environment setup steps](getting-started.md#5-load-and-check-the-runtime-environment). `standalone PnC: export AIMDK_ROOT first` is part of the usage message shown when the setup script is executed directly, not a diagnosis of a missing SDK.

If the source is visible but `aimdk_msgs` still cannot be found, check whether the matching SDK has been built and has generated `/home/agi/aimdk/install/local_setup.bash`. After loading the environment, use `ros2 pkg prefix aimdk_msgs` to check package resolution. The PnC build script does not build the SDK for you.

## 4. Nav2 build directories already exist or artifact verification fails

If `nav2_ws/install/local_setup.bash` is readable, `build.sh` attempts to reuse the underlay, but it still has to pass verification. If that file is missing and a rebuild reports `Refusing existing .../nav2_ws/build` (or `log` or `install`), those directories may contain old or partial outputs. Their presence does not mean a build succeeded.

Start with the error message and `nav2_ws/log`. If the only problem is the DDS profile, fix it and retry without cleaning build outputs. A firmware fingerprint or checksum mismatch warrants checking the artifacts against the current environment. If a rebuild is necessary, back up logs and any outputs you need to keep. Move the replaceable `nav2_ws/build`, `nav2_ws/install`, and `nav2_ws/log` directories out of the build path, leaving `nav2_ws/src` intact. Do not bypass the checks with apt Nav2 binaries: they do not match the manufacturer Fast-CDR ABI or include this project's overrides.

## 5. Environment setup reports an unbound variable or resolves the wrong package path

- **`AMENT_TRACE_SETUP_FILES: unbound variable`**: ROS 2 setup scripts do not work with `set -u` enabled. Use a container Bash with that option off, then follow the [environment setup steps](getting-started.md#5-load-and-check-the-runtime-environment). `build.sh` already handles this internally.
- **`Package fallback/overlay override forbidden` or an unexpected package path**: Start a fresh container Bash and load the environment as shown in the getting-started guide. Do not mix in another ROS or Nav2 workspace. Reloading the Nav2 underlay clears prior overlay search paths, so reload the overrides and PnC workspace in order. Use the package prefix checks in the getting-started guide to confirm which installations are active.
