"""Rollen user / moderator / admin über Django-Gruppen.

- admin: Superuser (z. B. das Bootstrap-Konto aus DEVELOPER_USERNAME) oder Gruppe „Admin“.
- moderator: Gruppe „Moderator“.
- user: alle anderen.
Moderatoren und Admins haben is_staff (Zugang zu /admin/). Welche Rechte die Gruppen haben, steht in
GROUP_PERMISSIONS und wird nach jedem migrate abgeglichen.

Zusätzlich die Rolle „Leitstelle“ (Gruppe DISPATCH_GROUP, unabhängig von user/moderator/admin): Nur Konten
mit dieser Rolle und Admins dürfen in einem Raum die Leitstelle besetzen (Recht moderation.take_dispatch).
Admins vergeben und entziehen sie (set_dispatch_role).
"""
from django.db import transaction

from moderation import audit
from moderation.errors import ModerationError
from moderation.models import ModerationEvent

USER, MODERATOR, ADMIN = 'user', 'moderator', 'admin'
ROLES = {USER: 'Spieler', MODERATOR: 'Moderator', ADMIN: 'Admin'}
GROUP_NAMES = {MODERATOR: 'Moderator', ADMIN: 'Admin'}
DISPATCH_GROUP = 'Leitstelle'
DISPATCH_PERMISSION = 'moderation.take_dispatch'

MODERATOR_PERMISSIONS = [
    'accounts.view_user',
    'moderation.view_ban',
    'moderation.ban_user',
    'moderation.lift_ban',
    'moderation.view_moderationevent',
    'moderation.view_rooms',
    'moderation.view_nutzungstag',
    'moderation.kick_player',
    'moderation.close_room',
    'moderation.take_over_dispatch',
]
GROUP_PERMISSIONS = {
    MODERATOR: MODERATOR_PERMISSIONS,
    ADMIN: MODERATOR_PERMISSIONS + [
        'accounts.change_user',
        DISPATCH_PERMISSION,
        'accounts.delete_user',
        'moderation.assign_roles',
        'admin.view_logentry',
    ],
}


def ensure_role_groups(**kwargs):
    """Gruppen anlegen und ihre Rechte genau auf GROUP_PERMISSIONS setzen (post_migrate)."""
    from django.contrib.auth.models import Group, Permission

    groups = {**{name: GROUP_PERMISSIONS[role] for role, name in GROUP_NAMES.items()},
              DISPATCH_GROUP: [DISPATCH_PERMISSION]}
    for group_name, names in groups.items():
        group, _ = Group.objects.get_or_create(name=group_name)
        permissions = []
        for name in names:
            app_label, codename = name.split('.')
            permission = Permission.objects.filter(content_type__app_label=app_label, codename=codename).first()
            if permission:
                permissions.append(permission)
        group.permissions.set(permissions)


def role_of(user):
    if user is None or not user.is_authenticated:
        return USER
    if user.is_superuser:
        return ADMIN
    names = set(user.groups.values_list('name', flat=True))
    if GROUP_NAMES[ADMIN] in names:
        return ADMIN
    if GROUP_NAMES[MODERATOR] in names:
        return MODERATOR
    return USER


def check_may_moderate(actor, target, verb):
    """Niemand sich selbst; Moderatoren nur normale Spieler. `verb` z. B. 'sperren'."""
    if actor.pk == target.pk:
        raise ModerationError(f'Du kannst dich nicht selbst {verb}.')
    if role_of(target) != USER and role_of(actor) != ADMIN:
        raise ModerationError(f'Moderatoren dürfen keine Moderatoren oder Admins {verb}.')


def set_role(actor, target, role):
    """Rolle vergeben (nur Admins). Liefert die bisherige Rolle."""
    from django.contrib.auth.models import Group

    if not actor.has_perm('moderation.assign_roles'):
        raise ModerationError('Nur Admins dürfen Rollen vergeben.')
    if role not in ROLES:
        raise ModerationError('Unbekannte Rolle.')
    if actor.pk == target.pk:
        # Sonst könnte sich der letzte Admin versehentlich selbst entmachten.
        raise ModerationError('Du kannst deine eigene Rolle nicht ändern.')
    old = role_of(target)
    if old == role:
        raise ModerationError(f'{target.username} hat bereits die Rolle {ROLES[role]}.')
    with transaction.atomic():
        # Nur die Rang-Gruppen tauschen, die Rolle „Leitstelle“ bleibt.
        target.groups.remove(*Group.objects.filter(name__in=GROUP_NAMES.values()))
        if role in GROUP_NAMES:
            target.groups.add(Group.objects.get(name=GROUP_NAMES[role]))
        target.is_staff = role != USER
        if role != ADMIN:
            target.is_superuser = False
        target.save(update_fields=['is_staff', 'is_superuser'])
        audit.log(actor, ModerationEvent.ROLE, target=target, old=old, new=role)
    return old


def may_dispatch(user):
    """Darf die Leitstelle besetzen: Rolle „Leitstelle“ oder Admin."""
    return bool(user and user.is_authenticated and user.has_perm(DISPATCH_PERMISSION))


def has_dispatch_role(user):
    return user.groups.filter(name=DISPATCH_GROUP).exists()


def set_dispatch_role(actor, target, on):
    """Rolle „Leitstelle“ geben (on=True) oder entziehen (nur Admins). Liefert True, wenn sich etwas änderte."""
    from django.contrib.auth.models import Group

    if not actor.has_perm('moderation.assign_roles'):
        raise ModerationError('Nur Admins dürfen die Rolle Leitstelle vergeben.')
    if role_of(target) == ADMIN:
        raise ModerationError(f'{target.username} ist Admin und darf die Leitstelle ohnehin besetzen.')
    if has_dispatch_role(target) == bool(on):
        raise ModerationError(f'{target.username} hat die Rolle Leitstelle {"bereits" if on else "nicht"}.')
    group = Group.objects.get(name=DISPATCH_GROUP)
    with transaction.atomic():
        if on:
            target.groups.add(group)
        else:
            target.groups.remove(group)
        audit.log(actor, ModerationEvent.ROLE, target=target, old='Leitstelle' if not on else '–',
                  new='Leitstelle' if on else 'ohne Leitstelle')
    return True
