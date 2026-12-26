"""Celery application and queue configuration (ADR-0003)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar, cast

from celery import Celery  # type: ignore[import-untyped]
from kombu import Exchange, Queue  # type: ignore[attr-defined]

from mccarthy_api.core.settings import Settings, get_settings

TaskFunction = TypeVar("TaskFunction", bound=Callable[..., Any])


def create_celery_app(settings: Settings) -> Celery:
    """Create the shared Celery app with isolated ingest and training queues."""
    application = Celery(
        "mccarthy",
        broker=settings.redis_url.get_secret_value(),
        backend=None,
        include=[
            "mccarthy_api.tasks.smoke",
            "mccarthy_api.tasks.ingest",
            "mccarthy_api.tasks.storage",
            "mccarthy_api.tasks.training",
        ],
    )
    application.conf.update(
        accept_content=("json",),
        broker_connection_retry_on_startup=True,
        broker_transport_options={
            "visibility_timeout": settings.training_time_limit_s + 600,
        },
        beat_schedule={
            "dispatch-and-reconcile-dataset-ingestion": {
                "task": "mccarthy_api.tasks.ingest.dispatch_queued_ingestions",
                "schedule": float(settings.ingest_dispatch_interval_seconds),
                "options": {"queue": "ingest"},
            },
            "dispatch-and-reconcile-training-jobs": {
                "task": "mccarthy_api.tasks.training.dispatch_queued_training_jobs",
                "schedule": float(settings.training_dispatch_interval_seconds),
                "options": {"queue": "ingest"},
            },
            "purge-dataset-storage-deletions": {
                "task": "mccarthy_api.tasks.storage.purge_storage_deletions",
                "schedule": 30.0,
                "options": {"queue": "ingest"},
            },
            "reconcile-unreferenced-dataset-storage": {
                "task": "mccarthy_api.tasks.storage.reconcile_unreferenced_storage",
                "schedule": 86_400.0,
                "options": {"queue": "ingest"},
            },
        },
        enable_utc=True,
        result_backend=None,
        result_serializer="json",
        task_acks_late=True,
        task_create_missing_queues=False,
        task_default_queue="ingest",
        task_ignore_result=True,
        task_queues=(
            Queue("ingest", Exchange("ingest"), routing_key="ingest"),  # type: ignore[no-untyped-call]
            Queue("training", Exchange("training"), routing_key="training"),  # type: ignore[no-untyped-call]
        ),
        task_reject_on_worker_lost=True,
        task_routes={
            "mccarthy_api.tasks.smoke.ingest": {"queue": "ingest"},
            "mccarthy_api.tasks.smoke.training": {"queue": "training"},
            "mccarthy_api.tasks.training.dispatch_queued_training_jobs": {"queue": "ingest"},
            "mccarthy_api.tasks.ingest.*": {"queue": "ingest"},
            "mccarthy_api.tasks.storage.*": {"queue": "ingest"},
            "mccarthy_api.tasks.training.*": {"queue": "training"},
        },
        task_serializer="json",
        task_time_limit=settings.training_time_limit_s,
        task_soft_time_limit=max(1, settings.training_time_limit_s - 30),
        worker_prefetch_multiplier=1,
    )
    return application


celery_app = create_celery_app(get_settings())


def celery_task(*, name: str, bind: bool = False) -> Callable[[TaskFunction], TaskFunction]:
    """Preserve the wrapped task's type despite Celery's untyped decorator API."""
    return cast(Callable[[TaskFunction], TaskFunction], celery_app.task(name=name, bind=bind))
