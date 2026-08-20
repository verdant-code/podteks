# PodTeks architecture

## Runtime topology

```text
Internet / Cloudflare
        |
Existing Nginx :80/:443
        |
127.0.0.1:8182 -> PodTeks web container
                         |
        private Compose network
          |              |             |
       db:5432       redis:6379   worker/scheduler
                                         |
                         yt-dlp + FFmpeg + faster-whisper
```

PodTeks uses its own Compose project, network, volumes, and container names. Database and Redis have no host port bindings, while the private application network retains outbound access for YouTube and model/provider calls. The existing `opencut-db` and `opencut-redis` resources remain untouched.

## Application boundaries

- Django is the source of truth for editorial content, admin workflow, public HTML, SEO, and policy pages.
- Celery worker performs discovery, metadata retrieval, audio retrieval, transcription, and summary drafting.
- Celery Beat schedules conservative approved-source checks.
- Celery Beat also runs administrator-configured global YouTube discovery rules. Each rule has a keyword, category, lookback window, minimum duration, and per-poll result cap; matching videos are still deduplicated and sent through editorial review.
- PostgreSQL stores application data. Redis is the broker/cache and is private to the Compose network.
- `yt-dlp` is invoked with an argument list and validated YouTube URLs. Temporary audio lives in a bounded worker directory and is removed after processing.
- `faster-whisper` runs locally with CPU INT8 and concurrency one. The final model is locked only after a measured benchmark.
- Summary generation is behind a `SummaryProvider` protocol. Remote providers are configured by environment variables; missing configuration produces a visible non-publishable state.

## Design read

The public surface is a trust-first Indonesian editorial portal. The interface uses a restrained navy and teal token set, strong sans-serif typography, generous whitespace, compact metadata, and server-rendered HTML. Motion is limited to purposeful reveal and interaction feedback, with reduced-motion support. Admin and processing screens prioritize clarity over marketing composition.

## Data and privacy

Full transcripts and raw processing artifacts are admin-only. Published pages expose paraphrased summaries, source attribution, timestamp links, and the original YouTube embed. Public feeds, sitemap, search, and structured data never include full transcript text.

## Deployment invariants

- Dedicated Compose project name: `podteks`.
- Dedicated localhost web port: `8182`.
- No PodTeks service may bind host ports 5432 or 6379.
- No existing Nginx site, certificate, firewall rule, Docker volume, or service may be removed or replaced.
- Production auto-publishes only after summary schema, timestamp, grounding, and prompt-injection checks pass. The manual publish action remains available for controlled intervention.
