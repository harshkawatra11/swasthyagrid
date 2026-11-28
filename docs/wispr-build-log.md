# Build for Bharat build log (Agent DEV, 28 Nov 2026)

Branch `wispr/build`, cut from `release/v2` (a82b6af). Nothing is committed or pushed.

## DEV-0 deployment targets (read-only checks)

| Target | Finding |
|---|---|
| Repo | `harshkawatra11/SwasthyaGrid-HealthTech`, PUBLIC, default branch `master`, only `master` on origin |
| Production frontend | `swasthyagrid.vercel.app`, Git-connected, deployed by vercel[bot] from the team `harsh-s-vercel-team`, project `swasthyagrid` |
| Vercel CLI | Logged in as `gursimrannkaurr` (team `gursimrannkaurr04`). Its `swasthyagrid` project is a different one (alias `swasthyagrid-liart.vercel.app`) |
| Production backend | The live frontend calls `https://swasthyagrid-api-931659549341.us-central1.run.app` (project `swasthyagrid-prod-v2`, service `swasthyagrid-api`, us-central1) |
| Backend health | HTTP 503. Billing is disabled on `swasthyagrid-prod-v2` (billing account closed). Older `swasthyagrid-api` services in `swasthyagrid-ai-54886` and `swasthya-ai-2026` return 500 and have billing disabled too |

## DEV-1 port

- Trees `6a13730^{tree}` and `a82b6af^{tree}` both `4b3d2bcf9bb6f445e852198d165f151992dbc4e7`.
- `gnani-src/main` = bd45446. `git apply --index` of `6a13730..gnani-src/main`: 153 files, +4126 / -5356.
- `git diff --cached --quiet gnani-src/main` exit 0 (index equal to Gnani main).
- `facilities`, `map`, `supply/planning`, `supply/warehouses` pages gone; redirects present in `next.config.ts`; nav had the 13 Gnani entries.
- The local `.gitignore` edit was stashed, popped with a conflict against Gnani's `.gitignore`, resolved by keeping both sets of lines; the local lines are unstaged. The older stash `feat/ui-5` was not touched.
- A remote `gnani-src` (fetch source) was added to MASTER.

## DEV-1b chronic basket

- Patch from the Gnani working tree applied cleanly (18 files with the copied test, +1811 / -16).
- Each of the five medicines found in all five checked files (catalog, tools/v2.py, derive.ts, cargo.ts, medicines.json).
- `pytest tests/test_chronic_basket.py tests/test_logistics_catalog.py tests/test_logistics_seed.py`: 23 passed.
- Seeds did not need regeneration. Catalogue now holds 12 medicines (7 tracer, 5 chronic).
- Gnani `status --short`, branch and HEAD identical before and after (0 differences).

## DEV-2 to DEV-4 (code written)

- Master URLs and names substituted (README, env example, deploy.sh, setup_secrets.sh, layout.tsx).
- Sarvam STT and TTS restored; `app/voice/providers.py` (speech chain); Sarvam added third in the LLM router.
- `app/register/` and `api/v1/register.py`; register mode on `/ws/voice`; frontend `/register` route, 14th nav entry.
- Backend after these changes: `ruff check .` clean, `pytest -q --cov=app`: 451 passed (Python 3.14.5 venv).
- Rule parser: 14 of 14 utterance cases pass.

## Local CI and counts (28 Nov)

- Frontend `npm run build`: passed, 23 static pages, `/register` in the route table. `typecheck` exit 0, `lint` exit 0.
- `typecheck` first failed on a stale `.next/types` from before the port; it passed after a rebuild.
- First full `vitest run`: 276 passed, 2 failed at about 5 s each (default timeout, machine under load). The two files alone: 29 passed.
- Counts: `new_lines` 1708 (backend/app/register, the register route, voice/providers.py, tests in the route folder included);
  all work after the two ports: 49 files, +3708 / -146; whole branch against release/v2: 189 files, +9405 / -5278.
- Navigable screens 14, detail screens 3, medicines 12.

## DEV-5 Docker

- BLOCKED: Docker is not installed (`C:\Program Files\Docker` is empty, no `docker` on PATH, no WSL distro listed).
  `docker compose up` has never been run. The Dockerfiles and compose file are untested.
- Substitute check below: clean copy of tracked plus new files (690 files, only `*.example` env files).

## DEV-6

- Work staged; commit groups in `docs/wispr-commit-groups.md`. No commit, no push.

## Final local CI (after two register fixes)

- Backend, Python 3.14 venv: ruff clean, 452 passed. Python 3.12 (the CI version): 452 passed.
- Frontend: typecheck 0, lint 0, vitest 31 files / 278 tests passed, `npm run build` passed.
- Fixed during review: a draft discarded on screen could still be saved by a later spoken "haan"; the register page could
  re-apply a stale draft or result from the socket state.
- `test_interruption_mid_answer` failed on Python 3.12 on the pure Gnani port tree too (a timing race in the test). The test
  now waits until the sentence reaches TTS. The session code is unchanged for it.
- `vitest.config.mts` testTimeout raised to 15 s (a full-page jsdom test crossed 5 s on a loaded machine).

## Keyless check without Docker (clean copy, no .env, no ignored files)

Fresh Python 3.12 venv from requirements.txt; fresh `npm ci` and `npm run build` with the compose build args.

- `GET /` on :3000: 200, "SwasthyaGrid" found 8 times. `/command`, `/voice`, `/register`: 200.
- `GET :8000/health`: 200 `{"status":"ok"}`.
- `/api/v1/register/status`: `{"speech":[],"llm":[],"parser":"rules"}`.
- Draft "Paracetamol 120 received 30 issued" (kota_phc_4): parser rules, before 0, after 90; commit succeeded.
- NOT verified: `docker compose up` itself, and the on-screen "Speech key not set" text in a real browser (headless
  Chrome returned an empty dump).

## Deploys (requested, both BLOCKED, nothing deployed)

- Backend: billing is disabled on `swasthyagrid-prod-v2`, so Cloud Build, Secret Manager and a new revision are
  unavailable. Health returned 503 and later 500. No billing account was linked or changed. No secrets were created.
- Frontend: the CLI account (`gursimrannkaurr`) has no access to `harsh-s-vercel-team`, which owns
  `swasthyagrid.vercel.app`. Nothing was deployed to the other `swasthyagrid` project. Live `/register` returns 404.
- To unblock: link an open billing account to `swasthyagrid-prod-v2`; run `vercel login` with the owning account (or push
  `master`, which Vercel builds automatically).
- Gnani folder: status, branch and HEAD identical at the end.
