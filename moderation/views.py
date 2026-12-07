"""Kontenverwaltung im Spiel: GET /konten?q= sucht (?namen=a,b: genau diese Konten, z. B. die Spieler eines Raums),
POST /konten sperrt, entsperrt, löscht oder vergibt die Rolle „Leitstelle“.

Zugang für Moderation und Admins; was wer darf, prüfen moderation.konten und moderation.bans.
"""
import logging

from django.views.decorators.cache import never_cache

from moderation import bans, konten, roles, statistik
from moderation.errors import ModerationError
from westbummeln.security import over_limit, too_many_requests
from westbummeln.views import BAD_REQUEST, account_id, json_reply, not_found, read_json

logger = logging.getLogger(__name__)
ACTIONS = ('ban', 'unban', 'delete', 'dispatch')


@never_cache
def accounts(request):
    if request.method not in ('GET', 'POST'):
        return not_found(request)
    if not request.user.is_authenticated:
        return json_reply({'error': 'Sitzung abgelaufen – bitte anmelden.'}, 401)
    if not request.user.has_perm('moderation.view_rooms'):
        return json_reply({'error': 'Zugang nur für Moderation und Admins.'}, 403)
    if over_limit(request, 'moderation' if request.method == 'POST' else 'api'):
        return too_many_requests()
    try:
        if request.method == 'GET':
            if 'namen' in request.GET:
                return json_reply({'accounts': konten.named(request.user, request.GET['namen'].split(','))})
            return json_reply({'accounts': konten.search(request.user, request.GET.get('q', ''))})
        if request.content_type != 'application/json':
            return json_reply({'error': 'JSON erforderlich'}, 415)
        data = read_json(request, 'Ungültige Anfragegröße')
        action = data.get('action')
        if action not in ACTIONS:
            raise ModerationError('Unbekannte Aktion.')
        target = konten.find(data.get('name'))
        if action == 'ban':
            ban = bans.ban_user(request.user, target, data.get('reason'), data.get('duration'))
            message = f'{target.username} ist gesperrt ({bans.format_end(ban.ends_at)}).'
        elif action == 'dispatch':
            on = data.get('on') is True
            roles.set_dispatch_role(request.user, target, on)
            message = (f'{target.username} darf jetzt die Leitstelle besetzen.' if on
                       else f'{target.username} hat die Rolle Leitstelle nicht mehr.')
        elif action == 'unban':
            bans.lift_ban(request.user, target)
            message = f'Sperre für {target.username} aufgehoben.'
        else:
            name = target.username
            konten.delete_user(request.user, target, data.get('confirm'))
            return json_reply({'message': f'Konto {name} gelöscht.', 'deleted': True})
        return json_reply({'message': message, 'account': konten.describe(request.user, target)})
    except ValueError as error:  # ModerationError und ungültiges JSON, mit deutscher Meldung
        return json_reply({'error': str(error)}, 400)
    except (KeyError, TypeError, AttributeError):
        logger.warning('Ungültige Anfrage an /konten (Konto %s)', account_id(request), exc_info=True)
        return json_reply({'error': BAD_REQUEST}, 400)


@never_cache
def statistics(request):
    """GET /statistik: Nutzungsstatistik (Moderation und Admins)."""
    if request.method != 'GET':
        return not_found(request)
    if not request.user.is_authenticated:
        return json_reply({'error': 'Sitzung abgelaufen – bitte anmelden.'}, 401)
    if not request.user.has_perm('moderation.view_nutzungstag'):
        return json_reply({'error': 'Zugang nur für Moderation und Admins.'}, 403)
    if over_limit(request, 'api'):
        return too_many_requests()
    return json_reply(statistik.bericht())
