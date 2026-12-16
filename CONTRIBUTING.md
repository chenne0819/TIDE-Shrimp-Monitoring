# Contributing to TIDE

Start with the [code and test guide](web/docs/architecture.md) and [source and permission record](RIGHTS.md). Read [SECURITY.md](SECURITY.md) before reporting a sensitive issue.

## First change

1. Pick one observable behavior. For changes to the API, database or analysis output, describe how old recordings and conversations should behave.
2. Create a topic branch. Use small English commits. Keep broad file moves, formatting and behavior changes separate when possible.
3. Add a regression test with synthetic inputs. Keep recordings, database dumps, tokens, local paths and private weights out of commits and issue reports.
4. Run the relevant checks below. Include the commands and results in the pull request. Describe any remaining gaps.

## Local checks

Use the [backend setup](web/backend/README.md) with Python 3.12, the [tracking setup](tracking/README.md) with Python 3.14 and [web setup](web/README.md) with Node.js 22. Each command assumes the corresponding environment is active.

| Working directory | Change | Commands |
| --- | --- | --- |
| `web/backend` | API, worker or project tooling | `ruff check app migrations scripts tests ../scripts` and `python -m pytest -q --ignore=tests/integration` |
| `web/backend` | Database, queue ownership, media or migrations | Use a [dedicated PostgreSQL test database](web/backend/README.md#postgresql-integration-tests) and run `python -m pytest -q tests/integration` |
| `web/frontend` | Web interface | `npm ci`, `npm test`, `npm run typecheck`, `npm run lint` and `npm run build` |
| `web/frontend` | Login, browser state, uploads or playback | `npx playwright install chromium` once, then `npm run test:e2e` |
| `tracking` | Tracking code or exports | `ruff check .` and `python -m pytest -q` |

For response changes, regenerate the TypeScript schema with `npm run gen:api-types` in `web/frontend` and check it with `npm run check:api-types`. Keep the generated file in the change. For analyzer exports, exercise both the writer and the worker reader. For any new backend package, check the root Docker build allowlist.

## Review

Explain the user-visible effect and how to reproduce it. Use synthetic screenshots for UI changes. Describe the migration and recovery path for stored data changes. For dependency updates, check the manifest and lock together, including the CPU tracking environment. Record the source and applicable terms of any new third-party material.
