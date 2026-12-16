# Source and permission record

TIDE has no project-wide license grant. This inventory is for attribution and review. It does not grant permission to use or redistribute any component. See [GitHub's guide to repository licensing](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository).

## Scope of the review

The two pinned upstream trees below had no standalone license file in the reviewed revision. A file search cannot establish whether separate terms or permissions exist.

| Material | Evidence | Still to confirm |
| --- | --- | --- |
| Tracking, detection and sex classification, including inherited files and adaptations under `tracking/` | [Shrimp-Male-Yolo-Tracking at 5662c81](https://github.com/NxBLANKxN/Shrimp-Male-Yolo-Tracking/tree/5662c81ba1ad86b04cbc0bfe6206df1599dbc36a), [archived README](tracking/docs/README-original.md) and retained Git history | Permission for source changes, distribution and any inherited LFS files. Check file-level notices separately. |
| Water and biometric monitoring adaptations | [ShrimpVisionRT at dd87698](https://github.com/chenne0819/ShrimpVisionRT/tree/dd876980b83e42986b54c1ebeb52017c0728f113), [integration history](tracking/docs/monitoring-integration.md) | Identify applicable upstream terms and the scope of any written permission. |
| Web application, original integration work, tests, documentation and automation | [Web introduction](https://github.com/chenne0819/TIDE-Shrimp-Monitoring/commit/c71035cec1337a9232e94fe159f31bcaf6155bd1), individual commits and file history | Identify the rights holders and separate original contributions from upstream adaptations before choosing terms. |
| Homepage illustrations, screenshots, fonts and icons | [Visual asset record](web/docs/assets.md), [frontend dependencies](web/frontend/package.json) | Check the usage terms and required notices for each asset before including it in a distribution. |
| Existing checkpoints and future external assets | [Asset inventory](tracking/model/assets-manifest.json), [regression provenance](tracking/model/biometrics/provenance.json) | Record permission separately per asset. Hashes document identity only. Private recordings and training data stay outside the repository. |
| Third-party packages, browser binaries, base images and bundled tools | [Tracking dependencies](tracking/requirements.txt), [API lock](web/backend/requirements-lock.txt), [frontend lock](web/frontend/package-lock.json) and Dockerfiles | Check the exact versions and the notices required for a source archive or container image, including transitive dependencies. |

## Before a distribution

1. Record the affected paths, exact revision or digest, rights holder and permission scope. Keep confidential agreements outside Git.
2. Resolve open questions for the material being distributed. Omit material that cannot be cleared. Retain existing authorship, notices and attribution.
3. Review the actual archive or image contents against the inventory. Document any additional permissions and exclusions alongside the relevant components.

Report an attribution issue with the path and upstream reference. Keep personal details and private correspondence out of public issues.
