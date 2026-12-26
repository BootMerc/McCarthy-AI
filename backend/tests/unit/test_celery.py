"""Celery configuration and queue isolation (ADR-0003)."""

from __future__ import annotations

from mccarthy_api.core.settings import Settings, get_settings


def test_celery_configures_isolated_queues_and_safe_delivery(monkeypatch) -> None:
    """The broker has no result backend and uses the approved delivery settings."""
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("SESSION_ABSOLUTE_TIMEOUT_HOURS", "360")
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+psycopg://mccarthy:mccarthy@localhost:5432/mccarthy"
    )
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    get_settings.cache_clear()

    from mccarthy_api.celery_app import create_celery_app

    settings = Settings(
        _env_file=None,
        app_env="development",
        database_url="postgresql+psycopg://mccarthy:mccarthy@localhost:5432/mccarthy",
        redis_url="redis://localhost:6379/0",
        training_time_limit_s=1200,
    )
    application = create_celery_app(settings)

    assert application.conf.broker_url == "redis://localhost:6379/0"
    assert application.conf.result_backend is None
    assert application.conf.task_ignore_result is True
    assert application.conf.task_acks_late is True
    assert application.conf.task_reject_on_worker_lost is True
    assert application.conf.worker_prefetch_multiplier == 1
    assert application.conf.task_time_limit == 1200
    assert application.conf.task_soft_time_limit == 1170
    assert application.conf.broker_transport_options["visibility_timeout"] == 1800
    assert tuple(queue.name for queue in application.conf.task_queues) == ("ingest", "training")
    assert application.conf.task_routes["mccarthy_api.tasks.smoke.ingest"]["queue"] == "ingest"
    assert application.conf.task_routes["mccarthy_api.tasks.smoke.training"]["queue"] == "training"
    assert (
        application.conf.beat_schedule["dispatch-and-reconcile-dataset-ingestion"]["task"]
        == "mccarthy_api.tasks.ingest.dispatch_queued_ingestions"
    )
    assert (
        application.conf.beat_schedule["dispatch-and-reconcile-dataset-ingestion"]["schedule"]
        == settings.ingest_dispatch_interval_seconds
    )
    assert (
        application.conf.beat_schedule["dispatch-and-reconcile-training-jobs"]["task"]
        == "mccarthy_api.tasks.training.dispatch_queued_training_jobs"
    )
    assert (
        application.conf.beat_schedule["dispatch-and-reconcile-training-jobs"]["schedule"]
        == settings.training_dispatch_interval_seconds
    )
    assert (
        application.conf.beat_schedule["dispatch-and-reconcile-training-jobs"]["options"]["queue"]
        == "ingest"
    )
    assert (
        application.conf.beat_schedule["purge-dataset-storage-deletions"]["task"]
        == "mccarthy_api.tasks.storage.purge_storage_deletions"
    )
    assert (
        application.conf.beat_schedule["reconcile-unreferenced-dataset-storage"]["task"]
        == "mccarthy_api.tasks.storage.reconcile_unreferenced_storage"
    )
    get_settings.cache_clear()
