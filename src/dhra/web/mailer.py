"""The two mails DHRA sends: confirm an address, choose a new password.

Configured by environment; without DHRA_SMTP_HOST and DHRA_SMTP_FROM there is
no e-mail sign-up.

  DHRA_SMTP_HOST, DHRA_SMTP_PORT (587), DHRA_SMTP_USER, DHRA_SMTP_PASSWORD
  DHRA_SMTP_FROM        sender address
  DHRA_SMTP_SECURITY    starttls (default) | ssl | none (a relay on this host only)
"""

from __future__ import annotations

import os
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage


@dataclass(frozen=True)
class Mailer:
    host: str
    sender: str
    port: int = 587
    user: str = ""
    password: str = ""
    security: str = "starttls"
    timeout: float = 20.0

    @classmethod
    def from_env(cls, environ: dict[str, str] | None = None) -> "Mailer | None":
        env = os.environ if environ is None else environ
        host, sender = env.get("DHRA_SMTP_HOST", "").strip(), env.get("DHRA_SMTP_FROM", "").strip()
        if not host and not sender:
            return None
        if not host or not sender:
            raise ValueError("e-mail needs both DHRA_SMTP_HOST and DHRA_SMTP_FROM")
        security = env.get("DHRA_SMTP_SECURITY", "").strip().lower() or "starttls"
        if security not in ("starttls", "ssl", "none"):
            raise ValueError("DHRA_SMTP_SECURITY must be starttls, ssl or none")
        port = env.get("DHRA_SMTP_PORT", "").strip() or ("465" if security == "ssl" else "587")
        return cls(host, sender, int(port), env.get("DHRA_SMTP_USER", ""), env.get("DHRA_SMTP_PASSWORD", ""), security)

    def send(self, to: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = self.sender, to, subject
        message.set_content(body)
        context = ssl.create_default_context()  # verifies the mail server's certificate
        if self.security == "ssl":
            server = smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout, context=context)
        else:
            server = smtplib.SMTP(self.host, self.port, timeout=self.timeout)
        with server:
            if self.security == "starttls":
                server.starttls(context=context)
            if self.user:
                server.login(self.user, self.password)
            server.send_message(message)
