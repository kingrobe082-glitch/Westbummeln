"""Kontenverwaltung im Spiel (Feld „Serverübersicht“): Konten suchen, sperren, entsperren und löschen.

Sperren und Entsperren laufen über moderation.bans (gleiche Regeln wie im Admin). Löschen dürfen nur Admins
(Recht accounts.delete_user); Superuser-Konten lassen sich hier nicht löschen, nur über den Server.
"""
from django.contrib.auth import get_user_model
from django.db.models import Q

from datenschutz.services import erase_account
from moderation import audit, bans
from moderation.errors import ModerationError
from moderation.models import ModerationEvent
from moderation.roles import ADMIN, ROLES, check_may_moderate, has_dispatch_role, role_of

LIMIT = 25
QUERY_MAX = 64


def find(name):
    """Konto zum Benutzernamen (Groß-/Kleinschreibung egal) oder ModerationError."""
    name = str(name or '').strip()
    user = get_user_model().objects.filter(username__iexact=name).first() if name else None
    if user is None:
        raise ModerationError('Dieses Konto gibt es nicht (mehr).')
    return user


def _date(value):
    return bans.local_time(value).strftime('%d.%m.%Y') if value else None


def _login_type(user):
    kinds = [label for label, used in (('Passwort', user.has_usable_password()), ('Google', user.google_sub),
                                       ('Discord', user.discord_sub)) if used]
    return ' + '.join(kinds) or '–'


def _may(actor, target, verb):
    try:
        check_may_moderate(actor, target, verb)
    except ModerationError:
        return False
    return True


def describe(actor, user):
    """Eintrag für die Liste. Ohne E-Mail und Konto-ID; was der Akteur mit dem Konto darf, steht dabei."""
    ban = bans.active_ban(user)
    role = role_of(user)
    may_moderate = _may(actor, user, 'sperren')
    return {
        'name': user.username,
        'role': ROLES[role],
        'login': _login_type(user),
        'joined': _date(user.date_joined),
        'lastLogin': _date(user.last_login),
        'banned': ban is not None,
        'banEnd': bans.format_end(ban.ends_at) if ban else None,
        'banReason': ban.reason if ban else None,
        'self': actor.pk == user.pk,
        'canBan': may_moderate and actor.has_perm('moderation.ban_user'),
        'canUnban': may_moderate and actor.has_perm('moderation.lift_ban'),
        'canDelete': may_moderate and actor.has_perm('accounts.delete_user') and not user.is_superuser,
        'dispatch': role == ADMIN or has_dispatch_role(user),
        'canDispatchRole': role != ADMIN and actor.has_perm('moderation.assign_roles'),
    }


def search(actor, query):
    """Konten, deren Name den Suchtext enthält (leer: die zuletzt angelegten). Höchstens LIMIT."""
    if not actor.has_perm('accounts.view_user'):
        raise ModerationError('Dir fehlt die Berechtigung, Konten anzusehen.')
    query = str(query or '').strip()[:QUERY_MAX]
    users = get_user_model().objects.all()
    if query:
        users = users.filter(Q(username__icontains=query)).order_by('username')
    else:
        users = users.order_by('-date_joined', '-pk')
    return [describe(actor, user) for user in users[:LIMIT]]


def named(actor, names):
    """Konten mit genau diesen Namen (Spieler eines Raums), höchstens LIMIT, in der Reihenfolge der Namen."""
    if not actor.has_perm('accounts.view_user'):
        raise ModerationError('Dir fehlt die Berechtigung, Konten anzusehen.')
    wanted = list(dict.fromkeys(str(n).strip()[:QUERY_MAX] for n in names if str(n).strip()))[:LIMIT]
    found = {user.username.lower(): user
             for user in get_user_model().objects.filter(username__in=wanted)}
    return [describe(actor, found[name.lower()]) for name in wanted if name.lower() in found]


def delete_user(actor, target, confirm):
    """Konto endgültig löschen (nur Admins). `confirm` muss der Benutzername sein."""
    if not actor.has_perm('accounts.delete_user'):
        raise ModerationError('Nur Admins dürfen Konten löschen.')
    check_may_moderate(actor, target, 'löschen')
    if target.is_superuser:
        raise ModerationError('Superuser-Konten lassen sich hier nicht löschen.')
    if str(confirm or '').strip().casefold() != target.username.casefold():
        raise ModerationError('Bitte gib zur Bestätigung genau den Benutzernamen ein. Nichts wurde gelöscht.')
    audit.log(actor, ModerationEvent.DELETE, target=target, role=ROLES[role_of(target)])
    erase_account(target)
