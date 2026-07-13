"""Approval notifications for deploy requests (WBS 3.5).

Builds and (optionally) sends email on submit / approve / reject. Reuses the
existing SMTP config (``env_defaults.env_smtp_settings``) and the same
``smtplib.SMTP_SSL`` + ``EmailMessage`` pattern as ``base_routes._send_email`` —
no new mail infra. Two safety properties for an unattended/dev run:

  * Default OFF: ``env_deploy_notifications_enabled()`` gates real delivery, so
    no mail is sent unless ``DEPLOY_EMAIL_NOTIFICATIONS=true``.
  * Best-effort: the sender never raises into the caller; a failure is logged
    and swallowed so a deploy-request action can never break on email.

The template builder is pure (unit-testable); the SMTP transport is injectable
so tests use a mock and never touch a real server.
"""

from __future__ import annotations

import logging
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Any, Callable, Dict, List, Optional

from env_defaults import env_deploy_notifications_enabled, env_smtp_settings

logger = logging.getLogger(__name__)

# Events that notify (the submit/approve/reject transitions).
EVENT_SUBMITTED = "submitted"
EVENT_APPROVED = "approved"
EVENT_REJECTED = "rejected"


@dataclass
class Notification:
    subject: str
    body: str

    def to_dict(self) -> Dict[str, str]:
        return {"subject": self.subject, "body": self.body}


def _req_label(request: Dict[str, Any]) -> str:
    return (
        f"Deploy request #{request.get('id')} "
        f"(project {request.get('project_id')}, {request.get('deployment_type')})"
    )


def build_notification(event: str, request: Dict[str, Any]) -> Notification:
    """Build the email subject/body for a deploy-request event (pure)."""
    label = _req_label(request)
    requester = request.get("requested_by_email") or "unknown"
    reviewer = request.get("reviewed_by_email") or "a reviewer"
    comment = request.get("review_comment")

    if event == EVENT_SUBMITTED:
        subject = f"[Deploy] Review needed: {label}"
        body = (
            f"{label} was submitted by {requester} and is awaiting review.\n\n"
            f"Status: pending\n"
            f"Please approve or reject it in the deploy request queue."
        )
    elif event == EVENT_APPROVED:
        subject = f"[Deploy] Approved: {label}"
        body = (
            f"{label} was APPROVED by {reviewer}.\n\n"
            + (f"Reviewer note: {comment}\n" if comment else "")
            + "The deploy is cleared to proceed."
        )
    elif event == EVENT_REJECTED:
        subject = f"[Deploy] Rejected: {label}"
        body = (
            f"{label} was REJECTED by {reviewer}.\n\n"
            + (f"Reason: {comment}\n" if comment else "")
            + "No deploy will run for this request."
        )
    else:
        subject = f"[Deploy] Update: {label}"
        body = f"{label} status changed to '{event}'."

    return Notification(subject=subject, body=body)


# A sender: (to_email, subject, body) -> bool (True when actually sent).
Sender = Callable[[str, str, str], bool]


def send_email_smtp(
    to_email: str,
    subject: str,
    body: str,
    *,
    smtp_settings: Optional[Dict[str, Any]] = None,
    smtp_factory: Optional[Callable[..., Any]] = None,
) -> bool:
    """Best-effort SMTP send, gated by the default-OFF notifications flag.

    Mirrors ``base_routes._send_email`` but never raises and returns whether mail
    was sent. ``smtp_factory`` (defaults to ``smtplib.SMTP_SSL``) is injectable so
    tests pass a mock and never open a real connection.
    """
    if not env_deploy_notifications_enabled():
        logger.debug("[deploy-notify] disabled (DEPLOY_EMAIL_NOTIFICATIONS off); skipping %s", to_email)
        return False
    if not to_email:
        return False

    try:
        cfg = smtp_settings or env_smtp_settings()
        host = str(cfg.get("host") or "")
        port = int(cfg.get("port") or 0)
        username = str(cfg.get("username") or "")
        password = str(cfg.get("password") or "")
        from_email = str(cfg.get("from_email") or "")
        from_name = str(cfg.get("from_name") or "")
        if not (host and username and password and from_email):
            logger.warning("[deploy-notify] SMTP not fully configured; skipping send to %s", to_email)
            return False

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = f"{from_name} <{from_email}>"
        msg["To"] = to_email
        msg.set_content(body)

        factory = smtp_factory or (lambda: smtplib_ssl(host, port))
        with factory() as server:
            server.login(username, password)
            server.send_message(msg)
        return True
    except Exception as exc:  # noqa: BLE001 - email must never break the caller
        logger.warning("[deploy-notify] failed to send to %s: %s", to_email, exc)
        return False


def smtplib_ssl(host: str, port: int):
    """Real SMTP_SSL connection (split out so send_email_smtp stays importable/mariable)."""
    import smtplib

    context = ssl.create_default_context()
    return smtplib.SMTP_SSL(host, port, context=context)


def deliver_notifications(
    event: str,
    request: Dict[str, Any],
    recipients: List[str],
    *,
    sender: Sender = send_email_smtp,
) -> List[str]:
    """Build the notification once and send to each recipient best-effort.

    Returns the recipients for whom the sender reported success. Never raises.
    """
    note = build_notification(event, request)
    sent: List[str] = []
    seen = set()
    for to in recipients or []:
        addr = str(to or "").strip()
        if not addr or addr.lower() in seen:
            continue
        seen.add(addr.lower())
        try:
            if sender(addr, note.subject, note.body):
                sent.append(addr)
        except Exception as exc:  # noqa: BLE001 - a stub/sender error must not break the request
            logger.warning("[deploy-notify] sender error for %s: %s", addr, exc)
    return sent
