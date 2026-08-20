from datetime import timedelta

from django.utils import timezone

from podteks.services.discovery import matches_language, matches_rule


def test_discovery_rule_accepts_recent_long_video():
    now = timezone.now()
    metadata = {"duration": 1800, "published_at": (now - timedelta(days=2)).timestamp()}
    assert matches_rule(metadata, lookback_days=7, min_duration_seconds=1800, now=now)


def test_discovery_rule_rejects_old_short_or_undated_video():
    now = timezone.now()
    old = {"duration": 3600, "published_at": (now - timedelta(days=8)).timestamp()}
    short = {"duration": 1799, "published_at": (now - timedelta(days=1)).timestamp()}
    undated = {"duration": 3600, "published_at": None}
    assert not matches_rule(old, lookback_days=7, min_duration_seconds=1800, now=now)
    assert not matches_rule(short, lookback_days=7, min_duration_seconds=1800, now=now)
    assert not matches_rule(undated, lookback_days=7, min_duration_seconds=1800, now=now)


def test_discovery_rejects_known_non_indonesian_language_but_allows_unknown():
    assert not matches_language({"language": "en"}, "id")
    assert matches_language({"language": "id"}, "id")
    assert matches_language({}, "id")


def test_discovery_rejects_unmistakably_foreign_titles_when_youtube_omits_language():
    assert not matches_language({"title": "Ekonomi Buz Kesti! | Atilla Yeşilada"}, "id")
    assert not matches_language({"title": "EP209 | Krisis Dalaman PKR, Sidang Khas Parlimen"}, "id")
    assert not matches_language({"title": "Garry Tan: New Rules for Founders"}, "id")
    assert not matches_language({"title": "Financial Expert: The MOST CONTROVERSIAL Investing Myths That Cost You Money"}, "id")
    assert not matches_language({"title": "RCI Tabung Haji: Apa Yang Tidak Dibincangkan Di Parlimen? DAP Pula Nak Ke Mana?"}, "id")
    assert matches_language({"title": "Kementerian Pertahanan Menjawab Dugaan Konflik Polisi-Jaksa"}, "id")
