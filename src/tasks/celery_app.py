"""Celery application configuration with beat schedule."""

from celery import Celery
from celery.schedules import schedule

from config.settings import settings

app = Celery(
    "ai_secretary",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=[
        "src.tasks.poll_task",
        "src.tasks.process_task",
    ],
)

app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_default_retry_delay=30,
    task_max_retries=3,
    result_expires=3600,

    beat_schedule={
        "poll-inbox": {
            "task": "src.tasks.poll_task.poll_inbox",
            "schedule": schedule(run_every=settings.poll_interval_seconds),
        },
        "health-check": {
            "task": "src.tasks.poll_task.health_check",
            "schedule": schedule(run_every=3600),
        },
    },
)
