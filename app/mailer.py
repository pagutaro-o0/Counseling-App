import re
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

def is_email(s: str) -> bool:
    return bool(s) and bool(EMAIL_RE.match(s.strip()))

def send_bulk_email(sendgrid_key: str, mail_from: str, to_list: list[str], subject: str, html: str) -> tuple[int, str]:
    """
    Returns (sent_count, error_message)
    """
    if not sendgrid_key:
        return (0, "SENDGRID_API_KEY is empty")

    sg = SendGridAPIClient(sendgrid_key)

    sent = 0
    last_err = ""
    for to in to_list:
        try:
            msg = Mail(from_email=mail_from, to_emails=to, subject=subject, html_content=html)
            sg.send(msg)
            sent += 1
        except Exception as e:
            last_err = str(e)

    return (sent, last_err)
