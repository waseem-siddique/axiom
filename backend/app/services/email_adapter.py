"""Stdlib smtplib email adapter with offline JSONL outbox and preference-aware digest."""
from __future__ import annotations

from datetime import datetime, timezone
from email.message import EmailMessage
import json
import logging
from pathlib import Path
import smtplib

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import Notification, User, UserStatus

logger = logging.getLogger("axiom.email")

OUTBOX_PATH = Path(__file__).resolve().parents[1] / "storage" / "email_outbox.jsonl"


def email_status(settings: Settings | None = None) -> dict:
    cfg = settings or get_settings()
    mode = (cfg.email_mode or "outbox").strip().lower()
    if mode == "off":
        return {"mode": "off", "reason": "EMAIL_MODE=off."}
    if cfg.demo_mode or mode != "smtp" or not cfg.smtp_host.strip():
        return {
            "mode": "outbox",
            "reason": "Writing email envelopes to local offline outbox (no live SMTP relay needed).",
            "outbox_path": str(OUTBOX_PATH),
        }
    return {
        "mode": "smtp",
        "reason": f"SMTP relay configured at {cfg.smtp_host}:{cfg.smtp_port}.",
        "outbox_path": str(OUTBOX_PATH),
    }


def _record_outbox(envelope: dict) -> None:
    OUTBOX_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTBOX_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(envelope) + "\n")


def send_email(
    *,
    to_email: str,
    subject: str,
    body: str,
    category: str = "notice",
    settings: Settings | None = None,
) -> dict:
    """Send an email via SMTP when configured, or record safely in the local outbox."""
    cfg = settings or get_settings()
    status = email_status(cfg)
    if status["mode"] == "off":
        return {"sent": False, "mode": "off", "reason": status["reason"]}

    envelope = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "from": cfg.smtp_from,
        "to": to_email,
        "subject": subject[:200],
        "body": body,
        "category": category,
        "mode": status["mode"],
    }

    if status["mode"] == "smtp":
        msg = EmailMessage()
        msg["From"] = cfg.smtp_from
        msg["To"] = to_email
        msg["Subject"] = subject[:200]
        msg.set_content(body)
        try:
            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=10) as client:
                if cfg.smtp_use_tls:
                    client.starttls()
                if cfg.smtp_user.strip():
                    client.login(cfg.smtp_user, cfg.smtp_password)
                client.send_message(msg)
            return {"sent": True, "mode": "smtp", "to": to_email}
        except (OSError, smtplib.SMTPException) as exc:
            logger.warning("SMTP send failed (%s); recording message to offline outbox.", exc)
            envelope["mode"] = "outbox-fallback"
            envelope["error"] = str(exc)

    _record_outbox(envelope)
    return {"sent": True, "mode": envelope["mode"], "to": to_email}


def recent_outbox(limit: int = 30) -> list[dict]:
    if not OUTBOX_PATH.is_file():
        return []
    lines = OUTBOX_PATH.read_text(encoding="utf-8", errors="replace").splitlines()
    items = []
    for raw in lines[-limit:]:
        if not raw.strip():
            continue
        try:
            items.append(json.loads(raw))
        except json.JSONDecodeError:
            continue
    items.reverse()
    return items


def send_digest_batch(db: Session, *, settings: Settings | None = None) -> dict:
    """Deliver unread-notice email digests respecting each user's preferences."""
    cfg = settings or get_settings()
    unread_rows = db.execute(
        select(Notification, User)
        .join(User, User.id == Notification.recipient_id)
        .where(Notification.read_at.is_(None), User.status == UserStatus.ACTIVE)
        .order_by(Notification.created_at.desc())
    ).all()

    by_user: dict[User, list[Notification]] = {}
    for notice, user in unread_rows:
        by_user.setdefault(user, []).append(notice)

    sent = 0
    skipped = 0
    for user, items in by_user.items():
        prefs = user.preferences if isinstance(user.preferences, dict) else {}
        if not prefs.get("email_notifications", True) or not prefs.get("digest_enabled", True):
            skipped += 1
            continue
        lines = [
            f"Hello {user.full_name},",
            "",
            f"You have {len(items)} unread AXIOM academic notice(s):",
            "",
        ]
        for n in items[:8]:
            lines.append(f"- [{n.event_type.value}] {n.title}")
            if n.body:
                lines.append(f"  {n.body[:180]}")
        lines.append("")
        lines.append("Sign in to AXIOM to review details and complete any pending actions.")
        res = send_email(
            to_email=user.email,
            subject=f"AXIOM Digest: {len(items)} unread academic update(s)",
            body="\n".join(lines),
            category="digest",
            settings=cfg,
        )
        if res.get("sent"):
            sent += 1

    return {
        "digests_sent": sent,
        "skipped": skipped,
        "mode": email_status(cfg)["mode"],
    }
