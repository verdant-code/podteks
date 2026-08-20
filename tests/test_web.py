import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from podteks.models import Category, Episode, Summary


def test_admin_theme_stylesheet_is_served_by_podteks(client):
    response = client.get(reverse("admin-theme-css"))
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/css")
    stylesheet = b"".join(response.streaming_content)
    assert b"--admin-canvas" in stylesheet
    assert b".dashboard #content-main .module table { table-layout: fixed; width: 100%; }" in stylesheet
    assert b"grid-template-columns: minmax(0, 1fr) 300px" in stylesheet
    assert b".dashboard #user-tools { display: none; }" in stylesheet
    assert b"justify-items: center" in stylesheet
    assert b".login { padding: 16px; }" in stylesheet
    assert b".login #branding { align-items: center; flex: 1 1 auto; min-width: 0; }" in stylesheet
    assert "no-store" in response["Cache-Control"]


def test_brand_mark_is_served_by_podteks(client):
    response = client.get(reverse("brand-mark"))
    assert response.status_code == 200
    assert response["Content-Type"] == "image/png"
    assert b"".join(response.streaming_content).startswith(b"\x89PNG\r\n\x1a\n")
    assert "no-store" in response["Cache-Control"]


@pytest.mark.parametrize("url_name", ["brand-logo", "favicon"])
def test_brand_logo_assets_are_served_by_podteks(client, url_name):
    response = client.get(reverse(url_name))
    assert response.status_code == 200
    assert response["Content-Type"] == "image/png"
    assert b"".join(response.streaming_content).startswith(b"\x89PNG\r\n\x1a\n")


@pytest.mark.django_db
def test_draft_episode_is_not_public():
    category = Category.objects.get(slug="bisnis")
    episode = Episode.objects.create(
        youtube_video_id="bQw4w9WgXcQ",
        canonical_url="https://www.youtube.com/watch?v=bQw4w9WgXcQ",
        category=category,
        original_title="Draf privat",
        slug="draf-privat-bQw4w9WgXcQ",
    )
    Summary.objects.create(
        episode=episode,
        headline="Draf privat yang belum terbit",
        deck="Draf belum boleh muncul.",
        overview="Ringkasan draf yang hanya boleh dibaca admin dan belum diterbitkan kepada publik.",
        key_takeaways=[],
        chapters=[],
        tags=["bisnis"],
    )
    response = Client().get(reverse("episode-detail", args=[episode.slug]))
    assert response.status_code == 404


@pytest.mark.django_db
def test_published_episode_is_public_and_transcript_not_rendered(client):
    category = Category.objects.get(slug="politik")
    episode = Episode.objects.create(
        youtube_video_id="cQw4w9WgXcQ",
        canonical_url="https://www.youtube.com/watch?v=cQw4w9WgXcQ",
        category=category,
        original_title="Ringkasan terbit",
        slug="ringkasan-terbit-cQw4w9WgXcQ",
        processing_state=Episode.ProcessingState.PUBLISHED,
        editorial_state=Episode.EditorialState.PUBLISHED,
        published_timestamp=timezone.now(),
    )
    Summary.objects.create(
        episode=episode,
        headline="Ringkasan publik yang netral",
        deck="Draf yang telah ditinjau editor.",
        overview="Ringkasan publik yang menjelaskan isi percakapan berdasarkan sumber asli dan telah melewati proses editorial.",
        key_takeaways=[{"title": "Kondisi pasar", "text": "Poin penting yang cukup panjang untuk uji tampilan", "timestamp": 102}],
        chapters=[{"title": "Pembukaan", "timestamp": 0}],
        tags=["politik"],
    )
    response = client.get(reverse("episode-detail", args=[episode.slug]))
    assert response.status_code == 200
    assert b"Ringkasan publik yang netral" in response.content
    assert b"Poin penting yang cukup panjang untuk uji tampilan" in response.content
    assert b"Kondisi pasar:" in response.content
    assert b"[01:42]" in response.content
    assert b"plain_text" not in response.content
    assert b"Bagikan ke X" in response.content
    assert b"x.com/intent/tweet?text=" in response.content
    assert b"platform.twitter.com/widgets.js" in response.content
    assert b"&amp;via=podteksid" in response.content
    assert episode.get_share_url().encode() in response.content


@pytest.mark.django_db
def test_share_link_redirects_only_to_a_published_episode(client):
    category = Category.objects.get(slug="politik")
    episode = Episode.objects.create(
        youtube_video_id="dQw4w9WgXcQ",
        canonical_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        category=category,
        original_title="Ringkasan untuk dibagikan",
        slug="ringkasan-untuk-dibagikan-dQw4w9WgXcQ",
        processing_state=Episode.ProcessingState.PUBLISHED,
        editorial_state=Episode.EditorialState.PUBLISHED,
        published_timestamp=timezone.now(),
    )
    Summary.objects.create(
        episode=episode,
        headline="Ringkasan untuk dibagikan",
        deck="Ringkasan yang sudah diterbitkan.",
        overview="Ringkasan yang aman untuk dibagikan melalui tautan pendek.",
        key_takeaways=[],
        chapters=[],
        tags=["politik"],
    )

    response = client.get(episode.get_share_url())

    assert response.status_code == 302
    assert response["Location"] == episode.get_absolute_url()


@pytest.mark.django_db
def test_share_link_does_not_expose_draft_episode(client):
    category = Category.objects.get(slug="bisnis")
    episode = Episode.objects.create(
        youtube_video_id="eQw4w9WgXcQ",
        canonical_url="https://www.youtube.com/watch?v=eQw4w9WgXcQ",
        category=category,
        original_title="Draf yang tidak boleh dibagikan",
        slug="draf-yang-tidak-boleh-dibagikan-eQw4w9WgXcQ",
    )

    response = client.get(episode.get_share_url())

    assert response.status_code == 404


@pytest.mark.django_db
def test_active_admin_category_is_in_global_navigation(client):
    Category.objects.create(name="Crypto", slug="crypto", is_active=True, display_order=5)

    response = client.get(reverse("home"))

    assert response.status_code == 200
    assert b'href="/kategori/crypto/">Crypto</a>' in response.content


@pytest.mark.django_db
def test_methodology_page_is_removed(client):
    response = client.get("/metodologi/")
    assert response.status_code == 404


@pytest.mark.django_db
def test_category_archive_uses_compact_latest_content_layout(client):
    category = Category.objects.get(slug="politik")

    response = client.get(reverse("category-detail", args=[category.slug]))

    assert response.status_code == 200
    assert b"Terbaru di Politik." in response.content
    assert b"ARSIP PODTEKS" not in response.content
    assert b'class="archive-hero' not in response.content
