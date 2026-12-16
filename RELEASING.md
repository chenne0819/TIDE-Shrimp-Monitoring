# Preparing a release

The API version lives in [the backend package](web/backend/app/__init__.py). The frontend manifest and its lockfile must match. Use numeric `MAJOR.MINOR.PATCH` versions. The current value identifies the development build. A value in the source tree alone does not indicate a published release.

1. Review [source permissions](RIGHTS.md), migrations and backup requirements. Include the database and its matching storage snapshot in the recovery plan.
2. Update `__version__`. From `web/frontend`, run `npm version X.Y.Z --no-git-tag-version` when the package version changes. Review both npm files.
3. Move the applicable [Unreleased notes](CHANGELOG.md) under `## [X.Y.Z] - YYYY-MM-DD`, immediately after `## Unreleased`. Include any actions operators need to take.
4. From the root, run `python web/scripts/release.py` and `python web/scripts/release.py --tag vX.Y.Z`. The latter prints the exact draft content and fails on missing or mismatched notes.
5. Review the changes through a pull request. Verify CI, the CPU stack smoke test and the current deployment backup. An authorized maintainer can then push a matching annotated tag from the reviewed commit.
6. The tag workflow waits for the tests and CPU stack before creating a **draft**. Check the source archive, attribution, recovery notes and deployment instructions before manually publishing. A failed run should be investigated before retrying. Keep existing tags immutable.

For a rollback, stop intake and workers, preserve the failed deployment for diagnosis and return to the previous verified image or tag. When a migration is incompatible, restore the paired database and storage snapshots into an isolated deployment and check recording and download consistency before switching traffic.
