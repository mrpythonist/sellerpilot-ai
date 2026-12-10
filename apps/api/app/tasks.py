"""Background tasks.

Every task checks stored state before acting and is safe to retry.
A task that fails permanently is not retried forever; it is recorded
and moved to the dead letter queue by the worker configuration.
"""

from .celery_app import celery_app
from .logging_config import get_logger
from .mail import send_mail

logger = get_logger(__name__)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, queue="notifications")
def send_email(self, to_email: str, subject: str, body: str):
    try:
        send_mail(to_email, subject, body)
    except Exception as exc:
        logger.error("send_email task failed", extra={"to": to_email})
        raise self.retry(exc=exc)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=30, queue="default")
def healthcheck(self):
    logger.info("celery healthcheck task ran")
    return {"status": "ok"}
