# PodTeks execution plan

Updated: 2026-08-09

## Phase 0: read-only audit

- [x] Read the complete implementation brief in `plan.md`.
- [x] Check repository state and applicable `AGENTS.md` files.
- [x] Inspect OS, CPU, memory, swap, storage, GPU, and installed tooling.
- [x] Inspect active services, listeners, Docker resources, Nginx, certificates, firewall, and DNS.
- [x] Check outbound HTTPS connectivity.

### Audit evidence

- Ubuntu 24.04.4 LTS, x86_64, kernel 6.8.0-134-generic.
- 6 CPU cores. 11 GiB RAM, approximately 4 GiB available at audit time. No swap configured.
- 145 GiB root disk, 62 GiB free, 58% used.
- No NVIDIA GPU or `nvidia-smi` available.
- Python 3.12.3, Docker 29.6.1, Compose v5.2.0, Git 2.43.0, FFmpeg 6.1.1, Node 22.23.1, Nginx 1.24.0, PHP 8.3-FPM, and Certbot 2.9.0 are available.
- Nginx and PHP-FPM are active. Existing sites include LandingClick, Zaplink, Trading Zaplink, Hermes Workspace, and blocked Contanbo. Nginx owns ports 80 and 443.
- Existing application services include `biolink-queue.service`, `hermes-gateway.service`, and `tradingbot-kucoin.service`.
- Existing Docker containers `opencut-db` and `opencut-redis` are running on the default bridge network and publish host ports 5432 and 6379. They are out of scope and will not be changed.
- Existing firewall rules are not a default UFW profile. INPUT defaults to ACCEPT with SSH country filtering and a blocked address; Docker FORWARD defaults to DROP. No firewall change is authorized.
- Nginx syntax currently passes but reports pre-existing protocol-option and `tautan.live` server-name warnings. PodTeks must not worsen or mask these warnings.
- Let's Encrypt Certbot timer is enabled and active. No PodTeks certificate exists.
- `podteks.id` and `www.podteks.id` resolve to Cloudflare addresses, indicating proxying. `podteks.com` also resolves through Cloudflare. The origin IP is 154.26.129.114.
- Direct origin requests for `podteks.id` and `www.podteks.id` currently return Nginx 403 because no PodTeks server block exists.
- Outbound HTTPS to PyPI, GitHub, YouTube, and Hugging Face succeeded during the audit.
- `/root/podteks` was a new directory containing only the read-only brief and was not a Git repository.

## Phase 1: decisions before implementation

### Selected deployment approach

Use a dedicated Docker Compose project under `/root/podteks` with a unique project name and a private application network. PostgreSQL, Redis, worker, scheduler, and web are isolated from the existing `opencut-*` containers. Only the web container binds to `127.0.0.1:8182`, reserved for PodTeks and not currently listening. Existing Nginx will be extended with a separately backed-up PodTeks site file after the app health check passes. Caddy will not be installed because Nginx already owns 80/443.

No host firewall, SSH, existing Docker resource, existing Nginx site, or existing certificate will be replaced.

### Capacity decision

Start with one Celery worker process and one processing task at a time. Benchmark multilingual `faster-whisper` small and medium candidates using CPU INT8 only after the application is runnable. The initial production candidate is `small` with CPU INT8; medium is opt-in only if the representative benchmark remains safe alongside the stack. Swap is not enabled by default because the audit reports 11 GiB RAM and the brief requires discussing that tradeoff first.

### Summarization decision

Use a provider-neutral interface and default to remote-provider configuration through environment variables. No provider or API key is assumed. Transcription and editorial review must remain functional when no summary provider is configured; such episodes receive an explicit admin-visible configuration state and cannot publish automatically.

### Current blockers requiring later user input

- DNS is proxied through Cloudflare. The origin can be configured locally, but final HTTPS verification requires the Cloudflare DNS record to point at 154.26.129.114 and the proxy/origin SSL mode to allow the certificate flow.
- Off-server backup destination and optional admin email are not yet configured.

## Phase 2 onward checklist

- [ ] Scaffold Django project, documentation, environment contract, and Compose services.
- [ ] Implement domain models, migrations, admin actions, and state machine.
- [ ] Implement safe YouTube ingestion, audio cleanup, transcription, summarization interface, and Celery jobs.
- [ ] Implement public Indonesian editorial pages, SEO endpoints, policies, and accessibility states.
- [ ] Add tests, linting, configuration checks, and opt-in smoke command.
- [ ] Build isolated images and run migrations/checks without touching existing services.
- [ ] Add and test a backed-up Nginx reverse-proxy site for `podteks.id`.
- [ ] Configure/verify certificate, DNS, health checks, backups, and restart recovery.
- [ ] Run user-approved smoke test and complete final security/diff review.

## Progress log

- 2026-08-08: Read `VPS.md` and complete PodTeks brief.
- 2026-08-08: Completed read-only VPS/repository audit. No production changes made.
- 2026-08-08: Selected isolated Compose plus Nginx integration approach.
- 2026-08-08: Scaffolded the Django/Celery application, models, admin workflow, public editorial templates, SEO endpoints, tests, and operations docs.
- 2026-08-08: Built isolated images and verified 13 automated tests, Ruff, Compose config, migrations, health checks, worker readiness, backup gzip validation, and restore into a temporary database.
- 2026-08-08: Deployed PodTeks Compose production services using dedicated `podteks-prod_*` volumes. PostgreSQL/Redis remain private and web binds only to `127.0.0.1:8182`.
- 2026-08-08: Added a separate Nginx PodTeks site block, issued a Let’s Encrypt certificate for `podteks.id` and `www.podteks.id`, verified canonical HTTPS redirects, live homepage, policy pages, feed, sitemap, robots, and admin login.
- 2026-08-08: Verified PodTeks certificate renewal with a targeted staging dry-run. Existing unrelated certificate dry-run was not waited on because Certbot applied a 400-second random delay to an older due certificate.
- 2026-08-09: Created the owner admin account `verdant` without printing its password. The supplied MALAKA video was ingested as a `politik` draft, downloaded successfully, transcribed in Indonesian with Whisper `small`/CPU `int8`, and later published after editorial review. Transcript output contains 520 segments and 30,292 characters; transcription took 1,819.49 seconds. Temporary episode audio was removed. The first public article is `desa-mereka-hilang-ditelan-bumi-IaNWK935srw`.
- 2026-08-09: Updated yt-dlp to 2026.7.4, added the missing requests runtime dependency, fixed PostgreSQL row locking for nullable relations, corrected metadata-only extraction and publication timestamp handling, and corrected the Celery beat task name.
- 2026-08-09: Configured the authenticated OpenAI-compatible summary router at `router.bulan89.com` with model `hermes-main`. `/v1/models` authenticated successfully and a minimal JSON chat request returned HTTP 200. The API key remains only in `.env.production`.
- 2026-08-09: Implemented summary-only retry for episodes with an existing transcript, made the provider parser tolerant of concatenated JSON responses, generated the first structured summary, corrected two editorial typos, and verified the published article endpoint with HTTP 200.
- 2026-08-09: Made the PodTeks backup script executable and created a fresh local PostgreSQL checkpoint. The gzip integrity check passed and the backup file is mode 600; off-server copy and scheduling remain intentionally disabled until their destination and retention policy are supplied.
- 2026-08-09: Added and deployed the active `Entertainment` category, including its migration and public navigation link. Production config, health endpoint, 15 tests, and Ruff lint remained green after the change.
- 2026-08-09: Added the global discovery-rule model and default `podcast Indonesia` rule. It filters to the last 7 days and a 30-minute minimum before queueing candidates; validated summaries are now eligible for production auto-publishing.
- 2026-08-10: Reduced automatic global discovery to a global maximum of 5 newly discovered episodes per local calendar day.
- 2026-08-10: Added automatic failed/stale episode recovery with up to 3 retries after the initial attempt. Discovery pauses while recovery is active; exhausted episodes are marked `retry_exhausted` so no item remains silently stuck.
- 2026-08-10: Enabled production auto-publishing for every configured category after summary schema, timestamp, grounding, and prompt-injection validation. Manual publish actions remain available for controlled intervention.
- 2026-08-10: Added a worker-side retry guard for Celery redelivery after `SIGKILL`, so attempts beyond the configured limit are finalized as `retry_exhausted` instead of looping indefinitely. Corrected the active discovery keyword typo from `podcast cryto` to `podcast crypto`.

## Current completion state

- [x] Code, documentation, isolated stack, Nginx integration, HTTPS, categories, SEO endpoints, backup/restore sanity check, and restart recovery are deployed and verified.
- [x] Create the owner’s admin account through the documented command.
- [x] Configure a summarization provider and validate its authenticated chat endpoint.
- [x] Run the user-approved end-to-end YouTube smoke test, including audio cleanup and transcription benchmark.
- [x] Generate, review, and publish one content item through the editorial gate; verify its public URL.
- [x] Create and verify a fresh local database backup checkpoint.
- [x] Record the measured Whisper benchmark; `small` CPU `int8` remains the initial production candidate pending thread tuning.
- [ ] Configure off-server backup copy and notification email if required.
