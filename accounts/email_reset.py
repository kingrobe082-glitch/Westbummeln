"""Passwort vergessen (Link per E-Mail) und E-Mail-Adresse hinterlegen (mit Bestätigungslink).

Versand über SMTP aus den Umgebungsvariablen EMAIL_* (westbummeln/settings.py). Ohne EMAIL_HOST ist die
Funktion aus (settings.MAIL_ENABLED); lokal mit DEBUG landen die Mails in der Konsole.

Der Reset-Link trägt Djangos Passwort-Reset-Token: Er gilt PASSWORD_RESET_TIMEOUT Sekunden und wird
ungültig, sobald das Passwort geändert oder das Konto benutzt wurde. Ob es ein Konto gibt, verrät die
Antwort nicht.
"""
import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.mail import send_mail
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from accounts import services

logger = logging.getLogger(__name__)

EMAIL_SALT = 'westbummeln.accounts.email-bestaetigen'
EMAIL_MAX_AGE = 24 * 3600
OFF = 'Passwort-Zurücksetzen per E-Mail ist gerade nicht eingerichtet. Bitte wende dich an einen Admin.'
BAD_LINK = 'Der Link ist ungültig oder abgelaufen. Bitte fordere einen neuen an.'


def _require_mail():
    if not settings.MAIL_ENABLED:
        raise ValueError(OFF)


def _send(subject, text, to):
    """Mail schicken; Fehler nur ins Log (ohne Adresse), der Spieler bekommt dieselbe Antwort."""
    try:
        send_mail(f'Westbummeln: {subject}', text, None, [to])
        return True
    except Exception:
        logger.exception('E-Mail-Versand fehlgeschlagen (%s)', subject)
        return False


def request_password_reset(request, data):
    """Link zum Zurücksetzen an die E-Mail des Kontos schicken (Benutzername oder E-Mail-Adresse)."""
    _require_mail()
    login = str(data.get('name', '')).strip()
    if not login or len(login) > 254:
        raise ValueError('Bitte gib deinen Benutzernamen oder deine E-Mail-Adresse ein.')
    users = get_user_model().objects
    user = (users.filter(email=login.lower()) if '@' in login else users.filter(username__iexact=login)).first()
    if not user or not user.email or not user.is_active:
        return
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    link = request.build_absolute_uri(f'/?reset={uid}.{default_token_generator.make_token(user)}')
    minutes = settings.PASSWORD_RESET_TIMEOUT // 60
    _send('Passwort zurücksetzen',
          f'Hallo {user.username},\n\nüber diesen Link setzt du ein neues Passwort für Westbummeln '
          f'(gültig {minutes} Minuten, nur einmal):\n\n{link}\n\n'
          'Wenn du das nicht angefordert hast, ignoriere diese E-Mail – dein Passwort bleibt unverändert.\n',
          user.email)


def confirm_password_reset(data):
    """Neues Passwort mit dem Link-Code setzen. Alle Sitzungen enden; liefert das Konto zum Anmelden."""
    code = str(data.get('code', ''))
    password = data.get('password')
    uid, _, token = code.partition('.')
    try:
        user = get_user_model().objects.get(pk=force_str(urlsafe_base64_decode(uid)))
    except (ValueError, TypeError, OverflowError, get_user_model().DoesNotExist):
        raise ValueError(BAD_LINK) from None
    if not token or not default_token_generator.check_token(user, token):
        raise ValueError(BAD_LINK)
    services.check_password_input(password)
    if len(password) < 8:
        raise ValueError('Das Passwort braucht mindestens 8 Zeichen.')
    services.check_new_password(password, user)
    user.set_password(password)
    user.save(update_fields=['password'])
    services.logout_everywhere(user)
    user.refresh_from_db()
    return user


def request_email_change(request, data):
    """Angemeldet: E-Mail-Adresse hinterlegen (Bestätigungslink an die neue Adresse) oder entfernen.

    Mit Passwortkonto ist das Passwort nötig, damit eine fremde, offene Sitzung die Adresse nicht
    umbiegen kann. Liefert 'sent' oder 'removed'."""
    user = request.user
    if user.has_usable_password():
        password = data.get('password')
        services.check_password_input(password)
        if not user.check_password(password):
            raise ValueError('Das Passwort stimmt nicht.')
    email = str(data.get('email') or '').strip().lower()
    if not email:
        user.email = None
        user.save(update_fields=['email'])
        return 'removed'
    _require_mail()
    if len(email) > 254 or not services.EMAIL_RE.fullmatch(email):
        raise ValueError('Bitte gib eine gültige E-Mail-Adresse ein.')
    if get_user_model().objects.filter(email=email).exclude(pk=user.pk).exists():
        raise ValueError('Diese E-Mail-Adresse gehört schon zu einem anderen Konto.')
    token = signing.dumps({'u': user.pk, 'e': email}, salt=EMAIL_SALT, compress=True)
    link = request.build_absolute_uri(f'/?email={token}')
    _send('E-Mail-Adresse bestätigen',
          f'Hallo {user.username},\n\nbestätige mit diesem Link (24 Stunden gültig), dass diese Adresse zu '
          f'deinem Westbummeln-Konto gehört. Sie dient nur für „Passwort vergessen“.\n\n{link}\n\n'
          'Wenn du das nicht warst, ignoriere diese E-Mail.\n', email)
    return 'sent'


def confirm_email(data):
    """E-Mail-Adresse aus dem Bestätigungslink übernehmen. Liefert die Adresse."""
    try:
        value = signing.loads(str(data.get('code', '')), salt=EMAIL_SALT, max_age=EMAIL_MAX_AGE)
        user = get_user_model().objects.get(pk=value['u'])
        email = value['e']
    except (signing.BadSignature, KeyError, TypeError, get_user_model().DoesNotExist):
        raise ValueError('Der Bestätigungslink ist ungültig oder abgelaufen.') from None
    if get_user_model().objects.filter(email=email).exclude(pk=user.pk).exists():
        raise ValueError('Diese E-Mail-Adresse gehört inzwischen zu einem anderen Konto.')
    user.email = email
    user.save(update_fields=['email'])
    return email
