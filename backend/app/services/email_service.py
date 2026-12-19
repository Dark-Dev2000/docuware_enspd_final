"""E-mail de verification institutionnel.

DEV_LOG_VERIFICATION_LINK=true (dev) : le backend N'appelle PAS le SMTP et logue
le lien de verification complet dans stdout (ex. http://localhost:5173/verification?token=...).
DEV_LOG_VERIFICATION_LINK=false : envoi reel via SMTP_* (Mailpit en dev : localhost:1025).
"""
import asyncio
import logging
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings

logger = logging.getLogger("ged_enspd.email")


def _construire_message(*, destinataire: str, lien: str) -> EmailMessage:
    message = EmailMessage()
    message["From"] = get_settings().smtp_from
    message["To"] = destinataire
    message["Subject"] = "GED ENSPD - Verification de votre e-mail institutionnel"
    message.set_content(
        "Bonjour,\n\n"
        "Pour activer votre compte GED ENSPD, veuillez verifier votre adresse e-mail "
        "institutionnelle en ouvrant le lien ci-dessous (valable 48 heures) :\n\n"
        f"{lien}\n\n"
        "Si vous n'etes pas a l'origine de cette inscription, ignorez cet e-mail.\n\n"
        "- L'equipe GED ENSPD (ENSPD - Universite de Douala)\n"
    )
    return message


def _envoyer_via_smtp(message: EmailMessage) -> None:
    reglages = get_settings()
    with smtplib.SMTP(reglages.smtp_host, reglages.smtp_port, timeout=15) as smtp:
        if reglages.smtp_starttls:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
        if reglages.smtp_user:
            smtp.login(reglages.smtp_user, reglages.smtp_password)
        smtp.send_message(message)


async def envoyer_email_verification(destinataire: str, token: str) -> None:
    reglages = get_settings()
    lien = f"{reglages.email_verify_base_url}?token={token}"

    if reglages.dev_log_verification_link:
        # Comportement dev obligatoire : AUCUN appel SMTP, lien complet dans les logs stdout.
        logger.warning(
            "DEV_LOG_VERIFICATION_LINK=true — SMTP non appele. "
            "Lien de verification e-mail : %s",
            lien,
        )
        return

    try:
        await asyncio.to_thread(_envoyer_via_smtp, _construire_message(destinataire=destinataire, lien=lien))
    except Exception:
        # L'inscription reste valide meme si le SMTP est indisponible ; l'erreur est loguee.
        logger.exception("Echec de l'envoi SMTP du lien de verification vers %s", destinataire)
