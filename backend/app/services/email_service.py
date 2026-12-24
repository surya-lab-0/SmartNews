from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr
import logging
from pathlib import Path
import smtplib
import time
from typing import Callable

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.config import get_settings

logger = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"


@dataclass
class EmailSendResult:
    accepted: bool
    status: str  # "smtp_accepted" | "failed" | "not_configured"
    error_message: str | None = None


class EmailService:
    def __init__(
        self,
        smtp_factory: Callable[..., smtplib.SMTP] | None = None,
        retry_delay_seconds: float = 0.5,
    ) -> None:
        self.settings = get_settings()
        self.smtp_factory = smtp_factory
        self.retry_delay_seconds = retry_delay_seconds
        self.jinja_env = Environment(
            loader=FileSystemLoader(str(TEMPLATES_DIR)),
            autoescape=select_autoescape(["html", "xml"]),
        )

    def is_configured(self) -> bool:
        if not self.settings.smtp_host or not self.settings.smtp_from_email:
            return False
        if self.settings.smtp_host in ("localhost", "127.0.0.1"):
            return True
        return bool(self.settings.smtp_username and self.settings.smtp_password)

    def render_template(self, template_name: str, **context) -> str:
        template = self.jinja_env.get_template(template_name)
        return template.render(**context)

    def _open_smtp(self):
        if self.smtp_factory is not None:
            return self.smtp_factory(
                self.settings.smtp_host,
                self.settings.smtp_port,
                timeout=self.settings.smtp_timeout_seconds,
            )

        if self.settings.smtp_use_ssl:
            return smtplib.SMTP_SSL(
                self.settings.smtp_host,
                self.settings.smtp_port,
                timeout=self.settings.smtp_timeout_seconds,
            )

        client = smtplib.SMTP(
            self.settings.smtp_host,
            self.settings.smtp_port,
            timeout=self.settings.smtp_timeout_seconds,
        )
        client.ehlo()
        if self.settings.smtp_use_tls:
            client.starttls()
            client.ehlo()
        return client

    def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
    ) -> EmailSendResult:
        if not self.is_configured():
            logger.warning("SMTP is not configured; email to %s was not transmitted", to_email)
            return EmailSendResult(
                accepted=False,
                status="not_configured",
                error_message="SMTP settings are not configured on the server.",
            )

        effective_from = self.settings.smtp_from_email
        if (
            self.settings.smtp_host.lower() == "smtp.gmail.com"
            and self.settings.smtp_username
            and (not effective_from or effective_from.endswith(".local"))
        ):
            effective_from = self.settings.smtp_username

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = formataddr((self.settings.smtp_from_name, effective_from))
        msg["To"] = to_email
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")

        attempts = max(1, self.settings.smtp_max_retries + 1)
        last_error: str | None = None

        for attempt in range(1, attempts + 1):
            try:
                with self._open_smtp() as server:
                    if self.settings.smtp_username and self.settings.smtp_password:
                        server.login(self.settings.smtp_username, self.settings.smtp_password)
                    server.send_message(msg)
                logger.info("SMTP server accepted message for %s (attempt %d)", to_email, attempt)
                return EmailSendResult(accepted=True, status="smtp_accepted")
            except (smtplib.SMTPException, OSError) as exc:
                last_error = str(exc)
                logger.warning(
                    "SMTP send attempt %d/%d failed for %s: %s",
                    attempt,
                    attempts,
                    to_email,
                    exc,
                )
                if attempt < attempts and self.retry_delay_seconds > 0:
                    time.sleep(self.retry_delay_seconds * attempt)

        return EmailSendResult(
            accepted=False,
            status="failed",
            error_message=last_error or "SMTP delivery failed.",
        )

    def send_verification_email(
        self,
        *,
        to_email: str,
        full_name: str,
        verification_url: str,
        expire_hours: int,
    ) -> EmailSendResult:
        html_body = self.render_template(
            "verification_email.html",
            full_name=full_name,
            verification_url=verification_url,
            expire_hours=expire_hours,
        )
        text_body = (
            f"Hello {full_name},\n\n"
            f"Confirm your Auvyrix subscription by visiting:\n{verification_url}\n\n"
            f"This link expires in {expire_hours} hours and can only be used once.\n"
        )
        return self.send_email(
            to_email=to_email,
            subject="Verify your Auvyrix email address",
            html_body=html_body,
            text_body=text_body,
        )

    def send_password_reset_email(
        self,
        *,
        to_email: str,
        full_name: str,
        reset_url: str,
        expire_minutes: int,
    ) -> EmailSendResult:
        html_body = self.render_template(
            "password_reset_email.html",
            full_name=full_name,
            reset_url=reset_url,
            expire_minutes=expire_minutes,
        )
        text_body = (
            f"Hello {full_name},\n\n"
            f"Reset your Auvyrix password by visiting:\n{reset_url}\n\n"
            f"This link expires in {expire_minutes} minutes and can only be used once. "
            "If you did not request a password reset, you can safely ignore this message.\n"
        )
        return self.send_email(
            to_email=to_email,
            subject="Reset your Auvyrix password",
            html_body=html_body,
            text_body=text_body,
        )

    def render_newsletter_html(
        self,
        *,
        subscriber_name: str,
        frequency_label: str,
        period_heading: str | None = None,
        highlights: list[dict] | None = None,
        newsletter_date: str,
        sections: list[dict],
        unsubscribe_url: str,
        preferences_url: str,
        greeting_text: str = "Good morning",
    ) -> str:
        heading = period_heading or f"Highlights of the {frequency_label}"
        top_highlights = highlights if highlights is not None else [
            {
                "category_name": sec["category_name"],
                "title": sec["articles"][0]["title"],
                "source": sec["articles"][0]["source"],
                "url": sec["articles"][0]["url"],
                "importance_level": sec["articles"][0].get("importance_level", "MEDIUM"),
            }
            for sec in sections
            if sec.get("articles")
        ]
        total_articles = sum(len(sec.get("articles") or []) for sec in sections)
        return self.render_template(
            "newsletter_email.html",
            subscriber_name=subscriber_name,
            greeting_text=greeting_text,
            frequency_label=frequency_label,
            period_heading=heading,
            highlights=top_highlights,
            total_articles=total_articles,
            newsletter_date=newsletter_date,
            sections=sections,
            unsubscribe_url=unsubscribe_url,
            preferences_url=preferences_url,
            current_year=2026,
        )

    def send_newsletter_email(
        self,
        *,
        to_email: str,
        subscriber_name: str,
        frequency_label: str,
        period_heading: str | None = None,
        highlights: list[dict] | None = None,
        newsletter_date: str,
        sections: list[dict],
        unsubscribe_url: str,
        preferences_url: str,
        greeting_text: str = "Good morning",
    ) -> EmailSendResult:
        heading = period_heading or f"Highlights of the {frequency_label}"
        top_highlights = highlights if highlights is not None else [
            {
                "category_name": sec["category_name"],
                "title": sec["articles"][0]["title"],
                "source": sec["articles"][0]["source"],
                "url": sec["articles"][0]["url"],
                "importance_level": sec["articles"][0].get("importance_level", "MEDIUM"),
            }
            for sec in sections
            if sec.get("articles")
        ]

        total_articles = sum(len(sec.get("articles") or []) for sec in sections)
        category_count = len(sections)

        html_body = self.render_newsletter_html(
            subscriber_name=subscriber_name,
            frequency_label=frequency_label,
            period_heading=heading,
            highlights=top_highlights,
            newsletter_date=newsletter_date,
            sections=sections,
            unsubscribe_url=unsubscribe_url,
            preferences_url=preferences_url,
            greeting_text=greeting_text,
        )

        lines = [
            f"AUVYRIX | {frequency_label.upper()} EDITION",
            "Your News, Thoughtfully Curated.",
            f"{greeting_text}, {subscriber_name}.",
            f"{newsletter_date} | {total_articles} curated {'story' if total_articles == 1 else 'stories'} | {category_count} {'category' if category_count == 1 else 'categories'}",
            "",
        ]
        if top_highlights:
            lines.append("THE STORIES WORTH YOUR ATTENTION")
            lines.append("-" * 34)
            for idx, item in enumerate(top_highlights, start=1):
                lines.append(
                    f"{idx:02d}  {item['category_name'].upper()} — {item['title']} ({item['source']})"
                )
                lines.append(f"    {item['url']}")
            lines.append("")

        for section in sections:
            count = len(section.get("articles") or [])
            lines.append(
                f"{section['category_name'].upper()} ({count} {'story' if count == 1 else 'stories'})"
            )
            if section.get("category_description"):
                lines.append(section["category_description"])
            lines.append("-" * 34)
            for idx, art in enumerate(section["articles"], start=1):
                imp = art.get("importance_level")
                badge = " [BREAKING]" if imp == "CRITICAL" else (" [HIGH IMPORTANCE]" if imp == "HIGH" else "")
                pub_date = f" | {art['published_label']}" if art.get("published_label") else ""
                lines.append(f"#{idx:02d}{badge} {art['title']}")
                lines.append(f"    {art['source']}{pub_date}")
                if art.get("summary"):
                    lines.append(f"    {art['summary']}")
                lines.append(f"    Read Full Story -> {art['url']}")
                lines.append("")

        lines.extend(
            [
                "---",
                "Auvyrix — Your interests. Your news. One thoughtful briefing.",
                f"Manage Preferences: {preferences_url}",
                f"Unsubscribe: {unsubscribe_url}",
                "© 2026 Auvyrix. Stories link directly to original publishers.",
            ]
        )
        text_body = "\n".join(lines)

        return self.send_email(
            to_email=to_email,
            subject=f"Auvyrix {heading} — {newsletter_date}",
            html_body=html_body,
            text_body=text_body,
        )
