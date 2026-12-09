import logging
import re
import time

from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie

from game import aao, einsaetze, engine, flotte, monitor, raumvorlage, rooms, telefon
from moderation import roles
from westbummeln import seo
from westbummeln.security import ip_limit
from westbummeln.views import BAD_REQUEST, account_id, json_reply, not_found, read_json

logger = logging.getLogger(__name__)

ROOM_RE = re.compile(r'[A-Z0-9-]{2,16}')
DISPATCH_ONLY = 'Die Leitstelle dürfen nur Spieler mit der Rolle „Leitstelle“ oder Admins besetzen.'


@ensure_csrf_cookie
def index(request):
    # Feste Daten gehen einmal mit der Seite, nicht mit jeder Abfrage: AAO-Stichwörter und Flotte
    # (Einheiten, Standort-Schilder).
    # art: Stichwort taugt als „Einsatzart wie …“ für eigene Stichworte (Raumeinstellungen → AAO).
    aao_liste = [{**s, 'art': s['key'] in einsaetze.AAO_ART} for s in aao.frontend_liste()]
    response = render(request, 'index.html', {'aao': aao_liste, 'flotte': flotte.frontend_daten(),
                                              'ki_stichworte': engine.ki_stichworte(), 'telefon': telefon.kontakte(),
                                              'notruf_fragen': telefon.NOTRUF_FRAGEN,
                                              'monitor': monitor.optionen(),
                                              'seo': seo.head(request)})
    response['Cache-Control'] = 'no-cache'
    return response


@never_cache
@ip_limit('api')
def api(request):
    if request.method != 'POST':
        return not_found(request)
    if request.content_type != 'application/json':
        return json_reply({'error': 'JSON erforderlich'}, 415)
    action = code = None  # fürs Fehlerlog
    try:
        data = read_json(request, 'Anfrage zu groß')
        action = data.get('action')
        code = str(data.get('room') or '').upper().strip()
        if action != 'create_room' and not ROOM_RE.fullmatch(code):
            raise ValueError('Ungültiger Raumcode')
        user = request.user
        if not user.is_authenticated:
            return json_reply({'error': 'Sitzung abgelaufen – bitte anmelden.'}, 401)
        # Leitstelle besetzen nur mit der Rolle „Leitstelle“ oder als Admin (moderation/roles.py).
        if action == 'take_ls' and not roles.may_dispatch(user):
            raise ValueError(DISPATCH_ONLY)
        # Besetzte Leitstelle übernehmen dürfen Moderatoren und Admins. Nur bei Bedarf prüfen:
        # /api wird von jedem Spieler mehrmals pro Sekunde abgefragt.
        can_take_over = action == 'take_ls' and user.has_perm('moderation.take_over_dispatch')
        # Admins (Superuser oder Gruppe „Admin“) verwalten den öffentlichen Raum; geprüft nur beim Beitreten.
        site_admin = action == 'join' and roles.role_of(user) == roles.ADMIN
        now = time.time()
        # Gespeicherte Raumeinstellungen nur beim Erstellen lesen (Datenbank außerhalb der Raum-Sperre).
        vorlage = user.raum_einstellungen if action == 'create_room' else None
        merken = None
        with rooms.lock:
            rooms.sweep(now)
            if action == 'create_room':
                result = rooms.create_room(user.pk, user.username, can_take_over, now, vorlage)
            else:
                r = rooms.get_room(code)
                engine.clean_offline(r, now)
                engine.update(r, now)
                result = rooms.handle(r, data, user.pk, user.username, can_take_over, now, site_admin)
                if action == 'settings' and r['owner_account'] == user.pk:
                    merken = raumvorlage.exportieren(r)
            # Antwort noch unter der Sperre serialisieren, damit kein anderer Thread dazwischenfunkt.
            response = json_reply(result)
        if merken is not None and merken != user.raum_einstellungen:
            user.raum_einstellungen = merken
            user.save(update_fields=['raum_einstellungen'])
        return response
    except rooms.KickedError as error:
        return json_reply({'error': str(error), 'kicked': True}, 403)
    except ValueError as error:
        # Bewusst geworfen, mit deutscher Meldung für den Spieler.
        return json_reply({'error': str(error)}, 400)
    except (KeyError, TypeError, AttributeError):
        # Unerwartete Form der Anfrage: Pythons Fehlertext bleibt im Log.
        logger.warning('Ungültige Anfrage an /api (Aktion %r, Raum %r, Konto %s)', str(action)[:40], code,
                       account_id(request), exc_info=True)
        return json_reply({'error': BAD_REQUEST}, 400)
    except Exception:
        logger.exception('Serverfehler in /api (Aktion %r, Raum %r, Konto %s)', str(action)[:40], code,
                         account_id(request))
        return json_reply({'error': 'Serverfehler'}, 500)


@never_cache
@ip_limit('api')
def room_list(request):
    """Offene Räume für die Startseite (nur angemeldet)."""
    if request.method != 'GET':
        return not_found(request)
    if not request.user.is_authenticated:
        return json_reply({'error': 'Bitte anmelden.'}, 401)
    return json_reply({'rooms': rooms.lobby(request.user.pk, time.time())})


@never_cache
def developer(request):
    if request.method != 'GET':
        return not_found(request)
    if not request.user.has_perm('moderation.view_rooms'):
        return json_reply({'error': 'Zugang nur für Moderation und Admins.'}, 403)
    return json_reply({**rooms.activity(), 'online': rooms.online_players(time.time())})
