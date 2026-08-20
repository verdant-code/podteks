# PodTeks repository guidance

## Verified layout

- `config/`: Django settings, URLs, ASGI/WSGI, and Celery app.
- `podteks/`: editorial domain models, processing services, admin, and public views.
- `templates/`: server-rendered public and admin-adjacent templates.
- `static/`: versioned CSS and browser assets.
- `tests/`: unit and integration tests with mocked external services.
- `docs/`: execution plan, architecture, and operations runbook.
- `compose.yml`: isolated production service definition.

## Commands

- `python -m pytest`: run the test suite.
- `python manage.py check --deploy`: run Django deployment checks with production settings.
- `docker compose config`: validate Compose syntax.
- `docker compose --env-file .env.production up -d`: start the isolated stack after configuration is reviewed.
- `docker compose --env-file .env.production exec web python manage.py migrate`: apply migrations explicitly.

## Constraints

- Do not modify existing production sites, Docker containers, volumes, firewall rules, or Nginx files without a backup and explicit scope.
- Do not bind PodTeks PostgreSQL or Redis to host ports. The web service may bind only to the dedicated localhost port recorded in `docs/operations.md`.
- Never commit `.env*` secrets, downloaded audio, model weights, database files, logs, backups, or generated media.
- Full transcripts are private and must not be exposed in public templates, feeds, sitemaps, or search.
- All YouTube URLs are validated and passed to subprocesses as argument arrays, never shell-interpolated.
- When automatic publishing is enabled, every category publishes immediately after the worker completes processing successfully. Failed processing remains admin-visible for retry or manual intervention.
- Keep processing concurrency at one until a measured benchmark proves a safe increase.

## Definition of done

See `plan.md` and `docs/execution-plan.md`. In addition to passing tests, completion requires a verified isolated deployment, Nginx/HTTPS integration for `podteks.id`, a user-approved smoke-test URL, backup/restore evidence, and no disruption to existing services.
