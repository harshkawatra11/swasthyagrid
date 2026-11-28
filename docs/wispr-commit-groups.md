# Commit groups for branch `wispr/build` (for the orchestrator, after the user approves)

Nothing is committed or pushed. All changes below are staged. Run in PowerShell from the repo root.

Before any commit: `git config user.name`, `git config user.email`, `gh auth status`. Commit as the user only, with no trailer.

Never stage `.gitignore` (it carries local-only lines, unstaged), `demo-video/`, `.env`, `deploy.env.yaml`, or the two
internal notes `docs/wispr-build-log.md` and this file (they name accounts and cloud projects; the repo is public).

Groups 1 and 2 share files with later work, so they are committed from saved tree objects. `git read-tree` changes only
the index; the working files are not touched.

## 1. `feat: port the Gnani voice stack, Evon router and one-screen layouts`

```powershell
git read-tree 7ecee4b0b89855e48b83fc05e8262a797522b53b
git commit -m "feat: port the Gnani voice stack, Evon router and one-screen layouts"
```

153 files: exactly `git diff 6a13730 gnani-src/main` (verified equal to Gnani main).

## 2. `feat(data): add the chronic basket (amlodipine, telmisartan, metformin, glimepiride, atorvastatin)`

```powershell
git read-tree 052da798272a75acd1c5b1f85596f5ae6c93e102
git commit -m "feat(data): add the chronic basket (amlodipine, telmisartan, metformin, glimepiride, atorvastatin)"
```

18 files: the 17 files modified in the Gnani working tree plus `backend/tests/test_chronic_basket.py`.

## 3. `feat(voice): Sarvam fallback for speech and the LLM router`

```powershell
git add -- backend/app/voice/providers.py backend/app/voice/sarvam_stt.py backend/app/voice/sarvam_tts.py backend/app/voice/gnani_stt.py backend/app/voice/gnani_tts.py backend/app/voice/fillers.py backend/app/llm/client.py backend/app/llm/router.py backend/app/core/config.py backend/tests/conftest.py backend/tests/test_speech_chain.py backend/tests/test_llm.py frontend/src/components/command/titles.ts
git commit -m "feat(voice): Sarvam fallback for speech and the LLM router"
```

The session wiring for the speech chain is in `session.py`, which also holds register mode, so it goes in group 4.

## 4. `feat(register): voice stock register for PHC pharmacists`

```powershell
git add -- backend/app/register backend/app/api/v1/register.py backend/app/api/deps.py backend/app/api/v1/routes.py backend/app/api/v1/voice_ws.py backend/app/voice/session.py backend/app/logistics/service.py backend/tests/test_register_parser.py backend/tests/test_register_service.py backend/tests/test_voice_hardening.py backend/tests/test_voice_ws.py backend/tests/test_voice_session_v2.py "frontend/src/app/(dashboard)/register" frontend/src/components/voice/SpeechKeyNotice.tsx frontend/src/components/voice/VoicePage.tsx frontend/src/lib/voice/client.ts frontend/src/lib/voice/protocol.ts frontend/src/components/shell/nav-items.ts frontend/src/components/shell/shell.test.tsx
git commit -m "feat(register): voice stock register for PHC pharmacists"
```

## 5. `build: docker compose, env example, keyless start`

```powershell
git add -- docker-compose.yml .env.example backend/.env.example frontend/Dockerfile frontend/.dockerignore frontend/src/app/api/ask/route.ts frontend/vitest.config.mts
git commit -m "build: docker compose, env example, keyless start"
```

## 6. `docs: Build for Bharat README and master deployment URLs`

```powershell
git add -- README.md frontend/src/app/layout.tsx backend/deploy.env.yaml.example backend/scripts/deploy.sh backend/scripts/setup_secrets.sh
git commit -m "docs: Build for Bharat README and master deployment URLs"
git status --short   # expect only " M .gitignore" and the two untracked notes in docs/
```

## Push (after approval)

```powershell
git push -u origin wispr/build
git push origin wispr/build:master   # fast-forward only; never force
```

Pushing `master` makes Vercel build the production frontend (`swasthyagrid.vercel.app`, team `harsh-s-vercel-team`).
The local `gnani-src` remote was added only as a fetch source; `git remote remove gnani-src` drops it.
