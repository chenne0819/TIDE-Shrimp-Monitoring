# Changelog

## Unreleased

### Added

- A guide to contribution, source permissions, private issue reporting and release preparation.
- Queue health reporting, optional structured timing events and a repeatable pipeline benchmark with a synthetic clip.
- Automated checks for release metadata and container startup.

### Changed

- Shared upload and inbox validation, isolated queue transactions and media processing, and grouped frontend code by feature.
- Generated assistant response types from OpenAPI and preserved historical charts.
- Added PostgreSQL concurrency and media tests, plus Chromium flows for both login modes.

### Fixed

- Reject incompatible or incomplete analysis exports while preserving valid empty results.
- Exclude invalid measurements independently from each average without discarding track IDs.
- Clear obsolete inbox error files after successful delivery.
