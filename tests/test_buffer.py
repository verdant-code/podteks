from unittest.mock import patch

import pytest
from django.test import override_settings

from podteks.models import Category, Episode, SocialShare, Summary
from podteks.services.buffer import build_post_text, create_queued_post
from podteks.tasks import share_episode_to_buffer


def _published_episode():
    category = Category.objects.get(slug="entertainment")
    episode = Episode.objects.create(
        youtube_video_id="buffer000001",
        canonical_url="https://www.youtube.com/watch?v=buffer000001",
        category=category,
        original_title="Ringkasan untuk Buffer",
        slug="ringkasan-untuk-buffer-buffer000001",
        processing_state=Episode.ProcessingState.PUBLISHED,
        editorial_state=Episode.EditorialState.PUBLISHED,
    )
    Summary.objects.create(
        episode=episode,
        headline="Ringkasan untuk Buffer",
        deck="Ringkasan pendek yang siap dibagikan ke queue Buffer.",
        overview="Ringkasan yang telah melewati validasi dan siap dipublikasikan.",
    )
    return episode


@pytest.mark.django_db
def test_buffer_post_text_contains_article_link_and_stays_within_limit():
    episode = _published_episode()

    text = build_post_text(episode)

    assert len(text) <= 275
    assert "Ringkasan untuk Buffer" in text
    assert episode.get_absolute_url() in text


@pytest.mark.django_db
@override_settings(BUFFER_ENABLED=True, BUFFER_API_KEY="test-key", BUFFER_CHANNEL_ID="channel-x")
def test_buffer_share_is_sent_once_and_is_idempotent():
    episode = _published_episode()
    with patch("podteks.tasks.create_queued_post", return_value=("channel-x", {"id": "buffer-post-1", "dueAt": None})) as create:
        assert share_episode_to_buffer.apply(args=[episode.pk]).get() == "sent"
        assert share_episode_to_buffer.apply(args=[episode.pk]).get() == "already-sent"

    share = SocialShare.objects.get(episode=episode)
    assert share.state == SocialShare.State.SENT
    assert share.post_id == "buffer-post-1"
    create.assert_called_once()


@pytest.mark.django_db
@override_settings(BUFFER_ENABLED=True, BUFFER_API_KEY="test-key", BUFFER_CHANNEL_ID="channel-x")
def test_buffer_posts_are_shared_immediately():
    with patch("podteks.services.buffer._graphql", return_value={"createPost": {"__typename": "PostActionSuccess", "post": {"id": "post-1"}}}) as graphql:
        create_queued_post("Post sekarang")

    assert graphql.call_args.args[1]["input"]["mode"] == "shareNow"
