"""Suchmaschinen: robots.txt, sitemap.xml und die Angaben im Kopf der Startseite.

Damit „Westbummeln“ und „Planspiel“ die Seite finden: Titel, Beschreibung, kanonische Adresse,
Open-Graph-Vorschau und strukturierte Daten (schema.org) in templates/index.html. Die Seite muss
zusätzlich einmal in der Google Search Console (und ggf. Bing Webmaster Tools) angemeldet werden;
den Bestätigungscode setzt man in der .env (GOOGLE_SITE_VERIFICATION, BING_SITE_VERIFICATION).
"""
import json

from django.conf import settings
from django.http import HttpResponse
from django.templatetags.static import static
from django.utils.safestring import mark_safe

from westbummeln.views import not_found

NAME = 'Westbummeln'
TITLE = 'Westbummeln – Feuerwehr-Planspiel und Leitstellen-Simulation im Multiplayer'
DESCRIPTION = ('Westbummeln ist ein kostenloses Feuerwehr-Planspiel im Browser: Leitstelle und Gruppenführer '
               'spielen gemeinsam Einsätze, Alarmierung nach AAO und Funk – im Multiplayer, ohne Installation.')
# Seiten für Suchmaschinen. Alles andere (Spiel-API, Konten, Admin) ist für sie uninteressant.
PAGES = ['/', '/datenschutz']
DISALLOW = ['/admin/', '/api', '/account', '/konten', '/statistik', '/developer', '/rooms', '/auth/']


def base_url(request):
    return request.build_absolute_uri('/').rstrip('/')


def _text(body, content_type='text/plain; charset=utf-8'):
    response = HttpResponse(body, content_type=content_type)
    response['Cache-Control'] = 'public, max-age=3600'
    return response


def robots_txt(request):
    if request.method not in ('GET', 'HEAD'):
        return not_found(request)
    lines = ['User-agent: *', 'Allow: /', *(f'Disallow: {path}' for path in DISALLOW), '',
             f'Sitemap: {base_url(request)}/sitemap.xml', '']
    return _text('\n'.join(lines))


def sitemap_xml(request):
    if request.method not in ('GET', 'HEAD'):
        return not_found(request)
    base = base_url(request)
    urls = ''.join(f'<url><loc>{base}{path}</loc></url>' for path in PAGES)
    body = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n')
    return _text(body, 'application/xml; charset=utf-8')


def head(request):
    """Kontext für den Seitenkopf der Startseite."""
    base = base_url(request)
    image = request.build_absolute_uri(static('icons/icon-512.png'))
    data = {
        '@context': 'https://schema.org',
        '@graph': [
            {'@type': 'WebSite', 'name': NAME, 'alternateName': ['Planspiel Westbummeln', 'Westbummeln Planspiel',
                                                                 'Leitstelle Westbummeln'], 'url': base + '/'},
            {'@type': 'VideoGame', 'name': NAME, 'alternateName': 'Westbummeln Planspiel', 'url': base + '/',
             'description': DESCRIPTION, 'inLanguage': 'de', 'genre': ['Simulation', 'Planspiel'],
             'playMode': 'MultiPlayer', 'gamePlatform': 'Webbrowser', 'applicationCategory': 'Game',
             'operatingSystem': 'Webbrowser', 'isAccessibleForFree': True,
             'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'EUR'},
             'image': image},
        ],
    }
    # „</“ maskieren, damit nichts aus den Daten den <script>-Block beenden kann.
    json_ld = json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
    return {
        'title': TITLE,
        'description': DESCRIPTION,
        'canonical': base + '/',
        'image': image,
        'json_ld': mark_safe(json_ld),  # selbst erzeugtes JSON, oben maskiert
        'google_verification': settings.GOOGLE_SITE_VERIFICATION,
        'bing_verification': settings.BING_SITE_VERIFICATION,
    }
