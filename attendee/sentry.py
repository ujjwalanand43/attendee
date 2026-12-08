import os

import sentry_sdk
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.redis import RedisIntegration


def scrub_event(event, hint=None):
    """Keep exception locations and telemetry identifiers without payloads."""
    safe = {key: event[key] for key in (
        "event_id", "timestamp", "start_timestamp", "platform", "level", "environment", "release", "type"
    ) if key in event}
    if "transaction" in event:
        safe["transaction"] = "[redacted]"
    if "exception" in event:
        safe["exception"] = {"values": [
            {
                "type": exc.get("type"),
                "stacktrace": {"frames": [
                    {key: frame[key] for key in ("filename", "function", "lineno", "in_app") if key in frame}
                    for frame in exc.get("stacktrace", {}).get("frames", [])
                ]},
            } for exc in event["exception"].get("values", [])
        ]}
    return safe


def init_sentry():
    dsn = os.getenv("SENTRY_DSN")
    if not dsn:
        return

    sentry_sdk.init(
        dsn=dsn,
        integrations=[
            DjangoIntegration(),
            CeleryIntegration(),
            RedisIntegration(),
        ],
        traces_sample_rate=float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0.1")),
        profiles_sample_rate=float(os.getenv("SENTRY_PROFILES_SAMPLE_RATE", "0.1")),
        environment=os.getenv("SENTRY_ENVIRONMENT", "production"),
        send_default_pii=False,
        max_request_body_size="never",
        before_send=scrub_event,
        before_send_transaction=scrub_event,
        before_breadcrumb=lambda breadcrumb, hint: None,
    )
