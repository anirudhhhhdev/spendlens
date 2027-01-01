"""Sending email through Brevo's HTTPS API. Render's free plan blocks the SMTP ports, so ordinary mail servers
cannot be used. Without BREVO_API_KEY and MAIL_FROM everything else works and password reset says it is off."""
from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

from fastapi.concurrency import run_in_threadpool

from ..config import get_settings

log = logging.getLogger("spendlens.mail")
URL = "https://api.brevo.com/v3/smtp/email"


def configured() -> bool:
    s = get_settings()
    return bool(s.brevo_api_key and s.mail_from)


def _post(body: dict) -> None:
    req = urllib.request.Request(URL, json.dumps(body).encode(), method="POST", headers={
        "api-key": get_settings().brevo_api_key, "Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15):  # noqa: S310 - fixed https address
        pass


async def send(to: str, subject: str, text: str) -> bool:
    """Plain text only. Never raises and never logs the address or the text: the text can hold a reset link."""
    s = get_settings()
    try:
        await run_in_threadpool(_post, {"sender": {"name": s.app_name, "email": s.mail_from}, "to": [{"email": to}],
                                        "subject": subject, "textContent": text})
        return True
    except urllib.error.HTTPError as e:  # 401: wrong key, or Brevo does not know the server's IP address
        log.error("email not sent: the provider answered %s", e.code)
    except Exception as e:
        log.error("email not sent: %s", type(e).__name__)
    return False
