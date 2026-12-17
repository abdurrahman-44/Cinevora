# Media worker

Run `uv run --project backend python -m app.media.worker` from the repository root with the same database and media settings as the API. Add `--once` to process at most one due job.

The worker checks verified local assets periodically and checks remote sources only after an operator has authorized temporary copies. Failed checks hide the title, retry with backoff up to three times, and retain verification records. Passing a technical check never publishes a title. An operator must review restored sources before publication.

Configure `MEDIA_CHECK_INTERVAL_SECONDS` (minimum 3600, default 86400) and `MEDIA_WORKER_POLL_SECONDS` (minimum 5, default 30). Compose runs the worker with read access to the media volume.
