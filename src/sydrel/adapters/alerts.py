"""Production alert dispatcher with SSRF protection, redirect blocking, and cooldown deduplication."""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import smtplib
import socket
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

logger = logging.getLogger(__name__)

_DEFAULT_ALLOWED_PORTS = frozenset({443})
_HTTP_ALLOWED_PORTS = frozenset({80, 443})
_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata",
        "metadata.google.internal",
        "metadata.goog",
        "instance-data",
    }
)
_BLOCKED_HOST_SUFFIXES = (".local", ".internal", ".localhost", ".localdomain")
_MIN_TIMEOUT_SEC = 1
_MAX_TIMEOUT_SEC = 15


class UnsafeWebhookURLError(ValueError):
    """Raised when a webhook URL fails scheme, port, host, or SSRF IP validation."""


class _NoRedirectHandler(HTTPRedirectHandler):
    """Reject HTTP 3xx redirects so webhooks cannot pivot to internal/metadata endpoints."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        raise UnsafeWebhookURLError(f"Webhook HTTP redirect ({code}) is blocked for security.")


def _validate_ip_address(raw_ip: str) -> None:
    """Ensure a resolved IP address is globally routable (block loopback, private, link-local, metadata)."""
    try:
        ip_obj = ipaddress.ip_address(raw_ip.split("%", 1)[0])
    except ValueError as exc:
        raise UnsafeWebhookURLError(f"Invalid resolved IP address: {raw_ip}") from exc

    # Unwrap IPv4-mapped IPv6 addresses (e.g., ::ffff:127.0.0.1)
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped

    if (
        ip_obj.is_loopback
        or ip_obj.is_private
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or not ip_obj.is_global
    ):
        raise UnsafeWebhookURLError(
            f"Blocked non-public destination IP '{ip_obj}' (loopback/private/link-local/metadata)."
        )


def validate_webhook_url(
    url: str,
    *,
    allow_http: bool = False,
    allowed_ports: frozenset[int] | None = None,
    resolver: Any = None,
) -> tuple[str, str]:
    """
    Validate webhook URL against SSRF, unsafe schemes, embedded credentials,
    disallowed ports, and non-public resolved IPs.
    Returns (validated_url, redacted_display_url).
    """
    if not url or not isinstance(url, str):
        raise UnsafeWebhookURLError("Webhook URL must be a non-empty string.")

    parsed = urlparse(url.strip())
    allowed_schemes = {"https", "http"} if allow_http else {"https"}
    scheme = (parsed.scheme or "").lower()
    if scheme not in allowed_schemes:
        raise UnsafeWebhookURLError(
            f"Unsupported webhook URL scheme '{parsed.scheme}'. Allowed: {sorted(allowed_schemes)}."
        )

    if parsed.username or parsed.password:
        raise UnsafeWebhookURLError("Webhook URL must not contain embedded userinfo credentials.")
    if parsed.fragment:
        raise UnsafeWebhookURLError("Webhook URL must not contain a fragment.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise UnsafeWebhookURLError("Webhook URL must include a valid hostname.")

    if hostname in _BLOCKED_HOSTNAMES or any(
        hostname.endswith(sfx) for sfx in _BLOCKED_HOST_SUFFIXES
    ):
        raise UnsafeWebhookURLError(f"Webhook destination host '{hostname}' is blocked.")

    try:
        port = parsed.port
    except ValueError as exc:
        raise UnsafeWebhookURLError("Webhook URL contains an invalid port.") from exc

    effective_port = port if port is not None else (443 if scheme == "https" else 80)
    ports_allowlist = allowed_ports or (
        _HTTP_ALLOWED_PORTS if allow_http else _DEFAULT_ALLOWED_PORTS
    )
    if effective_port not in ports_allowlist:
        raise UnsafeWebhookURLError(
            f"Webhook port {effective_port} is not in allowlist {sorted(ports_allowlist)}."
        )

    # Check literal IP first if hostname is already an IP address
    literal_ip = None
    try:
        literal_ip = ipaddress.ip_address(hostname)
    except ValueError:
        literal_ip = None
    if literal_ip is not None:
        _validate_ip_address(hostname)

    resolve_fn = resolver or socket.getaddrinfo
    try:
        addr_infos = resolve_fn(hostname, effective_port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise UnsafeWebhookURLError(f"Failed to resolve webhook host '{hostname}'.") from exc

    if not addr_infos:
        raise UnsafeWebhookURLError(f"No IP addresses resolved for webhook host '{hostname}'.")

    for info in addr_infos:
        sockaddr = info[4]
        if not sockaddr:
            raise UnsafeWebhookURLError("Malformed address resolution record.")
        _validate_ip_address(str(sockaddr[0]))

    redacted = f"{scheme}://{hostname}" + (f":{port}" if port else "")
    return url.strip(), redacted


class AlertDispatcher:
    """Dispatches reliability alerts to Slack/webhooks/email with cooldown deduplication."""

    def __init__(
        self,
        *,
        slack_webhook_url: str | None = None,
        webhook_url: str | None = None,
        recipients: list[str] | None = None,
        cooldown_seconds: int = 300,
        allow_http_webhooks: bool = False,
        allowed_ports: frozenset[int] | None = None,
        resolver: Any = None,
    ) -> None:
        self.slack_webhook_url = slack_webhook_url or os.getenv("SLACK_WEBHOOK_URL") or None
        self.webhook_url = webhook_url or os.getenv("SYDREL_WEBHOOK_URL") or None
        raw_recip = os.getenv("ALERT_RECIPIENTS", "")
        self.recipients = (
            recipients
            if recipients is not None
            else [r.strip() for r in raw_recip.split(",") if r.strip()]
        )
        self.cooldown_seconds = cooldown_seconds
        self.allow_http_webhooks = allow_http_webhooks
        self.allowed_ports = allowed_ports
        self._resolver = resolver
        self._last_sent: dict[str, float] = {}

    def _should_send(self, dedup_key: str) -> bool:
        now = time.monotonic()
        last = self._last_sent.get(dedup_key)
        if last is not None and (now - last) < self.cooldown_seconds:
            return False
        self._last_sent[dedup_key] = now
        return True

    def send_webhook(self, url: str, payload: dict[str, Any], timeout: int = 10) -> bool:
        clamped_timeout = max(_MIN_TIMEOUT_SEC, min(_MAX_TIMEOUT_SEC, int(timeout)))
        try:
            validated_url, redacted = validate_webhook_url(
                url,
                allow_http=self.allow_http_webhooks,
                allowed_ports=self.allowed_ports,
                resolver=self._resolver,
            )
        except UnsafeWebhookURLError as exc:
            logger.warning("Rejected unsafe webhook destination: %s", exc)
            return False

        data = json.dumps(payload).encode("utf-8")
        req = Request(
            validated_url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        opener = build_opener(_NoRedirectHandler())
        try:
            with opener.open(req, timeout=clamped_timeout) as resp:  # noqa: S310
                ok = 200 <= resp.status < 300
                if not ok:
                    logger.warning(
                        "Webhook delivery to %s returned status %s.", redacted, resp.status
                    )
                return ok
        except UnsafeWebhookURLError as exc:
            logger.warning("Blocked webhook redirect for %s: %s", redacted, exc)
            return False
        except Exception:
            logger.exception("Failed sending webhook alert to %s.", redacted)
            return False

    def send_email(self, subject: str, body_html: str) -> bool:
        user = os.getenv("EMAIL_USERNAME")
        password = os.getenv("EMAIL_PASSWORD")
        from_email = os.getenv("FROM_EMAIL") or user
        smtp_server = os.getenv("SMTP_SERVER", "smtp.gmail.com")
        smtp_port = int(os.getenv("SMTP_PORT", "587"))

        if not self.recipients or not user or not password or not from_email:
            return False
        try:
            msg = MIMEMultipart()
            msg["From"] = from_email
            msg["To"] = ", ".join(self.recipients)
            msg["Subject"] = subject
            msg.attach(MIMEText(body_html, "html"))
            with smtplib.SMTP(smtp_server, smtp_port, timeout=10) as server:
                server.starttls()
                server.login(user, password)
                server.sendmail(from_email, self.recipients, msg.as_string())
            return True
        except Exception:
            logger.exception("Failed sending email alert.")
            return False

    def dispatch(
        self,
        *,
        alert_type: str,
        severity: str,
        message: str,
        details: dict[str, Any] | None = None,
        dedup_key: str | None = None,
    ) -> dict[str, bool]:
        key = dedup_key or f"{alert_type}:{severity}"
        if not self._should_send(key):
            return {"deduplicated": True, "slack": False, "webhook": False, "email": False}

        results = {"deduplicated": False, "slack": False, "webhook": False, "email": False}
        if self.slack_webhook_url:
            results["slack"] = self.send_webhook(
                self.slack_webhook_url,
                {"text": f"[{severity.upper()}] {alert_type}: {message}", "username": "Sydrel"},
            )
        if self.webhook_url:
            results["webhook"] = self.send_webhook(
                self.webhook_url,
                {
                    "type": alert_type,
                    "severity": severity,
                    "message": message,
                    "details": details or {},
                },
            )
        if severity in ("high", "critical") and self.recipients:
            results["email"] = self.send_email(
                f"[Sydrel {severity.upper()}] {alert_type}",
                f"<p><strong>{message}</strong></p><pre>{json.dumps(details or {}, indent=2)}</pre>",
            )
        return results
