# PodTeks.id

PodTeks is an Indonesian editorial portal that turns discovered YouTube podcast episodes into concise, source-linked summaries. Metadata retrieval, audio download, and Whisper transcription run locally on the VPS. Categories currently include Finance, Politik, Bisnis, Teknologi, and Entertainment. Production auto-publishes only after the structured summary passes validation; failed processing still requires retry recovery or manual intervention.

## Current status

The isolated stack is deployed at [https://podteks.id](https://podteks.id). The public shell, admin login, HTTPS, SEO endpoints, background services, backup/recovery checks, the approved YouTube ingestion/transcription smoke test, authenticated summary router, immediate Buffer X sharing, and private Telegram intake bot are live.

The first approved smoke-test episode has been reviewed and published at [Desa Mereka Hilang Ditelan Bumi](https://podteks.id/episode/desa-mereka-hilang-ditelan-bumi-IaNWK935srw/). Its transcript was generated with Whisper `small` on CPU and its summary was produced through the configured `hermes-main` router.

See [docs/execution-plan.md](docs/execution-plan.md) for audit evidence, architecture decisions, progress, and remaining work.

## Production layout

- Project directory: `/root/podteks`
- Production environment: `/root/podteks/.env.production` (mode `600`, ignored by Git)
- Public URL: `https://podteks.id`
- Admin URL: `https://podteks.id/admin/`
- Internal web bind: `127.0.0.1:8182`
- Compose project: `podteks`
- Dedicated volumes: `podteks-prod_*`
- Dedicated network: `podteks_private`

The existing VPS applications use separate containers, networks, and resources. PostgreSQL and Redis for PodTeks have no host port bindings. Do not reuse or modify `opencut-*` resources.

## Summary router configuration

The production environment contains the following non-secret settings:

```dotenv
SUMMARY_PROVIDER=openai_compatible
SUMMARY_ENDPOINT=https://router.bulan89.com/v1/chat/completions
SUMMARY_MODEL=hermes-main
SUMMARY_API_KEY=fill-in-the-protected-file
```

Edit only `/root/podteks/.env.production`. Never commit or paste the API key into chat or logs. After changing environment values, reload only the PodTeks application services:

```bash
cd /root/podteks
PODTEKS_ENV_FILE=.env.production docker compose --project-name podteks --env-file .env.production up -d web worker scheduler
```

The configured router has been verified from the VPS with an authenticated `/v1/models` request and a minimal JSON chat request returning HTTP 200.

## Telegram intake bot

The Telegram bot accepts a YouTube video link from an authorized user, responds with inline category buttons, then queues the selected episode. It uses long polling in its own `telegram-bot` Compose service, so no public webhook, Nginx route, or inbound firewall change is required.

Configure these values only in `/root/podteks/.env.production`:

```dotenv
TELEGRAM_BOT_ENABLED=true
TELEGRAM_BOT_TOKEN=fill-in-the-protected-file
TELEGRAM_ALLOWED_USER_IDS=123456789
```

`TELEGRAM_ALLOWED_USER_IDS` is a comma-separated allow-list of numeric Telegram user IDs. Leave it empty to deny all users. Obtain a bot token from BotFather and use a tool such as `@userinfobot` to identify an allowed user's numeric ID. Never commit or paste the token into chat or logs.

Start the dedicated service after reviewing the configuration and applying migrations:

```bash
cd /root/podteks
PODTEKS_ENV_FILE=.env.production docker compose --project-name podteks --env-file .env.production exec web python manage.py migrate
PODTEKS_ENV_FILE=.env.production docker compose --profile telegram --project-name podteks --env-file .env.production up -d telegram-bot
```

To submit an episode, send the bot a valid individual YouTube video URL, then tap one of the category buttons. The bot records the submission in the admin and queues the episode only after the category is selected.

## Local development

```bash
cd /root/podteks
cp .env.example .env
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
DJANGO_SECRET_KEY=local-development-only DJANGO_DEBUG=true .venv/bin/python manage.py migrate
DJANGO_SECRET_KEY=local-development-only DJANGO_DEBUG=true .venv/bin/python manage.py runserver
DJANGO_SECRET_KEY=local-development-only DJANGO_DEBUG=true .venv/bin/pytest -q
```

## Production

Production uses an isolated Compose project and the existing Nginx reverse proxy. Read [docs/operations.md](docs/operations.md) before operating the stack. Never expose PostgreSQL or Redis host ports and never modify another application resource as part of a PodTeks update.

Useful read-only checks:

```bash
cd /root/podteks
PODTEKS_ENV_FILE=.env.production docker compose --project-name podteks --env-file .env.production ps
PODTEKS_ENV_FILE=.env.production docker compose --project-name podteks --env-file .env.production exec web python manage.py check_production_config
curl -fsS https://podteks.id/health/
```

Build and reload only PodTeks:

```bash
PODTEKS_ENV_FILE=.env.production docker compose --project-name podteks --env-file .env.production build
PODTEKS_ENV_FILE=.env.production docker compose --project-name podteks --env-file .env.production up -d web worker scheduler
```

Before an approved model change, run `python manage.py check_transcription_model`. The model check may download into the dedicated model-cache volume.

## Editorial workflow

1. Log in at `/admin/`, or send an individual YouTube video link to the authorized Telegram bot.
2. In Telegram, choose the category shown by the bot; in admin, add an approved YouTube source or submit an individual video.
3. Choose the category. All configured categories follow the same automated pipeline.
4. Let the worker retrieve metadata, download temporary audio, transcribe, and generate a structured summary.
5. Review the transcript, summary, claims, timestamps, and source link when needed.
6. In production, valid structured summaries are auto-published. Failed or invalid items remain admin-visible and are not published.

The public site never publishes a full transcript. Temporary episode audio is removed after processing.

## Automation flow

Approved source URLs and active global discovery rules are polled by the scheduler every 15 minutes and placed on the Celery queue. The worker always prioritizes failed or stale episodes for automatic recovery, allowing up to 3 retries after the initial attempt; only after retries are exhausted does new discovery resume. Celery redelivery after a worker loss is guarded by the same attempt limit, so an episode cannot loop indefinitely. The active global rules search `podcast bisnis`, `podcast crypto`, `podcast ekonomi`, `podcast finansial`, and `podcast politik`; each accepts videos published in the last 7 days with at least 30 minutes of duration and queues up to 10 candidates per poll. The global target is 5 published episodes per local day, not 5 discovered candidates: terminal failed or rejected candidates free their slot so discovery continues during the 00.00–12.00 WIB processing window. The worker deduplicates YouTube video IDs, retrieves metadata, downloads bounded temporary audio, transcribes locally with Whisper, and sends the transcript to the configured OpenAI-compatible summary router. A validated summary is auto-published in production; failed or invalid results never publish automatically.

When recovery is active, discovery intentionally pauses until the failed/stale backlog is completed or marked `retry_exhausted`. This preserves the retry-first guarantee and prevents new content from entering while an older episode is silently stuck. Long episodes may therefore delay the next discovery cycle; monitor the worker and scheduler status from the production checks above.

## Backups and recovery

The backup/restore sanity check passed using an isolated temporary database, and a fresh local PostgreSQL checkpoint was verified on 2026-08-09. The backup script retains 14 days and writes mode-600 files under `/var/backups/podteks`. Off-server copying and a daily schedule remain separate operational tasks; review [docs/operations.md](docs/operations.md) before enabling them.

## Editorial and copyright defaults

PodTeks does not publish full transcripts. Public pages contain original summaries, source attribution, short attributed excerpts only when needed, and timestamp links to the original YouTube video. Auto-publishing applies to every configured category only after validation succeeds.
