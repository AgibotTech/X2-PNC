# Licenses and Authorization Scope

**English** | [简体中文](LICENSES-cn.md)

This file records the current licensing status of each part of open_pnc and the items still to be confirmed. It **does not grant a unified license for the whole module**, and it does not replace the original third-party license texts. Publishing the source or providing it free of charge is not the same as completing authorization; this module should not currently be labeled as a whole under Apache-2.0, MIT, or "open-source compliant".

## Original code and documentation

The copyright ownership and external authorization scope of the original bringup, bridge, launch configuration, tools, and documentation are still to be confirmed. The root [LICENSE](LICENSE) contains Mulan PSL v2 and an applicability statement, while the package metadata still declares no valid license. The rights holder needs to reconcile these records; this document does not select a license or change existing notices.

- The license fields in [open_pnc_bringup/package.xml](src/open_pnc_bringup/package.xml) and [setup.py](src/open_pnc_bringup/setup.py) are still `TODO: License declaration`, which is not a valid license name.
- This cleanup does not choose a license for the original parts and does not modify the existing package fields.
- Modifications to upstream code must still satisfy the upstream license conditions; they do not become exempt from the original license just because they are changes made in this project.

## Third-party sources kept in this repository

| Scope | Current license record | Text and source |
|---|---|---|
| `src/open_pnc_bringup/nav2_overrides/nav2_controller/` | Apache-2.0 | [License text](src/open_pnc_bringup/nav2_overrides/nav2_controller/LICENSE) |
| `src/open_pnc_bringup/nav2_overrides/nav2_regulated_pure_pursuit_controller/` | Apache-2.0 | [License text](src/open_pnc_bringup/nav2_overrides/nav2_regulated_pure_pursuit_controller/LICENSE) |
| `src/open_pnc_bringup/nav2_overrides/nav2_behaviors/` | Apache-2.0 | [License text](src/open_pnc_bringup/nav2_overrides/nav2_behaviors/LICENSE) |
| `src/open_pnc_bringup/nav2_overrides/nav2_lifecycle_manager/` | Apache-2.0 | [License text](src/open_pnc_bringup/nav2_overrides/nav2_lifecycle_manager/LICENSE) |

These four packages are based on Nav2 Humble 1.1.18. See the [override notes](src/open_pnc_bringup/nav2_overrides/README.md) for upstream sources, extended features, and isolated build methods. Keep each package's own LICENSE and source-file declarations; these Apache-2.0 texts **do not grant a license for other original files or for all runtime dependencies**.

## Build and runtime dependencies

See the [README](README.md) and the [pinned source manifest](tools/nav2/nav2.repos) for the versions and acquisition methods of the base Nav2, BehaviorTree.CPP, ROS 2, SDK, and dependencies such as Eigen, OpenCV, and Ruckig. These materials are dependency/source records, not proof of unified authorization.

- Dependencies obtained separately by the user are governed by the LICENSE, NOTICE, and other applicable terms of their actual versions.
- If you deliver an installed environment, image, or build artifacts separately, complete the licenses, copyright, NOTICE, modification notes, and other applicable materials **according to the actual contents**; attaching this file alone is not enough.
- This module can connect to external localization and perception services; such integration does not grant usage rights for the external module's models, code, or engines, nor does it lift their usage restrictions.

## Distribution and pre-publication checklist

- [ ] Confirm the rights holders, authorization scope, and actual licenses of the original code and documentation, then update the corresponding package fields.
- [ ] Verify the actual upstream versions and changes in use, keep the original copyright/license notices, and provide modification notes and NOTICE as required by the applicable terms.
- [ ] Review the actual combination, linking, and derivative relationships of the components; separate directories do not mean a license-compatibility review has been completed.
- [ ] Check that license materials are retained with the delivery for the source package, the ROS install output, and the image separately; a LICENSE in the source directory does not mean the install output carries it.
- [ ] If the full SDK is published, check that the license texts remain complete and unmodified after packaging and sanitization.

Original licenses, copyrights, and notices stay in their component directories and are not moved or deleted for visual consistency. The items above are release-preparation tasks for this project and do not change the rights already granted by third-party licenses.

GitHub may not automatically recognize the mixed licensing of this module as any single standard license; do not apply a third-party component's license to the whole module just to get automatic recognition.
