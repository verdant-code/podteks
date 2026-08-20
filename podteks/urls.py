from django.contrib.sitemaps.views import sitemap
from django.urls import path

from podteks import views
from podteks.sitemaps import sitemaps

urlpatterns = [
    path("", views.home, name="home"),
    path("health/", views.health, name="health"),
    path("s/<str:code>/", views.episode_share, name="episode-share"),
    path("kategori/<slug:slug>/", views.category_detail, name="category-detail"),
    path("episode/<slug:slug>/", views.episode_detail, name="episode-detail"),
    path("sumber/<int:pk>/", views.source_detail, name="source-detail"),
    path("cari/", views.search, name="search"),
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap"),
    path("robots.txt", views.robots, name="robots"),
    path("feed/", views.feed, name="feed"),
    path("tentang/", views.static_page, {"page": "about"}, name="about"),
    path("kontak/", views.static_page, {"page": "contact"}, name="contact"),
    path("koreksi/", views.static_page, {"page": "correction"}, name="correction"),
    path("hak-cipta/", views.static_page, {"page": "copyright"}, name="copyright"),
    path("privasi/", views.static_page, {"page": "privacy"}, name="privacy"),
    path("syarat/", views.static_page, {"page": "terms"}, name="terms"),
]
