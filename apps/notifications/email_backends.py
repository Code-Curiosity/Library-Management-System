"""HTTP-based email backend for SendGrid v3 Web API (works on hosts blocking SMTP ports)."""

import json
import urllib.error
import urllib.request

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend


class SendGridWebAPIBackend(BaseEmailBackend):
    """Send emails over HTTPS (port 443) using SendGrid's v3 Mail Send API."""

    api_url = "https://api.sendgrid.com/v3/mail/send"

    def send_messages(self, email_messages):
        if not email_messages:
            return 0
        api_key = getattr(settings, "EMAIL_HOST_PASSWORD", "")
        if not api_key:
            if not self.fail_silently:
                raise RuntimeError("EMAIL_HOST_PASSWORD (SendGrid API key) is not configured.")
            return 0

        sent = 0
        for message in email_messages:
            payload = self._build_payload(message)
            req = urllib.request.Request(
                self.api_url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    if 200 <= resp.status < 300:
                        sent += 1
                    elif not self.fail_silently:
                        raise RuntimeError(f"SendGrid Web API returned status {resp.status}")
            except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
                if not self.fail_silently:
                    raise RuntimeError(f"SendGrid Web API error: {exc}") from exc
        return sent

    @staticmethod
    def _build_payload(message):
        from_email = message.from_email or getattr(settings, "DEFAULT_FROM_EMAIL", "")
        to_list = [{"email": addr} for addr in (message.to or []) if addr]
        return {
            "personalizations": [{"to": to_list}],
            "from": {"email": from_email},
            "subject": message.subject,
            "content": [{"type": "text/plain", "value": message.body}],
        }
