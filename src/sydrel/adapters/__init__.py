"""Optional integrations and I/O adapters."""

from sydrel.adapters.alerts import AlertDispatcher, UnsafeWebhookURLError, validate_webhook_url
from sydrel.adapters.evidently_adapter import is_evidently_available, run_evidently_drift
from sydrel.adapters.io import load_dataframe

__all__ = [
    "AlertDispatcher",
    "UnsafeWebhookURLError",
    "is_evidently_available",
    "load_dataframe",
    "run_evidently_drift",
    "validate_webhook_url",
]
