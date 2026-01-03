import os
import smtplib
import ssl
import time
from email.message import EmailMessage
from typing import Optional


# -------------------------------
#  SES SMTP CONFIG (Static or Env)
# -------------------------------
SES_HOST = "email-smtp.us-east-1.amazonaws.com"
SES_PORT = 587

SES_USER = "AKIARHO7G764MQCG5SPT"           # Your SES SMTP username
SES_PASS = "BMDzASRslP8NP1p1NveSUOJMEdPzmCrwZ04/ZvBX9A/w"   # Your SES SMTP password

EMAIL_FROM = "careers@securxperts.com"
EMAIL_FROM_NAME = "SecurXperts"


def _smtp_config():
    """
    Always return SES SMTP configuration.
    No .env dependency. No provider switching.
    """

    if not all([SES_HOST, SES_PORT, SES_USER, SES_PASS, EMAIL_FROM]):
        raise RuntimeError(
            "SES SMTP not configured. Missing host/user/pass or sender email."
        )

    return SES_HOST, SES_PORT, SES_USER, SES_PASS, EMAIL_FROM, EMAIL_FROM_NAME


# ------------------------------------------
#  INTERNAL: Send using SES SMTP
# ------------------------------------------
def _send_via_smtp(to_email: str, subject: str, text: str, html: Optional[str]):
    host, port, user, pwd, sender, sender_name = _smtp_config()

    msg = EmailMessage()
    msg["From"] = f"{sender_name} <{sender}>"
    msg["To"] = to_email
    msg["Subject"] = subject

    # Text + HTML support
    if html:
        msg.set_content(text or "")
        msg.add_alternative(html, subtype="html")
    else:
        msg.set_content(text or "")

    # SES uses TLS on port 587
    context = ssl.create_default_context()
    with smtplib.SMTP(host, port, timeout=20) as server:
        server.ehlo()
        server.starttls(context=context)
        server.ehlo()
        server.login(user, pwd)
        server.send_message(msg)


# ------------------------------------------
#  PUBLIC: Send email with retry logic
# ------------------------------------------
def send_email(
        to_email: str,
        subject: str,
        text: str,
        html: Optional[str] = None,
        retries: int = 2,
        backoff_sec: float = 1.5,
) -> bool:
    """
    Sends an email using Amazon SES SMTP with retry handling.
    Returns True on success, False on failure.
    """

    last_error = None

    for attempt in range(retries + 1):
        try:
            _send_via_smtp(to_email, subject, text, html)
            return True

        except Exception as e:
            last_error = e
            if attempt < retries:
                time.sleep(backoff_sec * (attempt + 1))
            else:
                print(f"[EMAIL ERROR] to={to_email} subject={subject} error={e}")
                return False

    return False
