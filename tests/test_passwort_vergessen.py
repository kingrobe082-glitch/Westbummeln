"""Passwort vergessen (Link per E-Mail) und E-Mail-Adresse hinterlegen (accounts/email_reset.py)."""
import re

import pytest
from django.core import mail

from accounts.models import User

PW = 'Funkgeraet-42'


@pytest.fixture(autouse=True)
def mail_on(settings):
    settings.MAIL_ENABLED = True
    settings.EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'


@pytest.fixture
def konto(game_client):
    c = game_client()
    assert c.account('register', name='Florian1', password=PW).status_code == 200
    User.objects.filter(username='Florian1').update(email='florian@example.com')
    return c


def link_code(key):
    return re.search(rf'[?&]{key}=([^\s&]+)', mail.outbox[-1].body).group(1)


def test_reset_link_setzt_neues_passwort_und_meldet_an(konto, game_client):
    gast = game_client()
    response = gast.account('password_reset', name='florian1')
    assert response.status_code == 200 and response.json() == {'sent': True}
    assert mail.outbox[-1].to == ['florian@example.com']
    code = link_code('reset')
    response = gast.account('password_reset_confirm', code=code, password='Neues-Passwort-7')
    assert response.status_code == 200, response.json()
    assert response.json()['name'] == 'Florian1'
    user = User.objects.get(username='Florian1')
    assert user.check_password('Neues-Passwort-7')
    # Der Link gilt nur einmal, die alte Sitzung ist abgemeldet.
    again = gast.account('password_reset_confirm', code=code, password='Noch-eins-8888')
    assert again.status_code == 400 and 'ungültig' in again.json()['error']
    assert konto.client.get('/account').json()['name'] is None


def test_reset_auch_ueber_email_adresse(konto, game_client):
    game_client().account('password_reset', name='Florian@Example.com')
    assert len(mail.outbox) == 1


def test_unbekanntes_konto_gleiche_antwort_ohne_mail(game_client):
    c = game_client()
    response = c.account('password_reset', name='gibtsnicht')
    assert response.status_code == 200 and response.json() == {'sent': True}
    assert mail.outbox == []


def test_konto_ohne_email_bekommt_keine_mail(konto, game_client):
    User.objects.filter(username='Florian1').update(email=None)
    assert game_client().account('password_reset', name='Florian1').json() == {'sent': True}
    assert mail.outbox == []


def test_falscher_code_und_schwaches_passwort(konto, game_client):
    gast = game_client()
    assert gast.account('password_reset_confirm', code='xx.yy', password='Neues-Passwort-7').status_code == 400
    gast.account('password_reset', name='Florian1')
    response = gast.account('password_reset_confirm', code=link_code('reset'), password='kurz')
    assert response.status_code == 400 and '8 Zeichen' in response.json()['error']


def test_ohne_mailversand_abgeschaltet(settings, game_client):
    settings.MAIL_ENABLED = False
    response = game_client().account('password_reset', name='Florian1')
    assert response.status_code == 400 and 'nicht eingerichtet' in response.json()['error']
    assert game_client().client.get('/account').json()['mailEnabled'] is False


def test_reset_anfragen_sind_begrenzt(settings, game_client):
    settings.RATE_LIMITS = {**settings.RATE_LIMITS, 'mail': '2/h'}
    c = game_client()
    codes = [c.account('password_reset', name='x').status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_email_hinterlegen_mit_bestaetigungslink(konto, game_client):
    User.objects.filter(username='Florian1').update(email=None)
    response = konto.account('email_set', email='neu@example.com', password=PW)
    assert response.status_code == 200 and response.json() == {'email': 'sent'}
    assert User.objects.get(username='Florian1').email is None  # erst nach Bestätigung
    assert mail.outbox[-1].to == ['neu@example.com']
    response = game_client().account('email_confirm', code=link_code('email'))
    assert response.status_code == 200
    assert User.objects.get(username='Florian1').email == 'neu@example.com'
    assert konto.client.get('/account').json()['email'] == 'neu@example.com'


def test_email_aendern_braucht_passwort_und_anmeldung(konto, game_client):
    response = konto.account('email_set', email='neu@example.com', password='falsch-falsch')
    assert response.status_code == 400 and 'Passwort' in response.json()['error']
    assert game_client().account('email_set', email='neu@example.com', password=PW).status_code == 401


def test_email_entfernen_und_fremde_adresse(konto, game_client):
    other = game_client()
    other.account('register', name='Zweite', password=PW)
    User.objects.filter(username='Zweite').update(email='zweite@example.com')
    response = konto.account('email_set', email='zweite@example.com', password=PW)
    assert response.status_code == 400 and 'anderen Konto' in response.json()['error']
    assert konto.account('email_set', email='', password=PW).json() == {'email': 'removed'}
    assert User.objects.get(username='Florian1').email is None


def test_falscher_bestaetigungslink(game_client):
    response = game_client().account('email_confirm', code='kaputt')
    assert response.status_code == 400 and 'ungültig' in response.json()['error']
