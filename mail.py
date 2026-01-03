import os
import smtplib
import ssl
import time
from email.message import EmailMessage
from typing import Optional, List, Tuple


# -------------------------------
#  SES SMTP CONFIG
# -------------------------------
SES_HOST = "email-smtp.us-east-1.amazonaws.com"
SES_PORT = 587

SES_USER = "AKIARHO7G764MQCG5SPT"
SES_PASS = "BMDzASRslP8NP1p1NveSUOJMEdPzmCrwZ04/ZvBX9A/w"

EMAIL_FROM = "careers@securxperts.com"
EMAIL_FROM_NAME = "SecurXperts"


def _smtp_config():
    if not all([SES_HOST, SES_PORT, SES_USER, SES_PASS, EMAIL_FROM]):
        raise RuntimeError("SES SMTP not configured")

    return SES_HOST, SES_PORT, SES_USER, SES_PASS, EMAIL_FROM, EMAIL_FROM_NAME


# ------------------------------------------
#  INTERNAL: Send using SES SMTP (WITH ATTACHMENTS)
# ------------------------------------------
def _send_via_smtp(
    to_email: str | List[str],                     # 🔹 extended
    subject: str,
    text: Optional[str],
    html: Optional[str],

    attachments: Optional[List[Tuple[str, bytes, str]]] = None,

    cc_emails: Optional[List[str]] = None,          # 🔹 added
    bcc_emails: Optional[List[str]] = None,         # 🔹 added
    reply_to: Optional[List[str]] = None,           # 🔹 added
):
    """
    attachments: List of tuples
    (filename, file_bytes, mime_type)
    """

    host, port, user, pwd, sender, sender_name = _smtp_config()

    msg = EmailMessage()
    msg["From"] = f"{sender_name} <{sender}>"
    msg["Subject"] = subject

    recipients: List[str] = []

    # -------------------
    # TO
    # -------------------
    if isinstance(to_email, list):
        msg["To"] = ", ".join(to_email)
        recipients.extend(to_email)
    else:
        msg["To"] = to_email
        recipients.append(to_email)

    # -------------------
    # CC
    # -------------------
    if cc_emails:
        msg["Cc"] = ", ".join(cc_emails)
        recipients.extend(cc_emails)

    # -------------------
    # BCC (no header)
    # -------------------
    if bcc_emails:
        recipients.extend(bcc_emails)

    # -------------------
    # Reply-To
    # -------------------
    if reply_to:
        msg["Reply-To"] = ", ".join(reply_to)

    # -------------------
    # Body
    # -------------------
    if html:
        msg.set_content(text or "")
        msg.add_alternative(html, subtype="html")
    else:
        msg.set_content(text or "")

    # -------------------
    # Attachments
    # -------------------
    if attachments:
        for filename, file_bytes, mime_type in attachments:
            maintype, subtype = mime_type.split("/", 1)
            msg.add_attachment(
                file_bytes,
                maintype=maintype,
                subtype=subtype,
                filename=filename,
            )

    context = ssl.create_default_context()
    with smtplib.SMTP(host, port, timeout=20) as server:
        server.ehlo()
        server.starttls(context=context)
        server.ehlo()
        server.login(user, pwd)
        server.send_message(
            msg,
            from_addr=sender,
            to_addrs=recipients
        )


# ------------------------------------------
#  PUBLIC: Send email with retry logic
# ------------------------------------------
def send_email(
    to_email: str | List[str],                     # 🔹 extended
    subject: str,
    text: str,
    html: Optional[str] = None,

    attachments: Optional[List[Tuple[str, bytes, str]]] = None,

    cc_emails: Optional[List[str]] = None,          # 🔹 added
    bcc_emails: Optional[List[str]] = None,         # 🔹 added
    reply_to: Optional[List[str]] = None,           # 🔹 added

    retries: int = 2,
    backoff_sec: float = 1.5,
) -> bool:
    """
    Sends an email using Amazon SES SMTP with retry handling.
    Supports:
    - TO / CC / BCC
    - Reply-To
    - Text / HTML
    - Attachments
    """

    for attempt in range(retries + 1):
        try:
            _send_via_smtp(
                to_email=to_email,
                subject=subject,
                text=text,
                html=html,
                attachments=attachments,
                cc_emails=cc_emails,
                bcc_emails=bcc_emails,
                reply_to=reply_to,
            )
            return True

        except Exception as e:
            if attempt < retries:
                time.sleep(backoff_sec * (attempt + 1))
            else:
                print(f"[EMAIL ERROR] to={to_email} subject={subject} error={e}")
                return False

    return False

with open(r"C:\Users\TALUPULA RAHUL\Downloads\registration form\static\pay.html", "rb") as f:
    file_bytes = f.read()

send_email(
    to_email="talupularahul@gmail.com",
    subject="SES Test – Single Attachment",
    text="Please find the attachment.",
    attachments=[
        ("pay.html", file_bytes, "application/pdf")
    ]
)



