from django.contrib import admin
from django.urls import include, path

from podteks.views import admin_theme_css, brand_logo, brand_mark, favicon

urlpatterns = [
    path("admin/theme.css", admin_theme_css, name="admin-theme-css"),
    path("brand/podteks-mark.png", brand_mark, name="brand-mark"),
    path("brand/podteks-logo-header.png", brand_logo, name="brand-logo"),
    path("favicon.png", favicon, name="favicon"),
    path("admin/", admin.site.urls),
    path("", include("podteks.urls")),
]
