"""Suchmaschinen: robots.txt, sitemap.xml und Kopfangaben der Startseite (westbummeln/seo.py)."""
import json
import re

import pytest
from django.test import Client

pytestmark = pytest.mark.django_db


def test_startseite_hat_titel_beschreibung_und_strukturierte_daten(settings):
    settings.GOOGLE_SITE_VERIFICATION = 'abc123'
    html = Client().get('/', HTTP_HOST='localhost').content.decode()
    assert re.search(r'<title>Westbummeln – Feuerwehr-Planspiel[^<]*</title>', html)
    assert 'Westbummeln ist ein kostenloses Feuerwehr-Planspiel' in html
    assert '<link rel="canonical" href="http://localhost/">' in html
    assert '<meta name="google-site-verification" content="abc123">' in html
    assert 'msvalidate.01' not in html
    daten = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html).group(1))
    namen = {eintrag['name'] for eintrag in daten['@graph']}
    assert namen == {'Westbummeln'}
    assert 'Planspiel Westbummeln' in daten['@graph'][0]['alternateName']


def test_robots_und_sitemap():
    robots = Client().get('/robots.txt', HTTP_HOST='localhost')
    assert robots['Content-Type'].startswith('text/plain')
    text = robots.content.decode()
    assert 'Allow: /' in text and 'Disallow: /admin/' in text and 'Disallow: /api' in text
    assert 'Sitemap: http://localhost/sitemap.xml' in text
    sitemap = Client().get('/sitemap.xml', HTTP_HOST='localhost').content.decode()
    assert '<loc>http://localhost/</loc>' in sitemap and '<loc>http://localhost/datenschutz</loc>' in sitemap
    assert Client().post('/robots.txt').status_code == 404
