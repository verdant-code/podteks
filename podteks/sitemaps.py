from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from podteks.models import Category, Episode, Source


class EpisodeSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.8

    def items(self):
        return Episode.objects.filter(editorial_state=Episode.EditorialState.PUBLISHED, published_timestamp__isnull=False)

    def lastmod(self, obj):
        return obj.updated_at


class CategorySitemap(Sitemap):
    changefreq = "daily"
    priority = 0.6

    def items(self):
        return Category.objects.filter(is_active=True, episodes__editorial_state=Episode.EditorialState.PUBLISHED).distinct()


class SourceSitemap(Sitemap):
    changefreq = "weekly"
    priority = 0.5

    def items(self):
        return Source.objects.filter(is_active=True, episodes__editorial_state=Episode.EditorialState.PUBLISHED).distinct()


class StaticSitemap(Sitemap):
    priority = 0.4
    changefreq = "monthly"

    def items(self):
        return ["home", "about", "contact", "correction", "copyright", "privacy", "terms"]

    def location(self, item):
        return reverse(item)


sitemaps = {"episodes": EpisodeSitemap, "categories": CategorySitemap, "sources": SourceSitemap, "static": StaticSitemap}
