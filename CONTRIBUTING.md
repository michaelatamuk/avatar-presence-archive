# Contributing

Small, typed, tested changes. Read the [plan](docs/plan.md) and [architecture](docs/architecture.md)
first; the engineering rules from the openJiuwen Works playbook apply here.

## Setup

```powershell
uv sync --extra dev --extra openjiuwen
uv run avatar doctor --strict
cd web; npm ci
```

Use the project `.venv` only. Clear `PYTHONPATH` if a second checkout shadows the pinned runtime.
Never commit secrets, `.env`, `.venv`, `node_modules`, archives or logs.

## Checks before a PR

```powershell
uv run ruff format --check src tests
uv run ruff check src tests
uv run mypy
uv run pytest -q
uv run python scripts/check_docs_links.py
uv run python scripts/check_wheel.py dist/*.whl     # after uv build --wheel

cd web
npm run typecheck
npm test
npm run build
npm run e2e
```

`npm run build` rewrites committed assets under `src/avatar/static/dist/`; commit them together with
the source change that produced them. CI fails when the built assets differ.

## Rules

- Conventional commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`, `ci:`); one slice per commit.
- Every public Python function is typed; `mypy --strict` covers `src/`. New dependencies need a reason.
- Protocol changes: update the JSON Schema, Python and TypeScript reducers, golden fixtures and
  `docs/protocol.md` in the same change. Breaking changes require protocol v2.
- Presence never gains approval/answer/execute controls, and official adapters never add moods or
  reactions to waiting, rejection, failure or cancellation by default.
- Untrusted text stays data: no dynamic `innerHTML`, no inline styles/scripts, no arbitrary URLs or
  skins. A CSP relaxation is a design change requiring explicit review.
- Tests must not need a live model. Scripted runs use the real openJiuwen runtime and are labelled as
  scripted; live tests are opt-in.
- Update docs and the decision log when a decision changes. Never edit shipped migrations/history
  silently.
- Screenshots in `docs/assets/screens/` must be real captures; regenerate with
  `AVATAR_CAPTURE=1 npm run e2e -- e2e/screenshots.spec.ts` after UI changes.
