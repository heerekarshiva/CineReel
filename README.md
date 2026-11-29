# CineReel – Instagram AI Movie Identification Bot

Identifies movies from screenshots (now), video clips (Phase 3) and Instagram DMs (Phase 5/6),
using existing AI + TMDB APIs. No custom model training.

## Status

| Phase | Scope | State |
|---|---|---|
| 1 | DB schema + atomic daily usage limit (IST) | done |
| 2 | Image/dialogue identification + TMDB verification | done |
| 3 | FFmpeg video frames + audio transcription | stubs only |
| 4 | Expanded TMDB search/verification | basic version already used by Phase 2 |
| 5–6 | Instagram webhook + replies | stubs only |
| 7 | Dashboard + user auth | not started (`frontend/` is empty) |
| 8 | Deployment docs | not started |

## Setup (Phases 1–2)

```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env        # then fill in values
flask --app app run --port 5000
```

Required now: `DATABASE_URL` (Neon; falls back to local SQLite if unset), `TMDB_API_KEY`,
`AI_API_KEY`, `AI_MODEL` (any vision-capable model for the chosen provider), `ADMIN_API_KEY`.
Tables are created automatically on startup (MVP); adopt Alembic before changing the schema in production.

## Testing

```bash
cd backend && pytest -v
```

Manual end-to-end test:

```bash
curl -X POST http://localhost:5000/api/identify \
  -H "X-Admin-Key: $ADMIN_API_KEY" -H "Idempotency-Key: demo-1" \
  -F sender_id=tester -F image=@scene.jpg -F "dialogue=optional line from the scene"

curl -H "X-Admin-Key: $ADMIN_API_KEY" http://localhost:5000/api/usage/tester
```
The third valid call on the same IST day returns HTTP 429 with the limit message.

## Daily limit: counting policy

- Window: calendar day in `Asia/Kolkata`; resets at 00:00 IST.
- A search is counted when a **valid** attempt starts (input validated, quota available), *before* the AI is called.
- Failed/uncertain/error results still count (they cost API calls). Change in `usage_service` if you prefer refunds.
- Empty, unsupported or invalid inputs are rejected before counting.
- Retries with the same event ID (`Idempotency-Key` now, Meta message ID in Phase 5) never count twice.
- Concurrency: a single `INSERT … ON CONFLICT DO UPDATE … WHERE search_count < limit`; the DB row lock stops
  parallel requests exceeding the limit.
- Pro plan: `plan='pro'`, `subscription_status='active'` and an unexpired date raises the limit (`PRO_DAILY_LIMIT`).

## Architecture notes

- `services/movie_identifier.py` is channel-agnostic: JPEG bytes + text in, result out. Instagram, video and
  web uploads all feed it the same way.
- `services/ai_provider.py`: add a class to `PROVIDERS` and set `AI_PROVIDER` to swap providers.
- Movie facts (title, year, cast, poster) come only from TMDB. TMDB IDs suggested by the AI that were not in the
  candidate list are discarded.
- The vision prompt forbids identifying real people from faces; it relies on scenes, text, costumes and dialogue.
- Images are verified by content, size/pixel limited, metadata-stripped and re-encoded in memory; nothing is
  written to disk. Phase 3 will use secure temp dirs for video.

## Limitations

- Confidence is the model's rough estimate, not a calibrated probability.
- Accuracy depends on the chosen vision model; dark or generic scenes often return "uncertain".
- `/api/*` dev endpoints use a shared admin key; real user auth arrives with the dashboard (Phase 7).
- Rate limiter uses in-memory storage; set `RATELIMIT_STORAGE_URI` to Redis for multi-worker deployments.
- Instagram reel links generally can't be downloaded via the API; Phase 5 will reply asking for an upload.
- Tests run on SQLite and do not stress true parallel requests; the guarantee relies on Postgres semantics.
- Not yet verified against live TMDB/AI APIs in this build environment (no keys); unit tests use test doubles.

## Phases 5–6: Instagram bot

Endpoint: `GET/POST /webhook/instagram` (verification + messages). Signatures (`X-Hub-Signature-256`) are verified
with `META_APP_SECRET`; retries are deduplicated by Instagram message ID; replies are sent in a background thread.

**Meta setup**
1. developers.facebook.com → your app → add **Instagram** product → *API setup with Instagram login*.
2. Add your Instagram Professional account (cinereel._) and generate an access token. Use that token as
   `META_ACCESS_TOKEN` (tokens starting `IG…` use graph.instagram.com; `EAA…` tokens use graph.facebook.com).
3. Webhooks → Callback URL `https://<your-render-url>/webhook/instagram`, Verify token = `WEBHOOK_VERIFY_TOKEN`.
4. Subscribe the account to the **messages** field.
5. Permissions: `instagram_business_basic`, `instagram_business_manage_messages`.
6. In development mode only app roles (admins/developers/testers) can message the bot. Public use requires
   Meta App Review + Business Verification, and a public Privacy Policy URL.

**Behaviour:** screenshot → identify; dialogue text (4+ words) → identify; short text → welcome;
Instagram links / shared reels → "can't access, please upload"; videos → asks for screenshot/dialogue until Phase 3.
Only images from Meta CDN hosts are fetched. Invalid/unsupported input never counts toward the daily limit.

**Groq:** set `AI_PROVIDER=groq` and `AI_MODEL` to a vision-capable Groq model.

**Limitations:** Instagram only allows replies within 24h of the user's last message. Reel video is not
retrievable via the API. Background threads are lost if the process restarts mid-request (the user can resend).
