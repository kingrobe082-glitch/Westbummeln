"""Middleware der Moderation (in settings.MIDDLEWARE nach AuthenticationMiddleware)."""
import logging
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import logout
from django.db import DatabaseError
from django.http import HttpResponse
from django.utils import timezone

from moderation import statistik
from moderation.bans import check_not_banned
from moderation.errors import BannedError
from westbummeln.security import over_limit
from westbummeln.views import json_reply

ADMIN_PREFIX = '/admin/'
logger = logging.getLogger(__name__)


def ban_guard(get_response):
    """Gesperrte Konten mit noch gültiger Sitzung abmelden.

    Eine Sperre beendet die Sitzungen schon über session_version; dies ist die zweite Sicherung
    (z. B. für eine Sitzung, die genau während des Sperrens entstand). /api und /admin/ antworten mit
    der Sperrmeldung, andere Seiten laufen als abgemeldeter Besucher weiter."""

    def middleware(request):
        user = getattr(request, 'user', None)
        if user is not None and user.is_authenticated:
            try:
                check_not_banned(user)
            except BannedError as error:
                logout(request)
                if request.path == '/api':
                    return json_reply({'error': str(error), 'banned': True}, 403)
                if request.path.startswith(ADMIN_PREFIX):
                    return HttpResponse(str(error), status=403, content_type='text/plain; charset=utf-8')
        return get_response(request)

    return middleware


def admin_guard(get_response):
    """Für /admin/: IP-Limit auf schreibende Anfragen und Uhrzeiten in deutscher Ortszeit."""

    def middleware(request):
        if not request.path.startswith(ADMIN_PREFIX):
            return get_response(request)
        if request.method == 'POST' and over_limit(request, 'moderation'):
            return HttpResponse('Zu viele Anfragen. Bitte warte kurz und versuche es dann erneut.',
                                status=429, content_type='text/plain; charset=utf-8')
        timezone.activate(ZoneInfo(settings.DISPLAY_TIME_ZONE))
        try:
            return get_response(request)
        finally:
            timezone.deactivate()

    return middleware


def statistik_speichern(get_response):
    """Nach einer Anfrage höchstens einmal pro Minute die Nutzungszähler speichern (moderation/statistik.py).

    Ein Fehler dabei darf die Antwort nie kaputtmachen; geloggt wird nur der Fehlertyp."""

    def middleware(request):
        response = get_response(request)
        try:
            statistik.speichern()
        except DatabaseError as error:
            logger.warning('Nutzungsstatistik konnte nicht gespeichert werden (%s).', type(error).__name__)
        return response

    return middleware
