# Reporting a security issue

For sensitive reports, use [Report a vulnerability](https://github.com/chenne0819/TIDE-Shrimp-Monitoring/security/advisories/new). If you cannot access the private channel, open a [contact request](https://github.com/chenne0819/TIDE-Shrimp-Monitoring/issues/new) with only the title “Private security contact requested”. Wait for a maintainer to arrange a private channel before sharing details.

In private, include the affected revision, deployment type, expected and observed behavior, and impact. Use synthetic data. Omit credentials, raw videos, personal information and complete environment files.

Maintainers should acknowledge the report privately, reproduce it in an isolated workspace, document the affected versions, test the fix and coordinate disclosure with the reporter. Review the current `main` branch first. This project has no published long-term support schedule.

## Deployment notes

The default setup is a local workspace. For a shared deployment, follow the [login and deployment guide](web/backend/README.md#optional-shared-workspace-login). Accounts share the same recordings and assistant history. Back up PostgreSQL and the matching storage volume before upgrades. Keep operator logs and backups private.
