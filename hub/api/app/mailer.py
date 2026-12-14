"""Outgoing email over SMTP. With no SMTP_HOST (development), messages are written to api/outbox/ as .eml files.
Mail is sent from a background task after the response; a failure is logged and never breaks the request."""
import html
import logging
import smtplib
import ssl
import uuid
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

from .config import get_settings

log = logging.getLogger("feedbackhub.mail")
FOOTER = "Changecubed · info@changecubed.co.za"


def build(to: str, subject: str, paragraphs: list[str], link: tuple[str, str] | None = None) -> EmailMessage:
    s = get_settings()
    msg = EmailMessage()
    msg["From"] = s.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain="changecubed.co.za")
    text = "\n\n".join(paragraphs)
    if link:
        text += f"\n\n{link[0]}:\n{link[1]}"
    msg.set_content(text + f"\n\n--\n{FOOTER}")
    body = "".join(f"<p>{html.escape(p)}</p>" for p in paragraphs)
    if link:
        body += (f'<p><a href="{html.escape(link[1], quote=True)}" style="background:#0f766e;color:#fff;padding:10px 16px;'
                 f'border-radius:6px;text-decoration:none;display:inline-block">{html.escape(link[0])}</a></p>')
    msg.add_alternative(f'<div style="font-family:Arial,sans-serif;font-size:14px;color:#111">{body}'
                        f'<p style="color:#666;font-size:12px">{html.escape(FOOTER)}</p></div>', subtype="html")
    return msg


def send(to: str, subject: str, paragraphs: list[str], link: tuple[str, str] | None = None) -> bool:
    s = get_settings()
    try:
        msg = build(to, subject, paragraphs, link)
        if not s.smtp_host:
            out = Path(s.outbox_dir)
            out.mkdir(parents=True, exist_ok=True)
            (out / f"{uuid.uuid4().hex}.eml").write_bytes(bytes(msg))
            log.info("Email written to outbox (no SMTP_HOST): %s", subject)
            return True
        ctx = ssl.create_default_context()
        if s.smtp_port == 465:
            with smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, context=ctx, timeout=20) as smtp:
                smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
                smtp.starttls(context=ctx)
                smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(msg)
        log.info("Email sent: %s", subject)
        return True
    except Exception as e:  # noqa: BLE001
        log.error("Email could not be sent (%s): %s", subject, type(e).__name__)
        return False
