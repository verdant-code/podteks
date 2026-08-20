# PodTeks operations runbook

This runbook is intentionally limited to the isolated PodTeks project. Run commands from `/root/podteks` and review `.env.production` before any production action.

## Core commands

```bash
cd /root/podteks
docker compose --project-name podteks --env-file .env.production config
docker compose --project-name podteks --env-file .env.production up -d --build
docker compose --project-name podteks --env-file .env.production exec web python manage.py migrate
docker compose --project-name podteks --env-file .env.production exec web python manage.py collectstatic --noinput
docker compose --project-name podteks --env-file .env.production ps
docker compose --project-name podteks --env-file .env.production restart web worker scheduler
docker compose --project-name podteks --env-file .env.production down
```

The database and Redis services are intentionally not exposed on host ports. The web service uses `127.0.0.1:8182` and is reached publicly only through the existing Nginx reverse proxy.

## Logs and queue inspection

```bash
docker compose --project-name podteks --env-file .env.production logs --tail=200 web
docker compose --project-name podteks --env-file .env.production logs --tail=200 worker
docker compose --project-name podteks --env-file .env.production logs --tail=200 scheduler
docker compose --project-name podteks --env-file .env.production exec web python manage.py shell -c "from django.db import connection; print(connection.vendor)"
```

Never print `.env.production`, container environment, or command output containing credentials.

Automatic recovery retries failed or stale processing before new discovery. It allows three retries after the initial attempt; after that, the episode remains visibly failed with `retry_exhausted` and requires manual intervention. Failed and rejected episodes do not consume the daily publication target: while the processing window remains open, discovery continues until five episodes are published or no eligible candidates remain. Successful validated summaries are auto-published in production.

## First admin account

Create the owner account interactively so the password is never placed in a command, log, or repository:

```bash
docker compose --project-name podteks --env-file .env.production exec web python manage.py createsuperuser
```

The admin is available at `https://podteks.id/admin/`. Do not create a shared account or store the password in `.env.production`.

## Backups

The application provides a PostgreSQL backup script that writes only to `/var/backups/podteks`, keeps 14 days of local files, and sets backup files to mode 600. A fresh local checkpoint has been verified. The final deployment must add a daily timer/cron entry after the off-server destination and retention are reviewed. Backups must be copied off-server separately.

```bash
docker compose --project-name podteks --env-file .env.production exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > /var/backups/podteks/podteks-$(date +%F).sql.gz
```

Restore to a temporary database or isolated temporary Compose stack first. Never overwrite live production data as a first restore test.

## Nginx and HTTPS

Before changing Nginx, copy the exact target file to a timestamped backup, run `nginx -t`, and reload only. Never restart Nginx for this integration unless explicitly required.

```bash
nginx -t
nginx -s reload
certbot renew --dry-run
```

The PodTeks origin is currently absent and direct requests return 403. Final DNS and HTTPS verification depends on Cloudflare configuration and a certificate issued for `podteks.id` and `www.podteks.id`.

## Safe update sequence

1. Review `git diff` and the execution plan.
2. Run tests, `docker compose config`, and Django deployment checks.
3. Build the new image without stopping the current stack.
4. Apply migrations explicitly.
5. Restart only PodTeks services.
6. Check `/health/`, worker logs, and the public origin through Nginx.
7. Keep the previous image available for rollback. Do not remove volumes.
