"""Run startup storage reconciliation before accepting ingest work."""

from __future__ import annotations

import os

from mccarthy_api.core.settings import get_settings
from mccarthy_api.datasets.reconcile import run_reconciliation


def main() -> None:
    """Reconcile old orphans, then replace this process with the ingest Celery worker."""
    settings = get_settings()
    result = run_reconciliation(settings)
    print(
        "Startup storage reconciliation: "
        f"scanned={result['scanned']} deleted={result['deleted']} failed={result['failed']}",
        flush=True,
    )
    concurrency = os.environ.get(
        "INGEST_WORKER_CONCURRENCY", str(settings.ingest_worker_concurrency)
    )
    arguments = [
        "celery",
        "-A",
        "mccarthy_api.celery_app:celery_app",
        "worker",
        "--loglevel=INFO",
        "--queues=ingest",
        "--beat",
        f"--concurrency={concurrency}",
        "--hostname=ingest@%h",
    ]
    os.execvp(arguments[0], arguments)


if __name__ == "__main__":
    main()
