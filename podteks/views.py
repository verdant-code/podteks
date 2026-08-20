from django.conf import settings
from django.contrib.syndication.views import Feed
from django.db import connection
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache

from podteks.models import Category, Episode, Source


def published_queryset():
    return Episode.objects.filter(
        editorial_state=Episode.EditorialState.PUBLISHED,
        published_timestamp__isnull=False,
    ).select_related("category", "source").prefetch_related("summary")


def home(request):
    episodes = published_queryset()
    return render(request, "home.html", {
        "featured": episodes.first(),
        "latest": episodes[1:9],
        "categories": Category.objects.filter(is_active=True),
        "page_title": "Ringkasan podcast yang layak dibaca",
        "meta_description": "Ringkasan podcast Indonesia yang singkat, berimbang, dan tetap terhubung ke sumber aslinya.",
    })


def category_detail(request, slug):
    category = get_object_or_404(Category, slug=slug, is_active=True)
    episodes = published_queryset().filter(category=category)
    return render(request, "archive.html", {
        "archive_title": category.name,
        "archive_description": category.description,
        "episodes": episodes,
        "page_title": category.seo_title or f"Podcast {category.name} | PodTeks",
        "meta_description": category.seo_description or category.description,
    })


def episode_detail(request, slug):
    episode = get_object_or_404(published_queryset(), slug=slug)
    related = published_queryset().filter(category=episode.category).exclude(pk=episode.pk)[:3]
    return render(request, "episode.html", {
        "episode": episode,
        "related": related,
        "share_text": episode.summary.headline[:210],
        "share_url": f"{settings.PUBLIC_SITE_URL}{episode.get_share_url()}",
        "page_title": episode.summary.headline,
        "meta_description": episode.summary.deck,
    })


def episode_share(request, code):
    try:
        if not code.isalnum():
            raise ValueError
        episode_id = int(code, 36)
    except ValueError as error:
        raise Http404("Share link not found.") from error

    episode = get_object_or_404(published_queryset(), pk=episode_id)
    return redirect(episode.get_absolute_url())


def source_detail(request, pk):
    source = get_object_or_404(Source, pk=pk, is_active=True)
    episodes = published_queryset().filter(source=source)
    return render(request, "archive.html", {
        "archive_title": source.display_name,
        "archive_description": "Ringkasan terbaru dari sumber yang dipantau PodTeks.",
        "episodes": episodes,
        "source": source,
        "page_title": f"{source.display_name} | PodTeks",
        "meta_description": f"Ringkasan episode dari {source.display_name} di PodTeks.",
    })


def search(request):
    query = request.GET.get("q", "").strip()[:100]
    episodes = published_queryset()
    if query:
        episodes = episodes.filter(Q(summary__headline__icontains=query) | Q(summary__overview__icontains=query) | Q(original_title__icontains=query) | Q(channel_name__icontains=query)).distinct()
    return render(request, "search.html", {
        "query": query,
        "episodes": episodes[:50],
        "page_title": f"Cari: {query}" if query else "Cari ringkasan",
        "meta_robots": "noindex,follow",
    })


def static_page(request, page):
    content = {
        "about": ("Tentang PodTeks", "PodTeks membantu pembaca memahami percakapan panjang tanpa menggantikan sumber aslinya."),
        "contact": ("Kontak", "Untuk pertanyaan editorial, kerja sama, atau laporan masalah, hubungi pengelola PodTeks melalui kanal kontak yang tercantum di halaman ini."),
        "correction": ("Koreksi", "Jika menemukan kesalahan, kirimkan URL halaman, bagian yang perlu diperbaiki, dan sumber pendukungnya. Ringkasan dapat diperbarui atau ditarik setelah ditinjau."),
        "copyright": ("Hak Cipta dan Takedown", "PodTeks menautkan dan menyematkan sumber asli. Permintaan hak cipta atau takedown dapat diajukan dengan menyertakan URL dan dasar permintaannya."),
        "privacy": ("Privasi", "PodTeks membatasi pengumpulan data pada kebutuhan operasional situs dan administrasi. Transkrip lengkap tidak ditampilkan kepada publik."),
        "terms": ("Syarat Penggunaan", "PodTeks adalah layanan ringkasan dan penemuan. Gunakan informasi sebagai bahan awal dan buka sumber asli untuk konteks lengkap."),
    }
    title, intro = content[page]
    return render(request, "static-page.html", {"page_title": title, "intro": intro, "page_key": page})


def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        import redis

        redis.Redis.from_url(settings.CELERY_BROKER_URL).ping()
    except Exception:
        return JsonResponse({"status": "degraded", "service": "podteks"}, status=503)
    return JsonResponse({"status": "ok", "service": "podteks", "time": timezone.now().isoformat()})


@never_cache
def admin_theme_css(request):
    stylesheet = settings.BASE_DIR / "static" / "css" / "admin.css"
    return FileResponse(stylesheet.open("rb"), content_type="text/css; charset=utf-8")


@never_cache
def brand_mark(request):
    image = settings.BASE_DIR / "static" / "img" / "podteks-mark.png"
    return FileResponse(image.open("rb"), content_type="image/png")


@never_cache
def brand_logo(request):
    image = settings.BASE_DIR / "static" / "img" / "podteks-logo-header.png"
    return FileResponse(image.open("rb"), content_type="image/png")


@never_cache
def favicon(request):
    image = settings.BASE_DIR / "static" / "img" / "podteks-favicon.png"
    return FileResponse(image.open("rb"), content_type="image/png")


def robots(request):
    sitemap_url = f"{settings.PUBLIC_SITE_URL}{reverse('sitemap')}"
    return HttpResponse(f"User-agent: *\nDisallow: /admin/\nDisallow: /cari/\nSitemap: {sitemap_url}\n", content_type="text/plain")


class LatestEpisodesFeed(Feed):
    title = "PodTeks"
    description = "Ringkasan podcast Indonesia terbaru dari PodTeks."
    link = "/feed/"

    def items(self):
        return published_queryset()[:20]

    def item_title(self, item):
        return item.summary.headline

    def item_description(self, item):
        return item.summary.deck

    def item_link(self, item):
        return item.get_absolute_url()

    def item_pubdate(self, item):
        return item.published_timestamp


def feed(request):
    return LatestEpisodesFeed()(request)
