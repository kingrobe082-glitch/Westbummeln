from django.contrib import admin
from django.urls import path

from accounts import views as account_views
from datenschutz import views as datenschutz_views
from game import views as game_views
from moderation import views as moderation_views
from westbummeln import pwa, seo

urlpatterns = [
    path('', game_views.index, name='index'),
    path('index.html', game_views.index),
    path('api', game_views.api, name='api'),
    path('rooms', game_views.room_list, name='room_list'),
    path('developer', game_views.developer, name='developer'),
    path('konten', moderation_views.accounts, name='konten'),
    path('statistik', moderation_views.statistics, name='statistik'),
    path('account', account_views.account, name='account'),
    path('account/export', datenschutz_views.export, name='account_export'),
    path('datenschutz', datenschutz_views.privacy, name='datenschutz'),
    path('auth/discord', account_views.discord_start, name='discord_start'),
    path('auth/discord/callback', account_views.discord_callback, name='discord_callback'),
    path('admin/', admin.site.urls),
    path('robots.txt', seo.robots_txt, name='robots_txt'),
    path('sitemap.xml', seo.sitemap_xml, name='sitemap_xml'),
    path('manifest.webmanifest', pwa.manifest, name='manifest'),
    path('sw.js', pwa.service_worker, name='service_worker'),
    path('offline', pwa.offline, name='offline'),
    path('favicon.ico', pwa.root_file, {'name': 'favicon.ico'}),
    path('apple-touch-icon.png', pwa.root_file, {'name': 'apple-touch-icon.png'}),
]

handler404 = 'westbummeln.views.not_found'
handler500 = 'westbummeln.views.server_error'
